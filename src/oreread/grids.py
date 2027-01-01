"""Use rulings first, then recover aligned numeric rows within horizontal rules."""
from collections import defaultdict, Counter
from statistics import median
import re

from .extraction import clean


def _bands(page):
    runs = defaultdict(list)
    for e in page.edges:
        if page.bbox[1]<=e["top"]<=page.bbox[3] and e["orientation"] == "h" and e["width"] > 100:
            x = round(e["x0"]/3)*3
            r = round(e["x1"]/3)*3
            runs[x,r].append(e["top"])
    for (left, right), lines in runs.items():
        if left >= right or left>page.bbox[2] or right<page.bbox[0]:continue
        edges = []
        for y in sorted(lines):
            if not edges or y - edges[-1] > 3:
                edges.append(y)
        if len(edges) < 2:
            continue
        left, right = max(page.bbox[0], left-2), min(page.bbox[2], right+2)
        region = page.crop((left, edges[0], right, edges[-1]))
        words = region.extract_words(x_tolerance=1.3, y_tolerance=3)
        captions = [w["top"] for w in words if re.match(r"(?i)^(?:表|table)\s*\d+",clean(w["text"]))]
        # A full-width "Table" label and its number are often distinct PDF words.
        for i, w in enumerate(words[:-1]):
            if not re.fullmatch(r"表|续表|table",clean(w["text"]),re.I):
                continue
            nxt = words[i+1]
            if (-1 <= nxt["x0"]-w["x1"] <= 18 and abs(nxt["top"]-w["top"]) < 9
                    and re.fullmatch(r"S?[0-9]+(?:[-.][0-9]+)*[a-z]?[.:]?",clean(nxt["text"]),re.I)):
                captions.append(w["top"])
        section = [edges[0]]
        for y in edges[1:]:
            if y-section[-1] > 185 or any(section[-1]+3 < top < y-2 for top in captions):
                if len(section) >= 2:
                    yield (left, section[0], right, section[-1])
                section = []
            section.append(y)
        if len(section) >= 2:
            yield (left, section[0], right, section[-1])


def _aligned(page, box):
    words = page.filter(lambda obj: obj.get("top",0) >= box[1]-.3).crop(box).extract_words(x_tolerance=1.3, y_tolerance=3)
    group = []
    for word in sorted(words, key=lambda w:w["top"]):
        text = clean(word["text"])
        if not re.fullmatch(r"\d+(?:\.\d+)?%?", text):
            continue
        if not group or word["top"] - group[-1][0] > 3:
            group.append((word["top"], []))
        group[-1][1].append(word)
    data = [(y, sorted(line, key=lambda w:w["x0"])) for y,line in group if len(line) >= 2]
    if len(data) < 2:
        return None
    length = Counter(len(row) for _,row in data).most_common(1)[0][0]
    if length > 25:
        return None
    samples = [row for _,row in data if len(row)==length]
    if len(samples)<2:
        return None
    centers = [median((r[i]["x0"] + r[i]["x1"])/2 for r in samples) for i in range(length)]
    if min(b-a for a,b in zip(centers,centers[1:])) < 8:
        return None
    edge = min(r[0]["x0"] for r in samples) - 2
    if edge - box[0] < 12:
        return None
    cuts = [edge]+[(a+b)/2 for a,b in zip(centers,centers[1:])]
    ys = [y for y,_ in data]
    gap = median(b-a for a,b in zip(ys,ys[1:]))
    if gap < 5:
        return None
    # Use the product label baseline to allow for displaced digits in embedded fonts.
    offsets = [min((w["top"]-y for w in words if w["x1"] <= edge
                    and abs(w["top"]-y) <= gap*.55 and not clean(w["text"]).isdigit()),
                   key=abs,default=0) for y in ys]
    split = max(0.55,min(.9,.5-median(offsets)/gap/2))
    boundaries = [y-min(gap, y-ys[i-1] if i else gap)*split for i,y in enumerate(ys)]
    from bisect import bisect_right
    bins = [[[] for _ in range(length+1)] for _ in range(len(ys)+1)]
    for w in sorted(words,key=lambda w:(round(w["top"]/3),w["x0"])):
        row = bisect_right(boundaries, w["top"])
        col = bisect_right(cuts,(w["x0"]+w["x1"])/2)
        bins[row][col].append(clean(w["text"]))
    rows = [[" ".join(c) or None for c in row] for row in bins]
    return rows if any(rows[0]) else None


