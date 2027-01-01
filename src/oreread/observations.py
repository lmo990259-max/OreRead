"""Keep measured trial responses separate from product and mass-balance records."""
from bisect import bisect_right
from statistics import median
import re
from .extraction import axis, compact, clean, value, REAGENT_ABBREVIATIONS
from .stacked import cx


def proportions(text):
    return bool(re.search(r"propor(?:tion|-)\s*/?%?",text,re.I)
                and len(re.findall(r"\boverflow\b",text,re.I))>=2
                and len(re.findall(r"\bunderflow\b",text,re.I))>=2)


def measured(rows,caption):
    if (not caption or not re.search(r"\bobserved values\b",caption,re.I) or
            re.search(r"predicted|fitted|simulation|estimated",caption,re.I) or len(rows)<2):
        return
    h=rows[0]
    if not (4<=len(h)<=10 and clean(h[0]).casefold()=="run"):
        return
    grade,recovery=[axis(compact(label)) for label in h[-2:]]
    if (not grade or not recovery or grade[1:3]!=("grade","%") or recovery[1]!="recovery"
            or grade[0]!=recovery[0] or grade[0] in REAGENT_ABBREVIATIONS):
        return
    labels=["test"]
    units={}
    for i,label in enumerate(h[1:-2]):
        m=re.fullmatch(r"([A-H]:\s*[^()]{1,65})\s*\(([^()]{1,15})\)",clean(label))
        if not m or m[1][0]!=chr(65+i):
            return
        key=m[1].strip()
        labels.append(key)
        units[key]=m[2]
    labels.extend(["grade","recovery_pct"])
    units.update(grade="%",recovery_pct="%")
    records=[]
    seen=set()
    for i,r in enumerate(rows[1:],2):
        if (len(r)!=len(h) or not re.fullmatch(r"\d{1,5}",clean(r[0])) or int(r[0]) in seen
                or not all(re.fullmatch(r"[-−+]?\d{1,8}(?:\.\d+)?",clean(s)) for s in r[1:-2])
                or not value(r[-1]) or not value(r[-2])):
            return
        seen.add(int(r[0]))
        fields={k:dict(row=i,column=j+1,raw=r[j],header=h[j]) for j,k in enumerate(labels)}
        for k in ("grade","recovery_pct"):
            fields[k]["element"]=grade[0]
        records.append(dict(row=i,header_row=1,values=dict(zip(labels,map(clean,r))),units=units,
                            fields=fields,flags=["missing_yield","unknown_basis"],weak=["recovery_pct"]))
    return dict(process=records,issues=[dict(row=1,reason="只关联实测试验条件与响应。缺产率和明确产品列，不能用于产品平衡")])


def observed_tables(page,lines):
    """Align a ruled run/variables/responses table even if the first column is numeric."""
    for caption in lines:
        if not re.search(r"^Table\s+\d+.*\bobserved values\b",clean(caption["text"]),re.I):
            continue
        rules=sorted((e for e in page.edges if e["orientation"]=="h" and e["width"]>140
                      and 0<e["top"]-caption["bottom"]<55 and e["x0"]<=caption["x0"]+4
                      and e["x1"]>=caption["x1"]-4),key=lambda e:e["top"])
        if not rules:
            continue
        first=rules[0]
        l,r,top=(first[k] for k in ("x0","x1","top"))
        levels=[]
        for y in sorted(e["top"] for e in page.edges if e["orientation"]=="h" and top<=e["top"]
                        and abs(e["x0"]-l)<2 and abs(e["x1"]-r)<2):
            if not levels or y-levels[-1]>3:
                levels.append(y)
        if len(levels)<4 or levels[2]-top>95 or levels[3]-levels[2]>500:
            continue
        bottom=levels[3]
        if not (page.bbox[0]<=l<r<=page.bbox[2] and page.bbox[1]<=top<bottom<=page.bbox[3]):
            continue
        box=(l,top,r,bottom)
        words=page.filter(lambda w:w.get("top",0)>top).crop(box).extract_words(x_tolerance=1.3,y_tolerance=2)
        title=[w for w in words if w["top"]<levels[1]]
        if [clean(w["text"]).casefold() for w in sorted(title,key=cx)]!=["run","variables","responses"]:
            continue
        body=[]
        for w in sorted((w for w in words if w["top"]>=levels[2]),key=lambda w:w["top"]):
            if not body or w["top"]-body[-1][0]["top"]>2:
                body.append([])
            body[-1].append(w)
        if not 2<=len(body)<=60 or len({len(line) for line in body})!=1:
            continue
        body=[sorted(line,key=cx) for line in body]
        centers=[median(map(cx,col)) for col in zip(*body)]
        if not 4<=len(centers)<=10:
            continue
        gap=min(b-a for a,b in zip(centers,centers[1:]))
        if gap<15 or any(abs(cx(w)-center)>gap*.28 for line in body for w,center in zip(line,centers)):
            continue
        boundaries=[(a+b)/2 for a,b in zip(centers,centers[1:])]
        header=[[] for _ in centers]
        for w in words:
            if levels[1]<=w["top"]<levels[2]:
                header[bisect_right(boundaries,cx(w))].append(w)
        if header[0]:
            continue
        labels=["Run"]
        for group in header[1:]:
            parts=[]
            for w in sorted(group,key=lambda w:w["top"]):
                if not parts or w["top"]-parts[-1][0]["top"]>3:
                    parts.append([])
                parts[-1].append(w)
            text=" ".join(clean(w["text"]) for p in parts for w in sorted(p,key=cx))
            labels.append(re.sub(r"\(\s*[°◦]\s*C\s*\)","(°C)",text))
        rows=[labels]+[[clean(w["text"]) for w in line] for line in body]
        if measured(rows,caption["text"]):
            yield dict(method="observed_runs",rows=rows,bbox=list(box),caption=clean(caption["text"]),
                       source_headers=[[clean(w["text"]) for w in title],labels])
