"""Shared in-memory record format for MCP, CLI and local review. No approvals."""
import base64
import hashlib
import io
from pathlib import Path

import pdfplumber

from . import __version__
from .documents import Library, MAX_PAGES
from .extraction import clean
from .dose_columns import dose_column

SCHEMA="oreread.review/1"
POLICY=dict(review_required=True, training_allowed=False)
FLAGS={
    "unit_note":"品位单位来自表下编号脚注，请回看原页核对",
    "stage_pairs":"按成对产品之间的横线定位共享电流。仅使用作业产率和作业回收率，请回查原表",
    "missing_yield":"原表是试验响应记录，未提供独立产品产率，不能用于金属平衡",
    "header_typo":"原表品位组标题疑似拼写错误，请交叉核对组分和原始单位",
    "product_from_header":"同一产品名称见产率、品位和回收率表头",
    "dual_recovery":"作业产率只配作业回收率，对原矿回收率单独保留",
    "continued_header":"仅沿用上一物理页的表头，需同时核对两页的列界、单位和试验条件",
    "dose_column":"药剂、阶段和单位依据用量列表头，请对照数据行复核",
    "grouped_condition":"按分组横线和行位还原居中条件，请对照分组框复核",
    "abbreviated_efficiency":"CE 缩写需结合电化学表注核实，不能直接认定为电流效率",
    "cycle_summary":"多个循环的统计值，需核对循环范围",
    "cycle_observation":"单独记录循环条件，不作为最终产品指标",
    "check_er":"请核实 ER 是否表示富集比",
    "ambiguous_sample":"存在多个样品，不能自动配对",
    "ambiguous_test":"涉及多组试验，不能自动关联",
    "missing_solute":"浓度的溶质未确定",
    "missing_reference":"缺少参比电极，暂不比较电位",
    "missing_analyte":"未标明对应元素或组分",
    "qualified_value":"含范围、限值或不确定度，不能作为精确单值",
    "outside_percent_range":"百分比超界",
    "missing_stage":"未能确定加药阶段",
    "missing_condition":"未指定试验条件",
    "missing_sample":"未指定样品编号",
    "unknown_basis":"未注明作业或全流程回收率",
    "alignment":"按文字坐标恢复列，需核对列界",
    "no_printed_number":"未找到可信的印刷表号",
    "caption":"来自图表标题，未读取图中坐标或曲线",
    "cooccurrence":"仅在同一片段中出现，尚未确认因果或对应关系",
    "truncated_row":"分列展示超限，请核对原页",
    "unknown_columns":"存在无法确定的列，请核对表头",
    "reference_conflict":"表头与行内参比电极冲突",
    "invalid_cell":"存在缺失、超界或有限定符的数值",
    "merged":"沿用同一纵向合并单元格的条件",
}


def base():
    return dict(schema=SCHEMA,version=__version__,**POLICY)


