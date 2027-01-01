"""Conservative three-line product tables with a centred left-hand test column.

Read numeric and product baselines independently. On some embedded fonts Chinese
labels and Western digits have different vertical metrics on the same line.
"""
import re
from statistics import median

from .extraction import CONDITION, SKIP, compact, clean, grouped, schema

NUMBER = re.compile(r"\d{1,6}(?:\.\d+)?")


def cx(word):
    return (word["x0"] + word["x1"]) / 2


def cy(word):
    return (word["top"] + word["bottom"]) / 2


def condition_title(first):
    name = compact(first).replace("产品", "").replace("名称", "")
    if name.startswith("磁场强度/") and re.fullmatch(r"磁场强度/(?:[-−]1\(kA·m\)|\(kA·m[-−]1\))",name,re.I):
        name = "磁场强度/(kA·m-1)"
    return name if CONDITION.fullmatch(name) else None


def note_headers(first,note):
    """Only attach a uniquely numbered unit exception inside a paired grade block."""
    title=condition_title(first[0])
    n,odd=divmod(len(first)-2,2)
    if not title or odd or not 2<=n<=6:
        return
    m=re.fullmatch(r"(\d{1,2}\))单位为g/t[。.]?",compact(note))
    if not m:
        return
    mark=m[1]
    labels=list(map(compact,first[2:]))
    if sum(h.count(mark) for h in labels)!=1:
        return
    marked=[i for i,h in enumerate(labels) if mark in h]
    k=marked[0]
    if k>=n or not re.search(re.escape(mark)+r"[A-Z]|[a-zA-Z0-9]"+re.escape(mark)+r"$",labels[k]):
        return
    labels[k]=labels[k].replace(mark,"")
    start=[title,"产品名称",compact(first[1])]
    layout=grouped(start+labels)
    if not layout or len(layout.axes)!=n or layout.cautions:
        return
    out=layout.headers[:]
    out[3+k]=out[3+k].replace("%","(g/t)")
    return out