def _overlap(a,b):
    left,top,right,bottom=a
    area = max(0,min(right,b[2])-max(left,b[0]))*max(0,min(bottom,b[3])-max(top,b[1]))
    return area > 0.5*min((right-left)*(bottom-top),(b[2]-b[0])*(b[3]-b[1]))



def _borderless(page):
    """A narrow, explicit text layout: caption, metrics, product/yield, components, rows."""
    lines = page.extract_text_lines(x_tolerance=1.5, return_chars=False)
    for i, caption in enumerate(lines[:-5]):
        label = clean(caption["text"])
        if not re.match(r"(?i)^Table\s*\d+[.: ]",label):
            continue
        head = [clean(v["text"]) for v in lines[i+1:i+4]]
        if not re.fullmatch(r"(?i)grade[\s(),/%]*recovery[\s(),/%]*",head[0]):
            continue
        if not re.fullmatch(r"(?i)products?\s+yield[\s(),/%]*",head[1]):
            continue
        if not (re.search(r"\(%\)\.?$",label) or
                re.fullmatch(r"(?i)grade[\s(),/]*%[\s(),/]*recovery[\s(),/]*%[\s(),/]*",head[0])
                and "%" in head[1]):
            continue
        parts = head[2].split()
        if not parts or len(parts)%2 or len(parts)>20:
            continue
        n = len(parts)//2
        if sorted(parts[:n])!=sorted(parts[n:]) or len(set(parts[:n]))!=n:
            continue
        if not all(re.fullmatch(r"(?:[A-Z][a-z]?\d*){1,4}",s) for s in parts):
            continue
        headers = ["Product","Yield %"]+[e+" grade %" for e in parts[:n]]
        headers += [e+" recovery %" for e in parts[n:]]
        rows = [headers]
        count = len(parts)+1
        for line in lines[i+4:]:
            tokens = clean(line["text"]).split()
            if len(tokens)<=count or not all(re.fullmatch(r"\d+(?:\.\d+)?",v) for v in tokens[-count:]):
                break
            name = " ".join(tokens[:-count])
            if not re.search(r"[a-z]",name,re.I) or len(name)>70:
                break
            rows.append([name]+tokens[-count:])
        if len(rows)<3:
            continue
        region = lines[i+1:i+3+len(rows)]
        box = [min(l["x0"] for l in region), region[0]["top"],
               max(l["x1"] for l in region), region[-1]["bottom"]]
        yield dict(bbox=box, method="grouped_text", rows=rows, caption=label, source_headers=head)


def segmented_rules(edges):
    """Join touching horizontal fragments, then group matching full-width rulers."""
    levels=[]
    for e in sorted((e for e in edges if e["orientation"]=="h" and e["width"]>10),key=lambda e:e["top"]):
        if not levels or e["top"]-levels[-1][0]["top"]>1.6:
            levels.append([])
        levels[-1].append(e)
    bands=[]
    for group in levels:
        run=[]
        for e in sorted(group,key=lambda e:e["x0"]):
            if run and abs(e["x0"]-run[-1][0])<=1 and abs(e["x1"]-run[-1][1])<=1:
                continue
            if run and abs(e["x0"]-run[-1][1])>1.8:
                run=[]
                break
            run.append((e["x0"],e["x1"]))
        if not run or run[-1][1]-run[0][0]<140:
            continue
        cuts=[p[0] for p in run]+[run[-1][1]]
        y=group[0]["top"]
        for band in bands:
            a,first=band[0]
            if abs(first[0]-cuts[0])<2 and abs(first[-1]-cuts[-1])<2 and y-band[-1][0]<190:
                band.append((y,cuts))
                break
        else:
            bands.append([(y,cuts)])
    for band in bands:
        if 3<=len(band)<=50 and len(band[0][1])>2:
            yield band