def page_records(page,digest):
    """Generate stable local IDs, evidence and uncertainty for one physical page."""
    num=page["page"]
    records=[]
    prov={}
    conf={}
    issues=[]
    def issue(reason,table=None,row=None):
        issues.append(dict(page=num,table=table,row=row,reason=reason))
    # Adding a prior header changes which records exist. Do not alias IDs from a page-only read.
    stream = "c" if any(t.get("header_source") for t in page.get("tables",[])) else "r"
    def add(kind,values,units,locator,fields,flags,weak=()):
        key=f"{digest[:16]}-p{num:04d}-{stream}{len(records)+1:04d}"
        rec=dict(id=key,page=num,kind=kind,values=values,units=units,**POLICY)
        records.append(rec)
        prov[key]=dict(page=num,**locator,fields=fields)
        states={}
        for label,v in values.items():
            if v is None or v=="":
                states[label]="missing"
            elif label in weak:
                states[label]="low"
            elif fields[label].get("derived"):
                states[label]="context"
            else:
                states[label]="explicit"
        conf[key]=dict(fields=states,flags=list(dict.fromkeys(flags)),**POLICY)
    for message in page.get("warnings",[]):
        issue(message)
    for t in page.get("tables",[]):
        n=t["index"]
        for z in t.get("issues",[]):
            issue(z["reason"],n,z["row"])
        def cell(r,c):
            return t["rows"][r-1][c-1] if c and 0<r<=len(t["rows"]) and c<=len(t["rows"][r-1]) else None
        for x in t.get("process",[]):
            i=x["row"]
            row=t["rows"][i-1] if i<=len(t["rows"]) else []
            flags=list(x["flags"])
            weak=list(x["weak"])
            if t["method"]!="grid":
                flags.append("alignment")
                weak.extend(x["units"])
            if not t.get("printed_table"):
                flags.append("no_printed_number")
            if not row:
                flags.append("truncated_row")
            loc=dict(table=n,printed_table=t.get("printed_table"),row=i,bbox=t["bbox"],
                     caption=t.get("caption"),method=t["method"],quote=" | ".join(str(c or "") for c in row),
                     header_row=x["header_row"])
            add("process",x["values"],x["units"],loc,x["fields"],flags,weak)
        for key,kind in (("experiments","product"),("partial","partial")):
            for x in t.get(key,[]):
                i=x["row"]
                h=next(h for h in t["headers"] if h["row"]==x["header_row"])
                flags=list(x.get("reasons",[]))
                weak=set()
                row=t["rows"][i-1] if i<=len(t["rows"]) else []
                if not row:
                    flags.append("truncated_row")
                loc=dict(table=n,printed_table=t.get("printed_table"),row=i,bbox=t["bbox"],
                         caption=t.get("caption"),method=t["method"],quote=" | ".join(str(c or "") for c in row),
                         header=h,source_headers=t.get("source_headers") or
                         t["rows"][h["row"]-1:h["row"]-1+h["depth"]])
                values=dict(product=x["product"],element=x["element"],grade=x["grade"],
                            recovery_pct=x["recovery_pct"],yield_pct=x["yield_pct"],basis=x["basis"])
                units=dict(grade=x["unit"],yield_pct="%",recovery_pct="%")
                fields={}
                for label,col in (("product","product_column"),("grade","grade_column"),
                                  ("yield_pct","yield_column"),("recovery_pct","recovery_column")):
                    c=x[col]
                    fields[label]=dict(row=i,column=c,raw=cell(i,c))
                    if c:
                        fields[label]["header"]=h["labels"][c-1]
                if t.get("stage_sources"):
                    flags.append("stage_pairs")
                    loc["stage_source"]=t["stage_sources"][str(i)]
                if t.get("unit_note") and x["unit"]=="g/t":
                    fields["grade"]["unit_note"]=t["unit_note"]
                    flags.append("unit_note")
                if x.get("product_from_header"):
                    flags.append("product_from_header")
                    fields["product"].update(row=h["row"],raw=cell(h["row"],x["product_column"]),derived=True)
                if x.get("header_typo"):
                    flags.append("header_typo")
                    weak.add("grade")
                if "overall_column" in x:
                    flags.append("dual_recovery")
                    col=x["overall_column"]
                    values["overall_recovery_pct"]=x["overall_recovery_pct"]
                    units["overall_recovery_pct"]="%"
                    fields["overall_recovery_pct"]=dict(row=i,column=col,raw=cell(i,col),header=h["labels"][col-1])
                    if t["method"]!="grid":
                        weak.add("overall_recovery_pct")
                for label,col in (("basis","recovery_column"),("element","grade_column")):
                    c=x[col] or x["recovery_column"]
                    fields[label]=dict(row=h["row"],column=c,raw=h["labels"][c-1] if c else None,derived=True)
                if "header_page" in x:
                    loc["header_page"] = x["header_page"]
                    loc["header_bbox"] = t["header_source"]["bbox"]
                    loc["header_table"] = t["header_source"]["table"]
                    flags.append("continued_header")
                    for k in ("element","basis"):
                        fields[k]["page"] = x["header_page"]
                    for k in ("product","grade","recovery_pct","yield_pct"):
                        fields[k]["header_page"] = x["header_page"]
                if x["basis"]=="unspecified":
                    flags.append("unknown_basis")
                    weak.add("basis")
                if not x["conditions"]:
                    flags.append("missing_condition")
                if t["method"]=="ruled_groups":
                    flags.append("grouped_condition")
                elif t["method"]!="grid":
                    flags.append("alignment")
                    weak.update(("grade","recovery_pct","yield_pct"))
                if not t.get("printed_table"):
                    flags.append("no_printed_number")
                for name,v in x["conditions"].items():
                    k="condition."+name
                    ref=x["condition_sources"][name]
                    values[k]=v
                    fields[k]=dict(**ref,raw=cell(ref["row"],ref["column"]))
                    if t.get("method")=="column_products" and name.endswith("/%"):
                        units[k]="%"
                    if t.get("stage_sources"):
                        fields[k].update(derived=True,bbox=loc["stage_source"]["bbox"])
                        if name=="Current/A":
                            units[k]="A"
                    dose = dose_column(name)
                    if dose:
                        units[k] = dose.unit
                        fields[k].update(header=name, header_row=h["row"])
                    if "header_page" in x:
                        fields[k]["header_page"] = x["header_page"]
                    if t["method"]=="ruled_groups":
                        fields[k].update(derived=True,**t["condition_sources"][v])
                    if ref["row"]!=i:
                        fields[k]["derived"]=True
                        flags.append("merged")
                if kind=="partial":
                    weak.update(("grade","recovery_pct","yield_pct"))
                add(kind,values,units,loc,fields,flags,weak)
    for x in page.get("reagents",[]):
        values={k:x[k] for k in ("reagent","value","stage")}
        if x["qualifier"]:
            values["qualifier"]=x["qualifier"]
        quote=x["evidence"]
        fields={k:dict(raw=v) for k,v in values.items()}
        a,b=x["span"]
        fields["value"]=dict(span=[a,b],raw=quote[a:b],expression=x["expression"],part=x["part"])
        flags=[] if x["stage"] else ["missing_stage"]
        if x["qualifier"] or "~" in x["value"]:
            flags.append("qualified_value")
        if x["part"]:
            fields["stage"]["derived"]=True
        locator = dict(line=x["line"], quote=quote)
        if x.get("method"):
            locator["method"] = x["method"]
        if x.get("table"):
            locator.update({k:x[k] for k in ("table","row","printed_table","caption","bbox")})
            for k in ("value","reagent"):
                fields[k].update(row=x["row"], column=x["column"], derived=True)
            if x["method"] == "dose_column":
                fields["reagent"]["row"] = x["header_row"]
                if x["stage"]:
                    fields["stage"].update(row=x["header_row"],column=x["column"],derived=True)
                if "header_page" in x:
                    locator["header_page"] = x["header_page"]
                    fields["reagent"]["page"] = x["header_page"]
                    fields["value"]["header_page"] = x["header_page"]
                    if x["stage"]:
                        fields["stage"]["page"] = x["header_page"]
                    flags.append("continued_header")
                flags.append("dose_column")
            else:
                flags.append("grouped_condition")
        add("reagent",values,{"value":x["unit"]},locator,
            fields,flags,["value"] if "qualified_value" in flags else [])
    for x in page.get("passages",[]):
        flags=list(x["flags"])
        values={}
        units={}
        fields={}
        weak=set()
        if x["kind"]!="text":
            flags.append("caption")
        if not x["sample"] and x["measurements"]:
            flags.append("missing_sample")
        if x["sample"] or "ambiguous_sample" in flags:
            values["sample"]=x["sample"]
            fields["sample"]=dict(raw=x["sample"],derived=True)
        if x["test"]:
            values["test"]=x["test"]
            fields["test"]=dict(raw=x["test"],derived=True)
        if x["minerals"]:
            values["minerals"]=" / ".join(x["minerals"])
            fields["minerals"]=dict(raw=x["minerals"],derived=True)
        if len(x["measurements"])>1:
            flags.append("cooccurrence")
        for m in x["measurements"]:
            name=m["field"]
            k=name
            j=1
            while k in fields:
                j+=1
                k=name+"."+str(j)
            fields[k]={s:v for s,v in m.items() if s not in ("value","unit")}
            values[k]=m["value"]
            units[k]=m["unit"]
            if m.get("qualifier") or "~" in m["value"] or "±" in m["value"] or (
                name=="potential" and not m.get("reference")) or ("solute" in m and not m["solute"]) or "ambiguous_test" in flags or "ambiguous_sample" in flags or (
                "element" in m and not m["element"]) or "outside_percent_range" in flags:
                weak.add(k)
        add(x["kind"],values,units,dict(line=x["line"],quote=x["quote"],number=x["number"]),
            fields,flags,weak)
    return dict(records=records,provenance=prov,confidence=conf,issues=issues)


