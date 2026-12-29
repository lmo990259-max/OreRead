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

def tables(page):
    result=[]
    for table in page.find_tables():
        rows=table.extract()
        if len(rows)>=2 and len(rows[0])>=2 and sum(bool(clean(c)) for r in rows for c in r)>=3:
            result.append(dict(bbox=list(table.bbox),method="grid",rows=rows))
    for item in _borderless(page):
        if not any(_overlap(item["bbox"],x["bbox"]) for x in result):
            result.append(item)
    for box in _bands(page):
        if any(_overlap(box,item["bbox"]) for item in result):
            continue
        rows=_aligned(page,box)
        if rows:
            result.append(dict(bbox=list(box),method="alignment",rows=rows))
    return sorted(result,key=lambda t:(t["bbox"][1],t["bbox"][0]))
