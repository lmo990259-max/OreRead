"""Link a process yield only to a recovery explicitly reported per process."""
import re

from .extraction import clean, compact, value, axis, REAGENT_ABBREVIATIONS
from .stacked import cx


def outlets(rows,group,current):
    if (len(rows)!=2 or not group or not re.fullmatch(r"\d+(?:\.\d+)?",current)
            or any(len(r)!=6 or not all(value(s) for s in r[1:]) for r in rows)
            or {r[0].lower() for r in rows}!={"concentrate","tailings"}):
        return
    if any(abs(sum(float(value(r[k])) for r in rows)-100)>.25 for k in (1,5)):
        return
    return [[group,current,r[0],r[1],r[4],r[5]] for r in rows]


def stage_table(page,box,raw):
    """Require an explicit yield hierarchy, ruled outlet pairs and a single shared current."""
    if not raw or not re.search(r"yield.*concentrate.*ore.*grade.*recovery.*current",
                                " ".join(map(clean,raw[0])),re.I):
        return
    l,t,r,b=box
    bars=sorted(e["top"] for e in page.edges if e["orientation"]=="h" and
                abs(e["x0"]-l)<5 and abs(e["x1"]-r)<5 and t-1<=e["top"]<=b+1)
    if not 5<=len(bars)<=60 or any(y-x<6 for x,y in zip(bars,bars[1:])):
        return
    words=page.filter(lambda w:w.get("top",0)>=t-.3).crop(box).extract_words(x_tolerance=1.3,y_tolerance=2)
    head=[w for w in words if w["top"]<bars[1]]
    def one(term):
        found=[w for w in head if compact(w["text"]).strip(",").lower()==term]
        if len(found)==1:
            return cx(found[0])
    centers=[one(k) for k in ("name","process","concentrate","ore","grade","recovery","current")]
    # The recovery qualifier repeats the word 'process' to the right of the yield block.
    if centers[0] and centers[2]:
        ps=[w for w in head if clean(w["text"]).lower()=="process" and centers[0]<cx(w)<centers[2]]
        if len(ps)==1:
            centers[1]=cx(ps[0])
    if not all(centers) or min(z-a for a,z in zip(centers,centers[1:]))<20:
        return
    if not any(e["orientation"]=="h" and t<e["top"]<bars[1] and
               centers[0]<e["x0"]<centers[1] and centers[3]<e["x1"]<centers[4] for e in page.edges):
        return
    body_header=sorted(head,key=lambda w:(round(w["top"]/5),cx(w)))
    mass=[w for w in head if centers[0]+20<cx(w)<centers[3]+25]
    if sorted(compact(w["text"]).casefold().strip(",") for w in mass)!=sorted(["yield","%","of","process","concentrate","ore"]):
        return
    mark=(centers[4]+centers[5])/2
    end=(centers[5]+centers[6])/2
    grade="".join(compact(w["text"]) for w in sorted(head,key=cx) if centers[3]+25<=cx(w)<mark)
    portion=[w for w in head if mark<=cx(w)<end]
    recovery="".join(compact(w["text"]) for w in sorted(portion,key=cx) if compact(w["text"]).lower() not in ("per","process"))
    if sorted(compact(w["text"]).casefold() for w in portion if compact(w["text"]).lower() in ("process","per"))!=["per","process"]:
        return
    if "".join(compact(w["text"]) for w in sorted(head,key=cx) if cx(w)>=end).lower() not in ("currenti,a","current,a"):
        return
    g,rec=axis(grade),axis(recovery)
    if (not g or not rec or g[0]!=rec[0] or g[1:3]!=("grade","%") or rec[1]!="recovery"
            or g[0] in REAGENT_ABBREVIATIONS):
        return
    rows=[["Condition","Current/A","Product","Stage yield %",g[0]+" grade %",g[0]+" stage recovery %"]]
    evidence={}
    group=None
    seen=set()
    for y0,y1 in zip(bars[1:],bars[2:]):
        block=[w for w in words if y0<=w["top"]<y1]
        tokens=[clean(w["text"]) for w in sorted(block,key=cx)]
        if "=" in tokens and not any(v.lower() in ("tailings","feed") for v in tokens):
            if group or not tokens or len(" ".join(tokens))>180:
                return
            group=" ".join(tokens)
            continue
        if not group:
            return
        if len(tokens)==6 and tokens[0].lower()=="feed" and all(value(v) for v in tokens[1:]):
            if any(float(value(tokens[k]))!=100 for k in (1,5)) or not any(k[0]==group for k in seen):
                return
            group=None
            continue
        current=[w for w in block if cx(w)>=end]
        if (len(current)!=1 or abs(current[0]["top"]-(y0+y1)/2)>(y1-y0)*.25 or
                not any(e["orientation"]=="h" and abs(e["x0"]-l)<5 and centers[5]<e["x1"]<centers[6]
                        and abs(e["top"]-(y0+y1)/2)<2 for e in page.edges)):
            return
        amps=clean(current[0]["text"])
        if (group,amps) in seen:
            return
        seen.add((group,amps))
        pairs=[]
        for y,z in ((y0,(y0+y1)/2),((y0+y1)/2,y1)):
            line=sorted([w for w in block if y<=w["top"]<z and cx(w)<end],key=cx)
            if len(line)!=6 or any(abs(cx(w)-a)>18 for w,a in zip(line,centers)):
                return
            pairs.append([clean(w["text"]) for w in line])
        data=outlets(pairs,group,amps)
        if not data:
            return
        for source,item in zip(pairs,data):
            rows.append(item)
            evidence[str(len(rows))]=dict(source_row=source,bbox=[l,y0,r,y1],current_A=amps)
    if group is None and seen:
        return dict(method="stage_pairs",bbox=list(box),rows=rows,stage_sources=evidence,
                    source_headers=[[clean(w["text"]) for w in body_header]])
