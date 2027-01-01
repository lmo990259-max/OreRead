"""Reconstruct repeated stream headers using the metric columns as row anchors."""
import re
from statistics import median

from .extraction import clean, compact
from .stacked import cx
from .product_layouts import repeated_product


def y(w, shift):
    return w["top"] + (shift if re.search(r"[\u4e00-\u9fff]", w["text"]) else 0)


def join_lines(words, shift):
    lines=[]
    for w in sorted(words,key=lambda a:y(a,shift)):
        if not lines or y(w,shift)-y(lines[-1][0],shift)>4:
            lines.append([])
        lines[-1].append(w)
    return " ".join(clean(w["text"]) for line in lines for w in sorted(line,key=cx))


def label(words):
    label = "".join(compact(w["text"]) for w in sorted(words,key=lambda w:(w["top"],cx(w))))
    if label=="矿浆浓度质量分数()/%":
        return "矿浆浓度(质量分数)/%"
    # Exponents may precede the baseline of the unit in the text layer.
    return re.sub(r"/[−-]1\(g[·⋅.]?t\)$","/(g/t)",label)


def align(head, body):
    anchors=sorted((w for w in head if re.fullmatch(r"(?:粗选|精选|扫选)?(?:精矿|中矿|尾矿)",compact(w["text"]))),key=cx)
    if len(anchors)!=3 or len({compact(w["text"]) for w in anchors})!=1:
        return
    centers=list(map(cx,anchors))
    gap=min(b-a for a,b in zip(centers,centers[1:]))
    if gap<24:
        return
    cut=centers[0]-gap*.47
    groups=[[w for w in head if cx(w)>=cut and min(range(3),key=lambda j:abs(cx(w)-centers[j]))==i] for i in range(3)]
    shifts=[]
    for parts in groups:
        marks=[w["top"] for w in parts if "%" in compact(w["text"])]
        roles=[w["top"] for w in parts if re.search("产率|品位|回收率",w["text"])]
        if len(marks)!=1 or len(roles)!=1 or not -2<=marks[0]-roles[0]<=8:
            return
        shifts.append(marks[0]-roles[0])
    if max(shifts)-min(shifts)>2:
        return
    shift=median(shifts)
    left=[w for w in head if cx(w)<cut]
    starts=sorted((w for w in left if re.fullmatch(r"矿浆浓度|.*用量|试验条件|(?:入浮)?矿泥种类|pH",compact(w["text"]))),key=cx)
    if not 1<=len(starts)<=2:
        return
    def condition_number(w):
        return min(range(len(starts)),key=lambda j:abs(cx(w)-cx(starts[j])))
    columns=[label([w for w in left if condition_number(w)==i]) for i in range(len(starts))]
    roles=[label(a) for a in groups]
    headers=columns+roles
    if not repeated_product(headers):
        return
    nums=[w for w in body if cx(w)>=cut]
    lines=[]
    for w in sorted(nums,key=lambda a:a["top"]):
        if not lines or w["top"]-lines[-1][0]["top"]>2:
            lines.append([])
        lines[-1].append(w)
    if not 2<=len(lines)<=60:
        return
    positions=[median(w["top"] for w in line) for line in lines]
    step=min(b-a for a,b in zip(positions,positions[1:]))
    if step<7:
        return
    buckets=[[[] for _ in starts] for line in lines]
    for w in body:
        if cx(w)>=cut:
            continue
        ranked=sorted((abs(y(w,shift)-v),i) for i,v in enumerate(positions))
        delta,k=ranked[0]
        if delta>step*.85 or ranked[1][0]-delta<1.3:
            return
        buckets[k][condition_number(w)].append(w)
    rows=[headers]
    for cells,line in zip(buckets,lines):
        line=sorted(line,key=cx)
        if len(line)!=3 or any(abs(cx(w)-x)>gap*.27 for w,x in zip(line,centers)):
            return
        rows.append([join_lines(cell,shift) for cell in cells]+[clean(w["text"]) for w in line])
    return rows


def column_table(page,box,raw):
    if not raw or len(re.findall(r"精矿|尾矿|中矿","".join(map(clean,raw[0]))))<3:
        return
    l,t,r,b=box
    bars=sorted({e["top"] for e in page.edges if e["orientation"]=="h" and
                 abs(e["x0"]-l)<5 and abs(e["x1"]-r)<5 and t+4<e["top"]<b-4})
    if not bars or bars[-1]-bars[0]>2:
        return
    words=page.filter(lambda w:w.get("top",0)>=t-.3).crop(box).extract_words(x_tolerance=1.3,y_tolerance=2)
    rows=align([w for w in words if w["top"]<bars[0]],[w for w in words if w["top"]>=bars[0]])
    if rows:
        return dict(bbox=list(box),method="column_products",rows=rows,source_headers=[raw[0]])