def is_subtotal(names,values):
    """Exclude a labelled subtotal only if both yield and all recoveries add up."""
    ids=[i for i,p in enumerate(names) if re.fullmatch(r"(?:合并|合计|汇总|小计)(?:精矿|中矿|尾矿)",p)]
    if len(ids)!=1:
        return
    k=ids[0]
    if k<2 or k>=len(names)-2 or any(names[k][-2:] not in s for s in names[:k]):
        return
    for col in (0,*range(1+(len(values[0])-1)//2,len(values[0]))):
        if abs(sum(float(r[col]) for r in values[:k])-float(values[k][col]))>.25:
            return
    return k


def following_note(page,box):
    l,t,r,b=box
    if b+7>=page.bbox[3]:
        return
    words=page.filter(lambda w:w.get("top",0)>b+.4).crop(
        (l,b,r,min(b+18,page.bbox[3]))).extract_words(x_tolerance=1.3,y_tolerance=2)
    return "".join(clean(w["text"]) for w in sorted(words,key=cx))


def group_value(words, top, bottom, title):
    if not words or len(words)>9:
        return
    extent = (min(map(cy,words)) + max(map(cy,words))) / 2
    if abs(extent - (top+bottom)/2) > max(3,.21*(bottom-top)):
        return
    words = sorted(words, key=lambda w: (round(cy(w)/3), cx(w)))
    parts = [compact(w["text"]) for w in words]
    if title=="浮选工艺" and len(parts)>1:
        # Compensate for displaced western parentheses around a CJK modifier.
        from .column_products import join_lines
        label=compact(join_lines(words,5.5))
        if (label.count("工艺")==1 and label.count("(")==label.count(")")<=1 and
                re.fullmatch(r"[一-龥]{1,18}工艺(?:\([^()]{1,18}\))?",label)):
            return label
        return
    label = "".join(parts)
    if not label or len(label)>64 or label in ("—","-","/"):
        return
    if title.startswith("磁场强度") or title.endswith("/%"):
        if len(parts)!=1 or not NUMBER.fullmatch(label):
            return
        if title.endswith("/%") and float(label)>100:
            return
    elif len(words)>1 and max(map(cy,words))-min(map(cy,words))>3:
        # Don't concatenate vertically adjacent independent condition labels.
        if not ("+" in parts or (len(parts)==2 and parts[-1] in ("黄药","黑药","硅酸钠","起泡剂"))
                or ("细度" in title and re.fullmatch(r"-?\d+(?:\.\d+)?(?:μm|mm)占\d+(?:\.\d+)?%",label))):
            return
    return label


def extract_block(words, top, bottom, left, right, count):
    # Work in physical column order. Do not reuse the text order from the PDF.
    body = [w for w in words if top+2 < cy(w) <= bottom+2]
    conditions = [w for w in body if cx(w)<left]
    names = [w for w in body if left<=cx(w)<right]
    numeric = [w for w in body if cx(w)>=right]
    lines=[]
    for w in sorted(numeric,key=cy):
        if not NUMBER.fullmatch(clean(w["text"])):
            return
        if not lines or cy(w)-cy(lines[-1][0])>3:
            lines.append([])
        lines[-1].append(w)
    if not 3<=len(lines)<=15 or any(len(line)!=count for line in lines):
        return
    lines = [sorted(line,key=cx) for line in lines]
    labels = sorted((w for w in names if not compact(w["text"]).isdigit()),key=cy)
    if len(labels)!=len(lines):
        return
    steps = (bottom-top)/len(lines)
    products = [compact(w["text"]) for w in labels]
    suffixes = set()
    for w in names:
        if not compact(w["text"]).isdigit():
            continue
        row = min(range(len(lines)),key=lambda j:abs(cy(w)-cy(lines[j][0])))
        if (row in suffixes or cx(w)<=cx(labels[row]) or
                abs(cy(w)-cy(lines[row][0]))>steps*.32):
            return
        suffixes.add(row)
        products[row]+=compact(w["text"])
    if not (SKIP.fullmatch(products[-1]) or products[-1] in ("粗精矿","混合精矿") or
            re.fullmatch(r"(粗选|精选|扫选)给矿",products[-1])):
        return
    if (len(set(products))!=len(products) or any(SKIP.fullmatch(s) or
            not re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9.+-]{1,25}",s) for s in products[:-1])):
        return
    for i,line in enumerate(lines):
        mid = top+(i+.5)*steps
        if abs(cy(labels[i])-mid)>.47*steps or abs(median(map(cy,line))-mid)>.74*steps:
            return
    values = [[clean(w["text"]) for w in line] for line in lines]
    if any(float(v)>100 for row in values for v in row):
        return
    # Closure is an extra rejection check. It never determines an unknown cell.
    subtotal = is_subtotal(products,values)
    closed = True
    for col in (0,*range(1+(count-1)//2,count)):
        if float(values[-1][col])!=100:
            return
        if abs(sum(float(r[col]) for j,r in enumerate(values[:-1]) if j!=subtotal)-100)>.25:
            closed = False
    return conditions, products, values, [list(map(cx,line)) for line in lines], closed


def stacked_products(page, box, aligned):
    first = aligned[0]
    if not 6<=len(first)<=14 or "产品" not in clean(first[0]):
        return
    title = condition_title(first[0])
    if not title:
        return
    headers = [title,"产品名称",*map(compact,first[1:])]
    layout = grouped(headers)
    note=None
    if not layout and any(re.search(r"\d+\)",compact(h)) for h in first[2:]):
        note=following_note(page,box)
        headers=note_headers(first,note) if note else None
        if not headers:
            return
        layout=schema(headers)
    if not layout or len(layout.axes)*2 != len(headers)-3 or layout.cautions:
        return
    l,top,r,bottom = box
    edges=[]
    for y in sorted(e["top"] for e in page.edges if e["orientation"]=="h"
                    and abs(e["x0"]-l)<5 and abs(e["x1"]-r)<5 and top-1<=e["top"]<=bottom+1):
        if not edges or y-edges[-1]>3:
            edges.append(y)
    if note and len(edges)==3:
        # A rule spanning from product to the right edge separates adjacent test blocks.
        partial=[e for e in page.edges if e["orientation"]=="h" and abs(e["x1"]-r)<5
                 and l+12<e["x0"]<l+(r-l)*.35 and edges[1]+4<e["top"]<bottom-4]
        if not partial or max(e["x0"] for e in partial)-min(e["x0"] for e in partial)>2:
            return
        edges=sorted(edges+[e["top"] for e in partial])
    if not 4<=len(edges)<=50:
        return
    words = page.crop(box).extract_words(x_tolerance=1.3,y_tolerance=2)
    head = [w for w in words if cy(w)<=edges[1]+2]
    anchor = [w for w in head if compact(w["text"]) in ("产品","产品名称")]
    mass = [w for w in head if "产率" in compact(w["text"])]
    if len(anchor)!=1 or len(mass)!=1:
        return
    prod = cx(anchor[0])
    column = [w for w in head if w["x1"]<anchor[0]["x0"]]
    if not column or cx(mass[0])<=prod+10:
        return
    left = (prod+(min(w["x0"] for w in column)+max(w["x1"] for w in column))/2)/2
    right = (prod+cx(mass[0]))/2
    if note:
        right+=min(4,(cx(mass[0])-prod)*.12)
    rows, sources, summaries, positions = [headers], {}, [], []
    disputed = []
    for y0,y1 in zip(edges[1:],edges[2:]):
        block=extract_block(words,y0,y1,left,right,len(headers)-2)
        if block is None:
            return
        cond,products,values,points,closed=block
        if not closed:
            disputed.extend(range(len(rows)+1,len(rows)+len(products)))
        label=group_value(cond,y0,y1,title)
        if not label or label in sources:
            return
        sources[label]=dict(bbox=[l,y0,left,y1],label=title)
        subtotal=is_subtotal(products,values)
        if subtotal is not None:
            summaries.append(len(rows)+subtotal+1)
        positions.extend(points)
        rows.extend([[label,name,*row] for name,row in zip(products,values)])
        summaries.append(len(rows))
    centers=[median(col) for col in zip(*positions)]
    gap=min(b-a for a,b in zip(centers,centers[1:]))
    if gap<9 or any(abs(x-y)>gap*.42 for line in positions for x,y in zip(line,centers)):
        return
    return dict(bbox=list(box),method="ruled_groups",rows=rows,source_headers=[first]+([[note]] if note else []),
                **({"unit_note":note} if note else {}),
                condition_sources=sources,summary_rows=summaries,disputed_rows=disputed)
