"""Explicit local export only. The read-only MCP server never imports this module."""
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from .review import FLAGS, base, collect, SCHEMA

ARTIFACTS=("records.json","provenance.json","confidence.json","extraction_log.md","review.xlsx","review.html")
KINDS={"process":"条件表","product":"产品指标","partial":"不完整指标","reagent":"药剂","text":"正文","figure":"图注","table":"表题"}
NAMES={"initial_concentration":"初始浓度","stage_leaching_pct":"作业浸出率","overall_recovery_pct":"总回收率","leach_recovery_pct":"浸出回收率",
       "electroleach_pct":"电化学浸出率","stripping_pct":"反萃率","removal_pct":"去除率",
       "deposit_grade_pct":"沉积物含量","extraction_pct":"提取率 / 萃取率","charge":"电量","electrode_area":"电化学活性面积",
       "deposit_mass":"沉积质量","pulse_cycles":"电化学循环次数","cycle":"循环","er":"ER / 富集比","medium":"介质","reference":"参比电极","cell_voltage":"槽压","current":"电流",
       "current_efficiency":"电流效率","specific_energy":"单位能耗","resistance":"电荷转移电阻","test":"试验","grade":"品位","recovery_pct":"回收率","yield_pct":"产率","ph":"pH","leaching_pct":"浸出率",
       "temperature":"温度","potential":"电位 / 电压","density":"电流密度","time":"时间","concentration":"浓度",
       "product":"产品","element":"组分","sample":"样品","minerals":"矿物","basis":"回收率口径",
       "reagent":"药剂","value":"用量 / 浓度","stage":"作业","qualifier":"限定词"}
STATES={"missing":"缺失","low":"需重点核对","context":"依赖上下文","explicit":"原文可定位"}
BASIS={"unspecified":"未注明","stage":"作业","overall":"全流程"}


def pretty(obj):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2)+"\n"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def log(data):
    source=data["source"]
    counts=Counter(r["kind"] for r in data["records"])
    lines=["# OreRead 提取与复核日志","",f'引擎 {data["version"]} · {data["schema"]}',
           f'文档 SHA256 \u0060{source["sha256"]}\u0060',
           f'物理页 {source["pages"][0]}–{source["pages"][-1]}，原件共 {source["total_pages"]} 页。',
           "","所有记录均为候选。禁止未经审核写入训练库。缺失字段不按零处理。",
           "","## 输出范围",""]
    lines += [f"- {name} {counts[k]} 条" for k,name in KINDS.items()]
    lines.extend(["","## 漏提与解析提示",""])
    for i in data["issues"]:
        where=f'第 {i["page"]} 页'
        if i["table"]:
            where+=f' · 页内表 {i["table"]}'
        if i["row"]:
            where+=f' · 第 {i["row"]} 行'
        lines.append(f'- {where}　{i["reason"]}')
    if not data["issues"]:
        lines.append("未触发已定义的解析提示。仍需核对原文判断有无遗漏。")
    lines.extend(["","## 逐条复核提示",""])
    for key,c in data["confidence"].items():
        if c["flags"]:
            lines.append("- "+key+"　"+"，".join(FLAGS.get(z,z) for z in c["flags"]))
    lines+=["","## 适用边界","",
            "只检查可读文字层。续表只核对相邻页、明确表号和一致网格的产品表头。未做 OCR、图中数据数字化或样品跨句消歧。",
            "页内序号、行列和行号从 1 开始。双栏正文可能串行。引用时应回查物理页。",
            "预览最多包含 16 个有候选或分列的页面。未附预览的页面须查原文件。",
            "规则标记仅说明证据类型，不是统计概率。此日志不能自动检出所有漏项。"]
    return "\n".join(lines)+"\n"


