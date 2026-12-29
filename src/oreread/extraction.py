"""Pair only explicit grade and recovery columns within one physical row."""
import re
import unicodedata

from .quantities import quantities

STAGE = re.compile(r"粗选|精选|扫选|\b(?:rougher|roughing|cleaner|cleaning|scavenger|scavenging)\b", re.I)
SKIP = re.compile(r"^(?:原矿|给矿|合计|小计|总计|入选原矿|feed|totals?|subtotal|head|raw\s*ore|run.of.mine)$", re.I)


def clean(s):
    return " ".join(unicodedata.normalize("NFKC", s or "").split())


def doses(text):
    """Line-local mentions. Never infer a stage across sentence boundaries."""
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
                if re.search(r"品位|含量|grade|assay", clause[:start][-15:], re.I):
                    continue
                steps = STAGE.findall(clause[:end])
                stage = match.get("stage")
                if not match.get("expression") and steps:
                    stage = steps[-1] if len(steps) == 1 else None
                result.append(dict(line=number, evidence=clause, stage=stage,
                                   reagent=match["reagent"], value=match["value"],
                                   qualifier=match["qualifier"], unit=match["unit"]))
    return result


PRODUCT = re.compile(r"产品(?:名称|名)?|products?(?:name)?|sample", re.I)
YIELD = re.compile(r"(?:产率|质量产率|yields?|mass|weight)(?:[/,(]?%\)?)", re.I)
CONDITION = re.compile(r"试验条件|条件|试验|工艺|方案|试验方案|处理方式|药剂制度|test|treatment|condition|scheme|method|stage", re.I)
METRIC = re.compile(r"(品位|回收率|grade|assay|recovery(?:rate)?)", re.I)
NAMES = {"铜":"Cu", "锌":"Zn", "铅":"Pb", "铁":"Fe", "金":"Au", "银":"Ag", "硫":"S",
         "copper":"Cu", "gold":"Au", "silver":"Ag", "lead":"Pb", "zinc":"Zn", "iron":"Fe",
         "sulfur":"S", "sulphur":"S", "fixedc":"Fixed C"}


def axis(header):
    matches = METRIC.findall(header)
    if len(matches) != 1:
        return None
    role = "grade" if matches[0].lower() in ("品位", "grade", "assay") else "recovery"
    units = re.findall(r"%|g/t", header, re.I)
    if len(units) != 1 or (role == "recovery" and units[0] != "%"):
        return None
    token = re.sub(r"[/,()·:]", "", re.sub(r"%|g/t", "", METRIC.sub("", header), flags=re.I))
    element = NAMES.get(token.lower(), token)
    if element != "Fixed C" and not re.fullmatch(r"(?:[A-Z][a-z]?\d*){1,4}", element):
        return None
    return element, role, units[0].lower()


def schema(headers):
    prod, mass, conditions, axes = [], [], [], {}
    for i, label in enumerate(headers):
        if PRODUCT.fullmatch(label):
            prod.append(i)
        elif YIELD.fullmatch(label):
            mass.append(i)
        elif CONDITION.fullmatch(label):
            conditions.append(i)
        elif (key := axis(label)):
            element, role, unit = key
            pair = axes.setdefault(element, {})
            if role in pair:
                return None
            pair[role] = (i, unit)
        else:
            return None  # unknown grouping, do not associate rows
    if len(prod) != 1 or len(mass) != 1 or len(conditions) > 1:
        return None
    pairs = {e: v for e, v in axes.items() if len(v) == 2}
    if pairs:
        return prod[0], mass[0], conditions, pairs


def value(s, unit="%"):
    s = clean(s).removesuffix("%") if unit == "%" else clean(s)
    if re.fullmatch(r"\d{1,7}(?:\.\d+)?", s) and float(s) <= (100 if unit == "%" else 1e6):
        return s



def grouped(headers):
    """Propagate two explicit % superheaders only over identical component sets."""
    n = (len(headers)-2)//2
    if n < 2 or len(headers) != 2*n+2 or not PRODUCT.fullmatch(headers[0]):
        return None
    keys = []
    for part, marker in [(headers[2:2+n], r"品位|grade"), (headers[2+n:], r"回收率|recovery")]:
        if sum(len(re.findall(marker, s, re.I)) for s in part) != 1:
            return None
        if sum(s.count("%") for s in part) != 1:
            return None
        elems = [re.sub(r"[/,%()]","",re.sub(marker,"",s,flags=re.I)) for s in part]
        if len(set(elems))!=n or not all(re.fullmatch(r"(?:[A-Z][a-z]?\d*){1,4}",s) for s in elems):
            return None
        keys.append(elems)
    if sorted(keys[0])!=sorted(keys[1]):
        return None
    return schema(headers[:2]+[e+"grade%" for e in keys[0]]+[e+"recovery%" for e in keys[1]])

def experiments(rows):
    """Handle one header or a metric group over a component subheader."""
    for start in range(min(3, len(rows))):
        headers = [clean(s).replace(" ", "") for s in rows[start]]
        layout, first = schema(headers) or grouped(headers), start + 1
        if not layout and first < len(rows) and len(headers) == len(rows[first]):
            group = ""
            merged = []
            for top, lower in zip(headers, rows[first]):
                if top:
                    group = top if METRIC.search(top) else ""
                merged.append((top or group) + clean(lower).replace(" ", ""))
            layout = schema(merged)
            first += 1
        if layout:
            break
    else:
        return []
    pi, yi, ci, axes = layout
    records = []
    for index, row in enumerate(rows[first:], first + 1):
        if len(row) != len(headers):
            continue
        product, y = clean(row[pi]), value(row[yi])
        condition = clean(row[ci[0]]) if ci else None
        if not product or SKIP.fullmatch(product) or y is None or (ci and not condition):
            continue
        for e, cols in axes.items():
            gi, unit = cols["grade"]
            ri, _ = cols["recovery"]
            g, r = value(row[gi], unit), value(row[ri])
            if g is None or r is None:
                continue
            records.append(dict(row=index, product=product, condition=condition,
                                element=e, grade=g, unit=unit, recovery_pct=r, yield_pct=y,
                                grade_column=gi+1, recovery_column=ri+1))
    return records
