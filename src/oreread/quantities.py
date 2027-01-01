"""Conservative unit disambiguation. Offsets always refer to the current block."""
import re

NUMBER = r"(?:\d{1,3}(?: \d{3})+|\d+)(?:\.\d+)?"
MEASURE = re.compile(rf"(?<![\d.+-])(?P<values>{NUMBER}(?:\s*[+]\s*{NUMBER})*)\s*"
                     r"(?P<unit>kg/t|g/t|mg/L|g·t−1)(?![a-zA-Z])",re.I)
CHEM = r"(?:sodium (?:silicate|humate|sulfi(?:te|de)|sulph(?:ite|ide)|carbonate|hydroxide|oleate|cyanide|metabisulfite)|(?:sodium |potassium )?(?:isobutyl |amyl |butyl |ethyl |isopropyl )?xanthate|(?:copper|zinc) sul(?:f|ph)ate|activated carbon|pine oil|water glass|lime|quebracho|PAX|SIBX|SIPX|SBX|SEX|MIBC|ADD|Z-200|NaOl|NaOH|Na2CO3|Na2S2O5|Na2SiO3|Na2S|CaO|CuSO4|ZnSO4|CYS|CYC|CY-M-4|BK|frother|collector|depressant)|六偏磷酸钠|硫酸铜|乙基黄药|丁基黄药|丁铵黑药|2#油|水玻璃|碳酸钠|硫酸锌|氢氧化钠|硫酸铵|淀粉|羧甲基纤维素钠|松醇油|松油醇|油酸钠|油酸|柴油|煤油|十二胺|硫化钠|硅酸钠|丁黄药|黄药|捕收剂|起泡剂|活化剂|抑制剂|DDA|SHMP|MIBC|乳液"
METALS = r"金|银|铜|铅|锌|锡|铁|钼|镍|钴|钨|锑|Au|Ag|Cu|Pb|Zn|Sn|Fe|Mo|Ni|Co|W|Sb"
STAGE = r"粗选|扫选|精选"
STEPS = re.compile(rf"(?:{STAGE})(?:\s*(?:[+、和与]|及)\s*(?:{STAGE}))*")


# Use an English code only under an explicit dosage label, never as a free-standing ID.
AGENT_CODE = r"(?:[A-Z]{1,6}-?\d{1,4}|[A-Z]{2,6})"
DOSE_PREFIX = re.compile(rf"(?<![\w-])({AGENT_CODE})\s+(?i:dose|dosage)\s*(?i:at|of|was|is|=)?$")
DOSE_OF = re.compile(rf"(?i:\b(?:dose|dosage)\s+of)\s+({AGENT_CODE})\s*(?i:at|of|was|is|=)?$")
TABLE_DOSE = re.compile(rf"(?P<name>{AGENT_CODE}|(?i:{CHEM}))\s+(?P<amount>\d+(?:\.\d+)?)\s*(?P<unit>(?i:g/t|kg/t|mg/l|g·t−1))")
DOSE_TITLE = re.compile(r"\b(?:collector|reagent|depressant|inhibitor|frother)\s+dosages?\b"
                        r"|\bdosages?\s+of\s+(?:the\s+)?(?:collector|reagent|depressant|inhibitor|frother)\b"
                        r"|(?:捕收剂|抑制剂|药剂|起泡剂|活化剂)用量", re.I)


def explicit_code(head, tail):
    match = DOSE_PREFIX.search(head) or DOSE_OF.search(head)
    if not match or re.fullmatch(METALS, match[1], re.I):
        return None
    if re.search(r"\b(?:sample|specimen|ore|grade|assay|feed|ID)\s+(?:no\.?\s+)?"+re.escape(match[1])+r"\b", head, re.I):
        return None
    if re.match(r"^(?:[-~—–±+]|to\b|through\b)", tail, re.I):
        return None
    return match


def table_doses(tables):
    """One occurrence per condition band, independent of product and element count."""
    for table_no, t in enumerate(tables[:8], 1):
        caption = t.get("caption") or ""
        if t.get("method") != "ruled_groups" or not DOSE_TITLE.search(caption):
            continue
        for label, source in t["condition_sources"].items():
            m = TABLE_DOSE.fullmatch(label)
            if not m or re.fullmatch(METALS, m["name"], re.I):
                continue
            row = next((i for i, r in enumerate(t["rows"], 1) if r and r[0] == label), None)
            if not row:
                continue
            yield dict(reagent=m["name"], value=m["amount"], unit=m["unit"],
                       line=None, stage=None, part=None, qualifier="", expression=None,
                       evidence=label, span=[m.start("amount"),m.end("unit")],
                       table=table_no, row=row, column=1, bbox=source["bbox"],
                       printed_table=t.get("printed_table"), caption=caption,
                       method="ruled_groups")