def workbook(data,path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment,Font,PatternFill
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    wb=Workbook()
    wb.remove(wb.active)
    tabs={}
    def sheet(name,header,widths,review=False):
        s=wb.create_sheet(name)
        s.freeze_panes="C2"
        s.sheet_view.showGridLines=False
        s.sheet_properties.pageSetUpPr.fitToPage=True
        s.sheet_properties.tabColor="B76039" if review else "236B63"
        for j,w in enumerate(widths,1):
            s.column_dimensions[get_column_letter(j)].width=w
        s.append(header)
        s.row_dimensions[1].height=28
        for c in s[1]:
            c.font=Font(name="Microsoft YaHei",color="FFFFFF",bold=True,size=10)
            c.fill=PatternFill("solid",fgColor="153F3E")
            c.alignment=Alignment(horizontal="center",vertical="center")
        tabs[name]=s
        if review:
            dv=DataValidation(type="list",formula1='"待核,已查看,存疑,排除"',allow_blank=True)
            s.add_data_validation(dv)
            dv.add("B2:B1048576")
    def row(s,items):
        number=s.max_row+1
        s.row_dimensions[number].height=44
        for j,v in enumerate(items,1):
            if isinstance(v,str):
                v=ILLEGAL_CHARACTERS_RE.sub("",v)[:32767]
            c=s.cell(number,j,v)
            if isinstance(v,str):
                c.data_type="s"  # PDF text is untrusted, including leading '='.
            c.font=Font(name="Microsoft YaHei",size=10,color="954523" if j==2 else "183C3A")
            c.alignment=Alignment(wrap_text=True,vertical="center")
            c.fill=PatternFill("solid",fgColor="F0F6F4" if number%2==0 else "FFFFFF")
    sheet("复核说明",["项目","说明"],[24,105])
    source=data["source"]
    for item in [("文档",source["file"]),("文件摘要",source["sha256"]),
                 ("版本与范围",f'{data["version"]}  /  PDF 物理页 {source["pages"][0]}–{source["pages"][-1]}'),
                 ("复核方法","在 B 列记录进度，在意见列补充理由。用记录编号查找字段证据。仅供个人整理，未自动批准。"),
                 ("单位与空白","原始数值按文本保留精度，空白表示缺失。分组核算前请确认各产品的给矿基准与单位。"),
                 ("证据边界","页内表序号有别于印刷表号。只抽取图注，未估读曲线。低可信字段以逐字段证据为准。")]:
        row(tabs["复核说明"],item)
    dual=any(r["kind"] in ("product","partial") and "overall_recovery_pct" in r["values"] for r in data["records"])
    sheet("产品指标",["物理页","状态","意见","完整性","页内表","印刷表","行","试验与样品","产品","组分","产率 %","品位","品位单位","回收率 %","口径"]+(["对原矿回收率 %（另列）"] if dual else [])+["核对提示","记录编号"],
          [10,12,25,13,9,10,8,24,22,10,12,13,12,13,13]+([23] if dual else [])+[42,36],True)
    sheet("药剂用量",["物理页","状态","意见","行或表","阶段","药剂","限定词","用量","单位","原文片段","记录编号"],[10,12,22,22,16,20,12,12,12,65,36],True)
    sheet("正文与条件表",["物理页","状态","意见","类型","图表号","行","样品或试验","矿物或介质","字段与数值","原文片段","核对提示","记录编号"],
          [10,12,22,12,11,7,12,15,46,67,36,36],True)
    sheet("逐字段证据",["物理页","类型","字段","原始证据","规范值","单位","组分或参比","判定","行","列","记录编号","表头页"],[10,16,24,33,21,13,17,17,9,9,38,10])
    sheet("未配对与提示",["物理页","页内表","行","原因"],[12,12,10,90])
    sheet("原始分列",["物理页","页内表","印刷表","行","原行文本，竖线分隔单元格"],[12,12,10,10,110])
    for rec in data["records"]:
        idx=rec["id"]
        v=rec["values"]
        u=rec["units"]
        kind=rec["kind"]
        src=data["provenance"][idx]
        conf=data["confidence"][idx]
        flags="，".join(FLAGS.get(f,f) for f in conf["flags"])
        if "header_page" in src:
            flags += f"。表头见第 {src['header_page']} 页"
        front=[rec["page"],"待核",""]
        measures=[]
        for k,val in v.items():
            f=src["fields"][k]
            field=NAMES.get(k.split('.')[0],k.removeprefix("condition."))
            if k in u:
                measures.append(f'{field} {f.get("qualifier","")}{val or "—"} {u[k] or ""} {f.get("reference") or f.get("element") or f.get("solute") or ""}')
            row(tabs["逐字段证据"],[f.get("page",rec["page"]),KINDS[kind],field,str(f.get("raw") or ""),val,u.get(k),
                f.get("reference") or f.get("element") or f.get("solute"),STATES[conf["fields"][k]],f.get("row",src.get("line")),f.get("column"),idx,src.get("header_page")])
        if kind in ("product","partial"):
            cond=" • ".join(k[10:]+"="+str(z or "—") for k,z in v.items() if k.startswith("condition."))
            row(tabs["产品指标"],front+["完整" if kind=="product" else "部分",src["table"],src["printed_table"],
                src["row"],cond,v["product"],v["element"],v["yield_pct"],v["grade"],u["grade"],v["recovery_pct"],BASIS[v["basis"]]]+([v.get("overall_recovery_pct")] if dual else [])+[flags,idx])
        elif kind=="reagent":
            where = src["line"]
            if src.get("table"):
                table = src.get("printed_table") or ("页内 " + str(src["table"]))
                where = f"表 {table} · 整理行 {src['row']}"
                if src.get("header_page"):
                    where += f" · 表头第 {src['header_page']} 页"
            row(tabs["药剂用量"],front+[where,v["stage"],v["reagent"],v.get("qualifier"),v["value"],u["value"],src["quote"],idx])
        else:
            row(tabs["正文与条件表"],front+[KINDS[kind],src.get("number",src.get("printed_table")),src.get("line",src.get("row")),
                " / ".join(str(v[k]) for k in ("sample","test") if v.get(k)),
                " / ".join(str(v[k]) for k in ("minerals","medium") if v.get(k)),
                                        " / ".join(measures),src["quote"],flags,idx])
    for x in data["issues"]:
        row(tabs["未配对与提示"],[x["page"],x["table"],x["row"],x["reason"]])
    for t in data["tables"]:
        for j,cells in enumerate(t["rows"],1):
            stage=t.get("stage_sources",{}).get(str(j))
            if stage:
                source=" | ".join(stage["source_row"])
                row(tabs["原始分列"],[t["page"],t["index"],t.get("printed_table"),j,
                    f"原列（产品、作业产率、对精矿产率、对原矿产率、品位、作业回收率） {source}"])
            row(tabs["原始分列"],[t["page"],t["index"],t.get("printed_table"),j," | ".join(s or "" for s in cells)])
    for s in wb:
        if s.title!="复核说明":
            s.auto_filter.ref=s.dimensions
    wb.save(path)
    wb.close()


def html(data):
    tpl=Path(__file__).with_name("review.html").read_text(encoding="utf8")
    payload=dict(**data,labels=NAMES,kinds=KINDS,states=STATES,reasons=FLAGS,basis=BASIS)
    safe=json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<","\\u003c")
    return tpl.replace("__REVIEW_DATA__",safe)


def export(path,output,start=1,end=None,*,previews=False,progress=None):
    data=collect(path,start,end,previews=previews,progress=progress)
    out=Path(output)
    out.mkdir(parents=True,exist_ok=True)
    prefix="OreRead-"+datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+data["source"]["sha256"][:8]+"-"
    folder=Path(tempfile.mkdtemp(prefix=prefix,dir=out))
    try:
        head=dict(**base(),source=data["source"])
        for file,obj in (("records.json",dict(records=data["records"],tables=data["tables"],issues=data["issues"])),
                         ("provenance.json",dict(provenance=data["provenance"])),
                         ("confidence.json",dict(confidence=data["confidence"],legend=STATES,reasons=FLAGS))):
            (folder/file).write_text(pretty(dict(**head,**obj)),encoding="utf8")
        (folder/"extraction_log.md").write_text(log(data),encoding="utf8")
        workbook(data,folder/"review.xlsx")
        (folder/"review.html").write_text(html(data),encoding="utf8")
        manifest=dict(**head,files={name:sha(folder/name) for name in ARTIFACTS})
        (folder/"manifest.json").write_text(pretty(manifest),encoding="utf8")
        verify(folder,path)
        return folder
    except BaseException:
        shutil.rmtree(folder,ignore_errors=True)
        raise


def verify(folder,paper=None):
    folder=Path(folder)
    source=json.loads((folder/"manifest.json").read_text(encoding="utf8"))
    if source.get("schema")!=SCHEMA or set(source.get("files",{}))!=set(ARTIFACTS):
        raise ValueError("非预期版本或交付文件不完整")
    for name in ARTIFACTS:
        f=folder/name
        if f.is_symlink() or not f.is_file() or sha(f)!=source["files"][name]:
            raise ValueError("文件缺失或变更 "+name)
    if paper and sha(Path(paper))!=source["source"]["sha256"]:
        raise ValueError("输入文档发生变更")
    return True
