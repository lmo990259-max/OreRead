"""Resolve only measurements with explicit units and a unique analyte."""
import re
import unicodedata
from dataclasses import dataclass, field

from .quantities import quantities
from .dose_columns import dose_column, dose_value

STAGE = re.compile(r"粗选|精选|扫选|\b(?:rougher|roughing|cleaner|cleaning|scavenger|scavenging)\b", re.I)
SKIP = re.compile(r"(?:原矿|给矿|合计|小计|总计|入选原矿|feed|totals?|subtotal|head|raw\s*ore|run.of.mine)", re.I)
MISSING = re.compile(r"(?:[-—–−/…]+|ND|N\.D\.|not detected|NA|n/a|未检出|痕量)?", re.I)


def clean(s):
    return " ".join(unicodedata.normalize("NFKC", str(s) if s is not None else "").split())


def doses(text):
    """Bind a dose only to an explicit local stage or an ordered, equal-length list."""
    result = []
    for number, line in enumerate(text.splitlines(), 1):
        for fragment in re.split(r"[。；;!?！？]|(?<=\.)\s+", line):
            clause = clean(fragment)
            if not clause or len(clause) > 1500:
                continue
            for match in quantities(clause):
                if match["field"] != "dosage" or not match["reagent"]:
                    continue
                start, end = match["span"]
                # All parts of 30+10 point back to the same expression.
                before = clause[:start]
                if "expression" in match:
                    before = clause[:match["expression_start"]]
                local = before.rsplit(",", 1)[-1].replace("粗扫选","粗选+扫选")
                if re.search(r"品位|含量|grade|assay", local[-15:], re.I):
                    continue
                steps = list(STAGE.finditer(local))
                stage = None
                if len(steps) == match.get("part_count", 1) and all(
                    re.fullmatch(r"\s*(?:、|和|与|及|\+|and|/)\s*", local[a.end():b.start()], re.I)
                    for a,b in zip(steps,steps[1:])
                ):
                    stage = steps[match.get("part", 1)-1][0]
                result.append(dict(line=number, evidence=clause, stage=stage,
                                   reagent=match["reagent"], value=match["value"],
                                   qualifier=match["qualifier"], unit=match["unit"],
                                   span=[start,end], part=match.get("part"), expression=match.get("expression")))
    return result


PRODUCT = re.compile(r"产品(?:名称|名)?|products?(?:name)?|stream|产物(?:名称)?", re.I)
SAMPLE = re.compile(r"样品(?:编号|名称)?|矿样(?:编号)?|试样(?:编号)?|sample(?:id|no\.?|name)?", re.I)
YIELD = re.compile(r"(?:γ|(?:作业|质量)?产率|stageyield|(?:mass|weight)?yields?|mass|weight|wt\.?)[/,(]*%\)?", re.I)
CONDITION = re.compile(r"(?:捕收剂|抑制剂|活化剂|起泡剂|药剂)种类|药剂体系|再磨细度|磨矿细度|"
                       r"粒级-?\d+(?:\.\d+)?(?:mm|μm)(?:占比|含量)/%|磁场强度/\(kA·m[-−]1\)|-?\d+(?:\.\d+)?(?:mm|μm)粒级(?:占比|含量)/%|"
                       r"试验条件|条件|试验|浮选工艺|工艺|方案|试验方案|处理方式|药剂制度|作业|阶段|试验编号|矿物|"
                       r"Current/A|test(?:id|no\.?)?|treatment|condition|scheme|method|stage|pH|"
                       r"(?:温度|temperature|T)[/(]*°C\)?|(?:时间|time|t)[/(]*(?:min|h|s)\)?", re.I)
METRIC = re.compile(r"(品位|回收率|grade|assay|recovery(?:rate)?|ω|ε)", re.I)
BASIS = re.compile(r"对原矿|全流程|总回收率|overall|作业|stage", re.I)
NAMES = {"铜":"Cu", "锌":"Zn", "铅":"Pb", "铁":"Fe", "金":"Au", "银":"Ag", "硫":"S",
         "钨":"W","锡":"Sn","镍":"Ni","砷":"As","钴":"Co","钼":"Mo","锑":"Sb",
         "copper":"Cu", "gold":"Au", "silver":"Ag", "lead":"Pb", "zinc":"Zn", "iron":"Fe",
         "sulfur":"S", "sulphur":"S", "fixedc":"Fixed C", "固定碳":"Fixed C"}
SPECIES = re.compile(r"(?:[A-Z][a-z]?\d*){1,4}")
REAGENT_ABBREVIATIONS = {"PAX", "MIBC", "SIBX", "SIPX", "SBX", "SHMP", "DDA", "SEX", "ADD"}