def segmented_evidence(page,band):
    """Recover raw evidence only. A component-free recovery or distribution is ambiguous."""
    from bisect import bisect_right
    t,cuts=band[0]
    b=band[-1][0]
    box=(cuts[0],t,cuts[-1],b)
    if not (page.bbox[0]<=box[0]<box[2]<=page.bbox[2] and page.bbox[1]<=t<b<=page.bbox[3]):
        return
    words=page.filter(lambda v:v.get("top",0)>t+.2).crop(box).extract_words(x_tolerance=1.3,y_tolerance=2)
    head=[w for w in words if w["top"]<band[1][0]]
    body=[w for w in words if w["top"]>=band[1][0]]
    text=" ".join(clean(w["text"]) for w in head)
    def x(w):
        return (w["x0"]+w["x1"])/2
    def cells(line,edges):
        parts=[[] for _ in range(len(edges)+1)]
        for w in sorted(line,key=x):
            parts[bisect_right(edges,x(w))].append(clean(w["text"]))
        return [" ".join(p) for p in parts]
    if (len(cuts)>=6 and re.search(r"products?\b",text,re.I) and
            re.search("yield",text,re.I) and re.search("recovery",text,re.I)):
        if any(len(e)!=len(cuts) or max(abs(a-b) for a,b in zip(cuts,e))>2 for _,e in band):
            return
        rows=[cells(head,cuts[1:-1])]
        for (start,_),(end,_) in zip(band[1:],band[2:]):
            block=[w for w in body if start<w["top"]<end]
            # Keep the group label only where printed, never propagate it as a decision.
            lines=[]
            for w in sorted(block,key=lambda w:w["top"]):
                if not lines or w["top"]-lines[-1][0]["top"]>3:
                    lines.append([])
                lines[-1].append(w)
            for line in lines:
                row=cells(line,cuts[1:-1])
                if not row[1] or sum(bool(value) for value in row[2:])<3:
                    return
                rows.append(row)
        reason="回收率未唯一指明对应的组分，保留原表，不能按邻近品位列推定"
    elif re.search(r"distribution\s+proportion",text,re.I) and re.search("component",text,re.I):
        lines=[]
        for w in sorted(body,key=lambda w:w["top"]):
            if not lines or w["top"]-lines[-1][0]["top"]>4:
                lines.append([])
            lines[-1].append(w)
        if len(lines)<2:
            return
        ordered=[sorted(line,key=x) for line in lines]
        n=sum(clean(w["text"]).lower() in {"ore","tailings","concentrate","feed"} for w in head)
        if n<4 or n%2 or any(len(line)<=n for line in ordered):
            return
        centers=[median(map(x,col)) for col in zip(*(r[-n:] for r in ordered))]
        gap=min(b-a for a,b in zip(centers,centers[1:]))
        if gap<12:
            return
        boundaries=[centers[0]-gap/2]+[(a+b)/2 for a,b in zip(centers,centers[1:])]
        first=[w for w in head if re.search("component",w["text"],re.I)]
        lower=[w for w in head if w["top"]>first[0]["top"]+2]
        titles=cells(first+lower,boundaries)
        if titles[1:1+n//2]!=titles[1+n//2:] or not all(titles):
            return
        rows=[titles]
        for line in ordered:
            if any(abs(x(w)-a)>gap*.25 or not re.fullmatch(r"\d+(?:\.\d+)?",clean(w["text"]))
                   for w,a in zip(line[-n:],centers)):
                return
            if any(x(w)>=boundaries[0] for w in line[:-n]):
                return
            rows.append(["".join(clean(w["text"]) for w in line[:-n])]+[clean(w["text"]) for w in line[-n:]])
        top=[w for w in head if w not in first+lower]
        split=(centers[n//2-1]+centers[n//2])/2
        a,d=cells(top,[split])
        rows.insert(0,["",a]+[""]*(n//2-1)+[d]+[""]*(n//2-1))
        reason="分布比例不自动视为回收率，需核对原文定义与独立产率"
    else:
        return
    if len(rows)>=3:
        return dict(bbox=list(box),method="segmented_evidence",rows=rows,evidence_only=reason)


def tables(page):
    result=[]
    for table in page.find_tables():
        rows=table.extract()
        if len(rows)>=2 and len(rows[0])>=2 and sum(bool(clean(c)) for r in rows for c in r)>=3:
            edges = [col.bbox[0] for col in table.columns]+[table.bbox[2]]
            result.append(dict(bbox=list(table.bbox),method="grid",rows=rows,spans=_spans(table),
                               column_edges=edges))
    lines=page.extract_text_lines(x_tolerance=1.5, return_chars=False)
    from .observations import observed_tables
    for item in observed_tables(page,lines):
        if not any(_overlap(item["bbox"],x["bbox"]) for x in result):
            result.append(item)
    for band in segmented_rules(page.edges):
        item=segmented_evidence(page,band)
        if item and not any(_overlap(item["bbox"],x["bbox"]) for x in result):
            result.append(item)
    for item in _borderless(page):
        if not any(_overlap(item["bbox"],x["bbox"]) for x in result):
            result.append(item)
    for box in _bands(page):
        if any(_overlap(box,item["bbox"]) for item in result):
            continue
        from .ruled import ruled_products
        grouped=ruled_products(page,box)
        if grouped:
            result.append(grouped)
            continue
        rows=_aligned(page,box)
        if rows:
            from .stacked import stacked_products
            from .column_products import column_table
            from .stage_groups import stage_table
            stacks = (stacked_products(page, box, rows) or column_table(page,box,rows)
                      or stage_table(page,box,rows))
            result.append(stacks or dict(bbox=list(box),method="alignment",rows=rows))
    for item in _open_grid(page,lines):
        if not any(_overlap(item["bbox"],x["bbox"]) for x in result):
            result.append(item)
    for item in result:
        _label(item,lines)
        if not item.get("printed_table") and item.get("method") in ("ruled_groups","alignment","column_products"):
            _column_caption(page,item)
    return sorted(result,key=lambda t:(t["bbox"][1],t["bbox"][0]))


def _spans(table):
    """Find demonstrably merged cells, never infer a merge from missing content."""
    rows = table.rows
    tops = [r.bbox[1] for r in rows]
    result = []
    for i,r in enumerate(rows):
        for j,cell in enumerate(r.cells):
            if cell is None:
                continue
            for k in range(i+1,len(rows)):
                if tops[k]>=cell[3]-.1 or rows[k].cells[j] is not None:
                    break
                result.append(dict(row=k+1,column=j+1,from_row=i+1))
    return result


def _open_grid(page, lines):
    """Only accept explicitly captioned, aligned, single-tier borderless products."""
    from .passages import caption_label
    from .extraction import analyze, heading
    words = None
    for i,line in enumerate(lines[:-3]):
        label=caption_label(line["text"])
        if not label or label[0]!="table" or re.match(r"续表",line["text"]):
            continue
        first=lines[i+1]
        if first['top']-line['bottom']>55:
            continue
        if words is None:
            words=page.extract_words(x_tolerance=1.5,y_tolerance=3)
        head=sorted([w for w in words if first['top']-2<=w['top']<=first['bottom']-1],key=lambda w:w['x0'])
        groups=[]
        for w in head:
            if not groups or w["x0"]-groups[-1][-1]["x1"]>12:
                groups.append([])
            groups[-1].append(w)
        names=[" ".join(w["text"] for w in g) for g in groups]
        if not 3<=len(names)<=24 or not heading(names):
            continue
        cuts=[(l[-1]["x1"]+r[0]["x0"])/2 for l,r in zip(groups,groups[1:])]
        from bisect import bisect_right
        rows=[names]
        prev=first
        for l in lines[i+2:i+122]:
            if l['top']-prev['bottom']>32 or caption_label(l["text"]):
                break
            cells=[[] for _ in names]
            for w in sorted((v for v in words if l['top']-2<=v['top']<=l['bottom']-1),key=lambda v:v["x0"]):
                cells[bisect_right(cuts,(w["x0"]+w["x1"])/2)].append(w["text"])
            row=[" ".join(cell) or None for cell in cells]
            if sum(bool(re.fullmatch(r"\d+(?:\.\d+)?%?",s or "")) for s in row)<2:
                break
            rows.append(row)
            prev=l
        if len(rows)>=3 and analyze(rows)["headers"]:
            region=lines[i+1:i+1+len(rows)]
            yield dict(rows=rows,method="caption_alignment",
                       bbox=[min(l["x0"] for l in region),first["top"],max(l["x1"] for l in region),prev["bottom"]])


def _label(t,lines):
    from .passages import caption_label
    left,top,right,_=t["bbox"]
    nearby=[l for l in lines if 0<=top-l["bottom"]<=55 and l["x0"]<right and l["x1"]>left]
    for l in reversed(nearby[-2:]):
        match=caption_label(l["text"])
        if match and match[0]=="table":
            t.update(printed_table=match[1],caption=clean(l['text']),
                     caption_bbox=[l[k] for k in ("x0","top","x1","bottom")])
            return
        if match or re.search(r"[\d.]+\s+[\d.]+",l["text"]):
            break


def _column_caption(page, item):
    """Keep a two-column page from hiding or donating a neighbouring table number."""
    from .passages import caption_label
    left, top, right, _ = item["bbox"]
    if top - page.bbox[1] < 4:
        return
    near = page.crop((left, max(page.bbox[1],top-42), right, min(top+3,page.bbox[3])))
    lines = near.extract_text_lines(x_tolerance=1.4, return_chars=False)
    for line in reversed(lines[-3:]):
        text = clean(line["text"])
        tag = caption_label(text)
        if tag and tag[0]=="table":
            item.update(printed_table=tag[1], caption=text,
                        caption_bbox=[line[k] for k in ("x0","top","x1","bottom")])
            return
        if tag or re.search(r"[0-9.]+\s+[0-9.]+",text):
            return
