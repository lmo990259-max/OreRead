"""Additional explicit table layouts. Never compute a missing assay, mass or recovery."""
import re

from .dose_columns import dose_column
from .extraction import (CONDITION, PRODUCT, SPECIES, YIELD, Layout, axis, checked_layout,
                         clean, compact, schema, value)


def repeated_product(head):
    """A single product named separately on each of three measurement headers."""
    if not 4 <= len(head) <= 9:
        return
    cols = [re.fullmatch(r"((?:粗选|精选|扫选)?(?:精矿|尾矿|中矿))(.+)", h) for h in head[-3:]]
    if not all(cols) or len({m[1] for m in cols}) != 1:
        return
    mass, assay, rec = (m[2] for m in cols)
    grade = axis(assay)
    if not YIELD.fullmatch(mass) or not grade or grade[1]!="grade":
        return
    element = grade[0]
    if re.fullmatch(r"(?:作业|总|全流程|对原矿)?回收率/?%",rec):
        rec = element+rec
    recovery = axis(rec)
    if not recovery or recovery[:2] != (element,"recovery"):
        return
    j = len(head)-3
    layout = Layout(head,j,j,product_label=cols[0][1])
    layout.axes[element] = dict(grade=(j+1,grade[2],"unspecified"),recovery=(j+2,"%",recovery[3]))
    for i,h in enumerate(head[:j]):
        if h in layout.conditions:
            return
        if h in ("药剂用量/(g/t)","药剂用量/g/t"):
            # A free-form reagent program is not one named numeric dose.
            h = "药剂组合原文(g/t)"
        elif not (CONDITION.fullmatch(h) or dose_column(h) or
                  re.fullmatch(r"(?:入浮)?矿泥种类|矿浆浓度(?:\(质量分数\))?/%",h)):
            return
        if h in layout.conditions:
            return
        layout.conditions[h]=i
    return checked_layout(layout)


def dual_basis(head):
    """Attach only stage recovery to stage yield. Keep overall in a separate source field."""
    if (len(head)!=5 or not PRODUCT.fullmatch(head[0]) or
            not head[1].startswith("作业") or not YIELD.fullmatch(head[1])):
        return
    grade=axis(head[2])
    if not grade or grade[1]!="grade":
        return
    stage = [i for i in (3,4) if "作业" in head[i]]
    overall = [i for i in (3,4) if "对原矿" in head[i]]
    if len(stage)!=1 or len(overall)!=1 or stage==overall:
        return
    combined = "".join(head[3:])
    if (combined.count("%")!=1 or combined.count("回收率")!=1 or
            re.sub(r"作业|对原矿|回收率|[/()%]","",combined)!=grade[0]):
        return
    layout=Layout(head,0,1,overall_column=overall[0])
    layout.axes[grade[0]]=dict(grade=(2,grade[2],"unspecified"),recovery=(stage[0],"%","stage"))
    return checked_layout(layout)


def centered(head,sub):
    """Require two complete groups of equal width and a bijection by analyte."""
    n,odd=divmod(len(head)-2,2)
    if (not 2<=n<=8 or odd or len(sub)!=len(head) or any(sub[:2]) or
            head[0].casefold()!="name" or not YIELD.fullmatch(head[1])):
        return
    names=[]
    for start,pattern in ((2,r"(?:grade|garde|assay)[,/(]*%\)?"),(2+n,r"recovery[,/(]*%\)?")):
        labels=[s for s in head[start:start+n] if s]
        keys=sub[start:start+n]
        if (len(labels)!=1 or not re.fullmatch(pattern,labels[0],re.I) or
                len(set(keys))!=n or not all(SPECIES.fullmatch(s) for s in keys)):
            return
        names.append(keys)
    if set(names[0])!=set(names[1]):
        return
    layout=schema(["Product",head[1]]+[e+"grade%" for e in names[0]]+
                  [e+"recovery%" for e in names[1]])
    if layout and len(layout.axes)==n:
        layout.centered=True
        if any("garde" in h.lower() for h in head):
            layout.header_typo=True
            layout.cautions.append("原表疑似将 Grade 写成 Garde。仅按对应的双组组分列关联，请复核原表")
        return layout


def special(rows):
    if not rows:
        return
    head=list(map(compact,rows[0]))
    layout=repeated_product(head) or dual_basis(head)
    if layout:
        return layout,1
    if len(rows)>1:
        layout=centered(head,list(map(compact,rows[1])))
        if layout and any(row and re.search(r"(?i)\b(?:concentrates?|tailings?|middlings?|products?)\b",
                                              clean(row[0])) for row in rows[2:]):
            return layout,2


def summary_row(layout, row, product):
    if layout.centered:
        return bool(re.search(r"(?i)(?:^|\s)(?:sub)?total(?:\s|$)|^(?:raw )?ore$|^(?:test|run|experiment)\b",product))
    if layout.overall_column is not None:
        return value(row[layout.mass]) is not None and float(value(row[layout.mass]))==100
    return False


def missing_reason(rows):
    labels = " ".join(clean(s) for row in rows[:2] for s in row if s)
    if re.search("grade|品位",labels,re.I) and re.search("recovery|回收率",labels,re.I):
        if re.search("predicted|预测",labels,re.I):
            return "表中包含预测值，不与实测指标混用"
        if not re.search("yield|mass|weight|产率",labels,re.I):
            return "含品位和回收率，未识别明确产率列，不能建立完整产品记录"
    if re.search("distribution proportion",labels,re.I):
        return "分布比例不自动视为回收率，需核对原文定义与独立产率"
    return "未定位可核实的产品表头，保留原始分列"