def checked_layout(layout):
    for element in list(layout.axes):
        if element in REAGENT_ABBREVIATIONS:
            del layout.axes[element]
            layout.cautions.append(f"{element} 疑似药剂缩写，不关联为产品组分，原列保留")
    return layout if layout.axes else None


def compact(label):
    return re.sub(r"g[·⋅.]?t(?:\^)?[−-]1", "g/t", clean(label).replace(" ", ""), flags=re.I)


def axis(header):
    basis = "unspecified"
    marks = BASIS.findall(header)
    if marks:
        if len(marks) != 1 or not re.search("回收率|recovery|ε",header,re.I):
            return
        basis = "stage" if marks[0].lower() in ("作业","stage") else "overall"
        header = BASIS.sub("",header.replace("总回收率","回收率"))
    matches = METRIC.findall(header)
    if len(matches) != 1:
        return
    role = "grade" if matches[0].lower() in ("品位", "grade", "assay", "ω") else "recovery"
    units = re.findall(r"%|g/t", header, re.I)
    if len(units) != 1 or (role == "recovery" and units[0] != "%"):
        return
    token = re.sub(r"[/,()·:\[\]]", "", re.sub(r"%|g/t", "", METRIC.sub("", header), flags=re.I))
    element = NAMES.get(token.lower(), token)
    if element != "Fixed C" and not SPECIES.fullmatch(element):
        return
    return element, role, units[0].lower(), basis


@dataclass
class Layout:
    headers: list
    product: int
    mass: int | None = None
    conditions: dict = field(default_factory=dict)
    axes: dict = field(default_factory=dict)
    cautions: list = field(default_factory=list)
    conflicts: dict = field(default_factory=dict)
    product_label: str | None = None
    overall_column: int | None = None
    centered: bool = False
    header_typo: bool = False


def mixed_layout(top, sub):
    """Recover independent columns only when both groups have the same unique analytes.

    A star may change a unit. Never remove a footnote marker and assume percent.
    """
    n = (len(top)-2)//2
    if (n < 2 or len(top) != 2*n+2 or not PRODUCT.fullmatch(top[0])
            or not YIELD.fullmatch(top[1]) or any(sub[:2])
            or not re.fullmatch(r"(?i)(?:grade|品位)[/(]*%\)?", top[2])
            or not re.fullmatch(r"(?i)(?:recovery|回收率)[/(]*%\)?", top[2+n])
            or any(top[3:2+n] + top[3+n:])):
        return
    groups = []
    for start in (2,2+n):
        cols = {}
        for i in range(start,start+n):
            m = re.fullmatch(r"((?:[A-Z][a-z]?\d*){1,4})(\*{1,2}|\(g/t\)|/g/t)?", sub[i])
            if not m or m[1] in cols:
                return
            cols[m[1]] = (i,m[2] or "")
        groups.append(cols)
    grades, recoveries = groups
    if grades.keys() != recoveries.keys():
        return
    layout = Layout([a+b for a,b in zip(top,sub)],0,1)
    for element,(gi,gm) in grades.items():
        ri,rm = recoveries[element]
        if "*" in gm+rm:
            layout.cautions.append(f"{element} 第 {gi+1}、{ri+1} 列含星号，须核对脚注和单位，保留原列")
            continue
        unit = "g/t" if gm else "%"
        pair = layout.axes[element] = {"grade": (gi,unit,"unspecified")}
        if rm:
            layout.cautions.append(f"{element} 第 {ri+1} 列回收率子表头为 g/t，单位冲突，回收率留空")
            layout.conflicts[element] = ri
        else:
            pair["recovery"] = (ri,"%","unspecified")
        layout.headers[gi] = f"{top[2]} {sub[gi]}"
        layout.headers[ri] = f"{top[2+n]} {sub[ri]}"
    return checked_layout(layout)


def schema(headers):
    products = [i for i,s in enumerate(headers) if PRODUCT.fullmatch(s)]
    if not products:
        products = [i for i,s in enumerate(headers) if SAMPLE.fullmatch(s)]
    if len(products)!=1:
        return
    layout = Layout(headers, products[0])
    for i,label in enumerate(headers):
        if i == layout.product:
            continue
        if YIELD.fullmatch(label):
            if layout.mass is not None:
                return
            layout.mass = i
        elif CONDITION.fullmatch(label) or SAMPLE.fullmatch(label) or dose_column(label):
            if label.casefold() in (s.casefold() for s in layout.conditions):
                return
            layout.conditions[label] = i
        elif (key := axis(label)):
            element, role, unit, basis = key
            pair = layout.axes.setdefault(element, {})
            if role in pair:
                return
            pair[role] = (i, unit, basis)
        else:
            return
    return checked_layout(layout)


