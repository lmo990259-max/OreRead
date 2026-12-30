"""Conservative support for horizontal-rule-separated, centred test blocks."""
import re
from bisect import bisect_right
from .extraction import clean, SKIP, SPECIES


def ruled_products(page, box):
    l,t,r,b=box
    edges=[]
    for y in sorted(e["top"] for e in page.edges if e["orientation"]=="h"
                    and abs(e["x0"]-l)<5 and abs(e["x1"]-r)<5 and t-1<=e["top"]<=b+1):
        if not edges or y-edges[-1]>3:
            edges.append(y)
    if len(edges)<3:
        return
    words=page.crop(box).extract_words(x_tolerance=1.3,y_tolerance=2)
    cx=lambda w:(w["x0"]+w["x1"])/2
    cy=lambda w:(w["top"]+w["bottom"])/2
    header=[w for w in words if cy(w)<edges[1]]
    def column(pattern):
        hits=[w for w in header if re.fullmatch(pattern,w["text"],re.I)]
        return hits[0] if len(hits)==1 else None
    prod=column(r"products?|产品")
    mass=column(r"(?:yield|产率)/?%")
    grade=column(r"(?:grade|品位)/?%")
    recovery=column(r"(?:recovery|回收率)/?%")
    if not (prod and mass and grade and recovery and cx(prod)<cx(mass)<cx(grade)<cx(recovery)):
        return
    first=[w for w in header if w["x1"]<prod["x0"]]
    title=" ".join(w["text"] for w in sorted(first,key=lambda w:(round(cy(w)/4),cx(w))))
    if not re.fullmatch(r"(?i)(?:(?:flotation\s+)?test\s+)?conditions?|试验条件|浮选条件|条件",title):
        return
    sub=sorted([w for w in header if w["x0"]>mass["x1"] and
                cy(w)>max(cy(grade),cy(recovery))+3],key=cx)
    n=len(sub)//2
    labels=[w["text"] for w in sub]
    if (not 1<=n<=6 or len(sub)!=2*n or labels[:n]!=labels[n:] or len(set(labels))!=n
            or not all(SPECIES.fullmatch(e) for e in labels)):
        return
    if not cx(sub[n-1])< (cx(grade)+cx(recovery))/2 <cx(sub[n]):
        return
    centers=[(min(w["x0"] for w in first)+max(w["x1"] for w in first))/2,cx(prod),cx(mass),*map(cx,sub)]
    cuts=[(a+b)/2 for a,b in zip(centers,centers[1:])]
    rows=[["Condition","Product","Yield %"]+[v+" grade %" for v in labels[:n]]
          +[v+" recovery %" for v in labels[n:]]]
    sources={}
    for y0,y1 in zip(edges[1:],edges[2:]):
        group=[w for w in words if y0<cy(w)<y1]
        conditions=sorted([w for w in group if cx(w)<cuts[0]],key=cx)
        if (not conditions or max(map(cy,conditions))-min(map(cy,conditions))>3 or
                abs(cy(conditions[0])-(y0+y1)/2)>max(4,.18*(y1-y0))):
            return
        condition=" ".join(w["text"] for w in conditions)
        if condition in sources:
            return
        sources[condition]=dict(bbox=[l,y0,cuts[0],y1],label=title)
        lines=[]
        for w in sorted((w for w in group if cx(w)>=cuts[0]),key=cy):
            if not lines or abs(cy(w)-cy(lines[-1][0]))>3:
                lines.append([])
            lines[-1].append(w)
        if len(lines)<3:
            return
        for j,line in enumerate(lines):
            cells=[[] for _ in centers]
            for w in sorted(line,key=cx):
                cells[bisect_right(cuts,cx(w))].append(w["text"])
            row=[" ".join(col) for col in cells]
            if (not row[1] or any(not re.fullmatch(r"\d+(?:\.\d+)?",v) for v in row[2:])
                    or any(float(v)>100 for v in row[2:])):
                return
            summary=bool(SKIP.fullmatch(clean(row[1])))
            if summary!=(j==len(lines)-1) or (summary and float(row[2])!=100):
                return
            row[0]=condition
            rows.append(row)
    return dict(method="ruled_groups",rows=rows,bbox=box,condition_sources=sources,
                source_headers=[[w["text"] for w in header]])