def quantities(text, previous=""):
    for m in MEASURE.finditer(text):
        head = re.split(r"[。;,:、]",previous+text[:m.start()])[-1][-50:].strip()
        # A preceding range endpoint cannot be discarded as punctuation.
        start=m.start()
        interval=re.search(rf"(?<![.\d])({NUMBER})\s*(?:~|至|到|—|–|-)\s*$",text[:start])
        if interval:
            start=interval.start()
            head=re.split(r"[。;,:、]",previous+text[:start])[-1][-50:].strip()
        tail = text[m.end():].lstrip()
        unit = m['unit']
        pieces = list(re.finditer(NUMBER,m['values']))
        head=re.sub(r"(?<=[一-鿿])\s+(?=[一-鿿])","",head)
        metal = re.search(rf"({METALS})\s*(?:的)?\s*(品位|含量)?\s*(?:为|达|约)?$",head)
        name = re.search(rf"({CHEM})\s*的?\s*(?:用量|药量|投加量|加药量)?\s*(?:为|达|约|=)?$",head,re.I)
        # A coded reagent needs a local quantity label. The code alone may be a sample ID.
        specified = re.search(rf"({CHEM}|[A-Za-z]{{1,5}}-?\d{{1,4}})\s*的?\s*(?:适宜|最佳)?(?:用量|药量|投加量|加药量|浓度)\s*(?:高于|低于|不低于|大于|小于|≤|≥|<|>|选择为|提升至|增至|升至|达到|为|在|达|约|=)?$",head,re.I)
        if specified and re.fullmatch(r'[A-Za-z]+-?\d+',specified[1]) and ('浓度' in specified[0] or re.search(r'样品|试样|矿样|编号',head)):
            specified=None
        if specified and ('浓度' not in specified[0] or unit.lower()=='mg/l'):
            name=specified
        coded = explicit_code(head, tail)
        if coded and not interval and len(pieces) == 1:
            name = specified = coded
        after = re.match(rf"({CHEM})",tail,re.I)
        field = "unresolved_quantity"
        reagent = ""
        if re.search(r"(?:品位(?:含(?:金|银|铜|铅|锌|铁|锡))?|(?:原矿|精矿|中矿|尾矿|给矿)(?:含[金银铜铅锌铁锡]|[金银铜铅锌铁锡]含量))\s*(?:为|达|约)?$",head) and unit in ("g/t","g·t−1","kg/t"):
            field = "grade"
        elif name and specified:
            field,reagent="dosage",name[1]
        elif metal or re.search(r"含量(?:为)?$|含[金银铅锌铜锡铁]$",head):
            field = "trace_content"
        elif name or after or re.search(r"(?:药剂用量|加药量|药量|投加量)(?:为)?$",head):
            field = "dosage"
            reagent = (name or after)[1] if name or after else ""
        if interval and len(pieces)!=1:
            field,reagent="unresolved_quantity",""
        steps = STEPS.findall(head.replace("粗扫选","粗选+扫选"))
        stages = re.findall(STAGE,steps[0]) if len(steps)==1 and field=="dosage" else []
        for i,part in enumerate(pieces):
            a,b = (m.start()+part.start(),m.start()+part.end()) if len(pieces)>1 else m.span()
            r = dict(field=field,span=[a,b],matched=text[a:b],value=part[0].replace(" ",""),
                     unit=unit,reagent=reagent,qualifier="")
            if interval and len(pieces)==1:
                r.update(value=interval[1].replace(" ","")+"~"+r["value"],span=[start,b],matched=text[start:b])
            if field=='dosage':
                limit=re.search(r'(不低于|高于|低于|大于|小于|≤|≥|<|>|约)$',head)
                if limit:r['qualifier']=limit[1]
            if metal and field!="dosage":
                r['element']=metal[1]
            if len(pieces)>1:
                r.update(expression=m[0],expression_start=m.start(),part=i+1,part_count=len(pieces))
            if len(stages)==len(pieces):
                r['stage']=stages[i]
            yield r