def collect(path, start=1, end=None, *, previews=False, progress=None):
    """Snapshot once. Keep explicit page bounds and cap the number of previews."""
    path=Path(path)
    raw=Library(path.parent).snapshot(path.name)
    digest=hashlib.sha256(raw).hexdigest()
    result=dict(**base(),records=[],provenance={},confidence={},issues=[],tables=[],images={})
    try:
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            count=len(pdf.pages)
            stop=count if end is None else end
            if count>MAX_PAGES or not 1<=start<=stop<=count:
                raise IndexError
            result["source"]=dict(file=path.name,sha256=digest,total_pages=count,
                                  pages=list(range(start,stop+1)),title=str((pdf.metadata or {}).get("Title") or "")[:500])
            for page in pdf.pages[start-1:stop]:
                num=page.page_number
                if progress:
                    progress(num,stop)
                entry=dict(page=num,warnings=[])
                try:
                    previous = pdf.pages[num-2] if num > start else None
                    Library.process(page,entry,"evidence",previous=previous)
                    chunk=page_records(entry,digest)
                except Exception as exc:
                    result["issues"].append(dict(page=num,table=None,row=None,
                        reason=f"该页提取失败，需查原页 ({type(exc).__name__})"))
                    page.close()
                    continue
                for k in ("records","issues"):
                    result[k].extend(chunk[k])
                for k in ("provenance","confidence"):
                    result[k].update(chunk[k])
                for table in entry.get("tables",[]):
                    result["tables"].append(dict(page=num,**{k:v for k,v in table.items()
                                              if k not in ("experiments","partial","process")}))
                if not chunk["records"] and not entry.get("tables"):
                    result["issues"].append(dict(page=num,table=None,row=None,reason="未识别目标片段，请核对漏提"))
                if previews and len(result["images"])<16 and (chunk["records"] or entry.get("tables")):
                    try:
                        image=page.to_image(resolution=72*min(1200/page.width,1600/page.height,2),antialias=True).original
                        buf=io.BytesIO()
                        image.convert("RGB").save(buf,"JPEG",quality=84)
                        result["images"][str(num)]=dict(width=page.width,height=page.height,
                            data=base64.b64encode(buf.getvalue()).decode("ascii"))
                    except Exception:
                        result["issues"].append(dict(page=num,table=None,row=None,reason="未能生成页面预览"))
                page.close()
    except IndexError:
        raise ValueError("页码范围无效或原文超过 400 页") from None
    except Exception as err:
        raise ValueError(f"无法完成 PDF 读取 ({type(err).__name__})") from err
    return result