def value(s, unit="%"):
    s = clean(s).removesuffix("%").strip() if unit == "%" else clean(s)
    if re.fullmatch(r"(?:\d{1,7}(?:\.\d+)?|\.\d+)", s) and float(s) <= (100 if unit == "%" else 1e6):
        return s


def grouped(headers):
    """Map split percent headings by analyte name, keeping yield and recovery bases separate."""
    pos = next((i for i,h in enumerate(headers) if PRODUCT.fullmatch(h)), None)
    if pos is None or pos > 3 or len(headers) < pos+6 or not YIELD.fullmatch(headers[pos+1]):
        return
    n, odd = divmod(len(headers)-pos-2, 2)
    if odd or n < 2:
        return
    start = pos+2
    axes = []
    for part, marker in [(headers[start:start+n], r"品位|grade"),
                         (headers[start+n:], r"(?:作业|总|全流程|对原矿)?回收率|(?:stage|overall)?recovery")]:
        labels = [m for s in part for m in re.findall(marker, s, re.I)]
        if len(labels) != 1 or sum(s.count("%") for s in part) != 1:
            return
        elems = [re.sub(r"[/,%()]", "", re.sub(marker, "", s, flags=re.I)) for s in part]
        if len(set(elems)) != n or not all(SPECIES.fullmatch(s) for s in elems):
            return
        axes.append((labels[0],elems))
    if set(axes[0][1]) == set(axes[1][1]):
        return schema(headers[:start]+[el+label+"%" for label, cols in axes for el in cols])


def heading(row):
    return any(PRODUCT.fullmatch(compact(s)) or SAMPLE.fullmatch(compact(s)) for s in row)


def transposed_warnings(rows):
    """Surface transposed data with uncertainty without assigning product relationships."""
    for start, row in enumerate(rows[:3]):
        if len(row)<4 or not any(SKIP.fullmatch(clean(s)) for s in row[1:]):
            continue
        if sum(bool(clean(s)) for s in row[1:])<3:
            continue
        messages=[]
        for i,values in enumerate(rows[start+1:],start+2):
            if len(values)!=len(row) or not clean(values[0]):
                continue
            cols = [str(j) for j,s in enumerate(values[1:],2) if
                    re.fullmatch(r"[+−-]?\d+(?:\.\d+)?±\d+(?:\.\d+)?%?",compact(s))]
            if len(cols)>=2:
                messages.append((i,f"疑似横排产品表，第 {'、'.join(cols)} 列含 ±，请保留不确定度并核对单位与给矿口径，不作为精确单值"))
        if len(messages)>=2:
            return messages
    return []


def resolve(rows, start):
    """Read up to three tiers. Propagate only an explicit group above subordinate labels."""
    top = list(map(compact,rows[start]))
    layout = schema(top) or grouped(top)
    if layout:
        return layout, 1
    for depth in (2,3):
        layers = [list(map(compact,r)) for r in rows[start:start+depth]]
        if len(layers)<depth or any(len(r)!=len(top) or heading(r) for r in layers[1:]):
            break
        if any(any(re.fullmatch(r"\d+(?:\.\d+)?",s) for s in layer) for layer in layers[1:]):
            break
        merged = [""] * len(top)
        for k,layer in enumerate(layers):
            group = ""
            for i,s in enumerate(layer):
                if s:
                    group = s if METRIC.search(s) or (SPECIES.fullmatch(s) and s!="T") or s in NAMES else ""
                if not s and k+1 < depth and layers[k+1][i]:
                    s = group
                merged[i] += s
        layout = schema(merged)
        if not layout and depth == 2:
            layout = mixed_layout(*layers)
        if layout:
            return layout, depth
    return None, 1


def analyze(rows, spans=(), *, header_source=None, summaries=(), disputed=()):
    """Return complete links, incomplete links, and auditable reasons for abstaining.

    spans explicitly identify vertically merged grid cells, using 1-based row/column.
    A plain blank cell never inherits a condition.
    """
    result = dict(experiments=[], partial=[], issues=[], headers=[])
    inherited = {(s["row"],s["column"]):s["from_row"] for s in spans}
    def issue(row,reason):
        result["issues"].append(dict(row=row,reason=reason))
    layout = None
    i = 0
    barrier = 0
    if header_source:
        layout, depth = resolve(header_source["rows"], 0)
        if layout:
            result["headers"].append(dict(row=header_source["row"], page=header_source["page"],
                                          depth=depth, labels=layout.headers))
    from .product_layouts import special, summary_row, missing_reason
    first = special(rows) if not header_source else None
    while i<len(rows):
        row = rows[i]
        index = i+1
        if (i==0 and first) or heading(row):
            layout,depth = first if i==0 and first else resolve(rows,i)
            if not layout:
                issue(index,"表头无法唯一确定组分、指标、单位或条件列")
            else:
                result["headers"].append(dict(row=index, depth=depth, labels=layout.headers))
                for caution in layout.cautions:
                    issue(index,caution)
            i += depth
            barrier = i
            continue
        i += 1
        if layout is None:
            continue
        if len(row)!=len(layout.headers):
            issue(index,"行列数与表头不符")
            barrier=index
            continue
        product = layout.product_label or clean(row[layout.product])
        if summary_row(layout,row,product):
            issue(index,"给矿、汇总或全量行仅保留原列，不作为独立产品")
            barrier=index
            continue
        if (SKIP.fullmatch(product) or index in summaries or
                (re.fullmatch(r"(?:给矿|原矿)\s*.{1,40}\s*\(\s*\)",product)
                 and layout.mass is not None and float(value(row[layout.mass]) or 0)==100)):
            barrier=index
            continue
        if not product or re.fullmatch(r"[\d. %+-]+",product):
            issue(index,"产品名称缺失或疑似错列")
            continue
        conditions, sources = {}, {}
        for label,col in layout.conditions.items():
            src = inherited.get((index,col+1),index) if not clean(row[col]) else index
            if not barrier<src<=index or len(rows[src-1])<=col:
                src=index
            conditions[label]=clean(rows[src-1][col])
            sources[label]=dict(row=src,column=col+1)
        y=value(row[layout.mass]) if layout.mass is not None else None
        sample=next((v for k,v in conditions.items() if SAMPLE.fullmatch(k)), None)
        for element,cols in layout.axes.items():
            gi,unit,_=cols.get("grade",(None,None,None))
            ri,_,basis=cols.get("recovery",(None,None,"unspecified"))
            g=value(row[gi],unit) if gi is not None else None
            r=value(row[ri]) if ri is not None else None
            item=dict(row=index,product=product,element=element,grade=g,unit=unit,
                      recovery_pct=r,yield_pct=y,basis=basis,sample=sample,
                      condition=next(iter(conditions.values())) if len(conditions)==1 else
                            (" | ".join(f"{k}={v}" for k,v in conditions.items()) or None),
                      conditions=conditions,condition_sources=sources,product_column=layout.product+1,
                      header_row=result["headers"][-1]["row"],
                      **({"header_page":header_source["page"]} if header_source else {}),
                      grade_column=gi+1 if gi is not None else None,
                      recovery_column=ri+1 if ri is not None else None,
                      yield_column=layout.mass+1 if layout.mass is not None else None)
            if layout.product_label:
                item["product_from_header"]=True
            if layout.header_typo:
                item["header_typo"]=True
            if layout.overall_column is not None:
                item["overall_column"]=layout.overall_column+1
                item["overall_recovery_pct"]=value(row[layout.overall_column])
                if not item["overall_recovery_pct"]:
                    issue(index,"对原矿回收率缺失或无效，不能用作业回收率补齐")
            reasons = [f"{k}缺失" for k,v in conditions.items() if MISSING.fullmatch(v)]
            if index in disputed:
                reasons.append("该组产率或回收率合计异常，保留原值待复核")
            for label, raw in conditions.items():
                dose = dose_column(label)
                if dose and not MISSING.fullmatch(raw) and dose_value(raw, dose) is None:
                    reasons.append(label+"用量不明确或与列单位不符")
            for name,val,column in (("产率",y,layout.mass),("品位",g,gi),("回收率",r,ri)):
                if name=="回收率" and element in layout.conflicts:
                    item["recovery_column"] = layout.conflicts[element]+1
                    reasons.append("回收率子表头与百分比单位冲突，原值仅作证据")
                elif val is None:
                    reasons.append(name+("列缺失" if column is None else "缺失、超界或有限定符"))
            if reasons:
                issue(index,element+" · "+"、".join(reasons))
                item["reasons"]=reasons
                if g is not None or r is not None:
                    result["partial"].append(item)
            else:
                result["experiments"].append(item)
    if not result["headers"] and not result["issues"]:
        for row,reason in transposed_warnings(rows):
            issue(row,reason)
        if not result["issues"]:
            issue(None,missing_reason(rows))
    return result


def experiments(rows):
    return analyze(rows)["experiments"]
