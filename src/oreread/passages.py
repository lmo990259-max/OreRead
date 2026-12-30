"""Line-local bilingual evidence. Never join separated samples by proximity alone."""
import re
from .extraction import clean

CAPTION = re.compile(r"^\s*(?P<kind>图|表|续表|Fig(?:ure)?\.?|Tab(?:le)?\.?)\s*"
                     r"(?P<num>S?\d+(?:[-.]\d+)*[a-z]?)(?![\w.]\d)(?P<tail>.*)$",re.I)
ID = (r"\s*(?:编号|ID\b|no\.)?\s*[:#-]?\s*"
      r"([A-Z]\d*(?:[-_][a-zA-Z0-9]+)?|[A-Za-z]{1,8}[-_]?\d+(?:[-_][a-zA-Z0-9]+)?|\d+)(?![A-Za-z0-9_-])")
SAMPLE = re.compile(r"(?:样品|试样|矿样|(?<!\w)(?:[Ss]ample|[Ss]pecimen)\b)"+ID)
TEST = re.compile(r"(?:试验组|实验组|\b[Tt]est\b)"+ID)
SOLUTE = r"(NaCl|NaOH|KCl|HCl|H2SO4|HNO3|CuSO4|Na2SO4|ZnSO4|FeCl3|FeSO4|H2O2|硫酸|氯化钠|氯化钾|盐酸|硫酸钠|硫酸铜|氢氧化钠)"
NUM = r"[+\-−]?(?:\d+(?:\.\d+)?|\.\d+)"
VALUE = (r"(?P<qual>约|≈|[<>≤≥]=?|~|不低于|不超过)?\s*(?P<value>"+NUM+r")"
         r"(?:\s*(?P<join>[~–—\-]|至|到|\bto\b|±)\s*(?P<upper>"+NUM+r"))?")
SEP = r"\s*(?:(?:为|是|达|等于|控制在|保持在|was|of|is|at|=|:)\s*){0,2}"
ELEMENT = r"(?:Au|Ag|Cu|Pb|Zn|Fe|As|Ni|Co|Sn|Sb|Li|Mn|Sc|Nd|Al|锂|锰|钪|钕|铝|gold|silver|copper|iron|金|银|铜|铅|锌|铁|砷|镍|钴|锡|锑)"
REF = r"Ag\s*/\s*AgCl|SCE|NHE|RHE|SHE|饱和甘汞电极|标准氢电极"
AQUEOUS_RATES = {
    "stage_leaching_pct": r"作业浸出率|stage\s+leaching\s+(?:efficiency|rate)",
    "overall_recovery_pct": r"对原矿回收率|全流程回收率|总回收率|overall\s+recovery",
    "electroleach_pct": r"电化学浸出率|electrochemical\s+leaching\s+(?:efficiency|rate)",
    "leach_recovery_pct": r"浸出回收率|leach(?:ing)?\s+recovery",
    "stripping_pct": r"反萃(?:取)?(?:回收)?率|stripping\s+(?:efficiency|recovery)",
    "removal_pct": r"(?:累计)?去除率|(?:cumulative\s+)?removal(?:\s+efficiency)?",
    "deposit_grade_pct": r"沉积层含量|沉积物品位|deposit\s+(?:grade|purity)",
}
ANALYTE_FIELDS = set(AQUEOUS_RATES) | {"leaching_pct", "recovery_pct", "grade"}
RULES = [
    *((k, r"(?:"+pattern+r")"+SEP+VALUE+r"\s*%", "%") for k,pattern in AQUEOUS_RATES.items()),
    ("current_efficiency",r"(?:电流效率|current\s+efficiency)"+SEP+VALUE+r"\s*%","%"),
    ("ph",r"(?<![A-Za-z])pH"+SEP+VALUE+r"(?![\d.]\d)","1"),
    ("temperature",VALUE+r"\s*(?P<unit>°\s*C|K)(?![a-z])",None),
    ("density",VALUE+r"\s*(?P<unit>(?:m|μ|µ)?A\s*(?:/\s*c?m\^?2|[· ]\s*c?m[−-]2))",None),
    ("cell_voltage",r"(?:槽电压|槽压|cell\s+voltage)"+SEP+VALUE+r"\s*(?P<unit>mV|V)(?![A-Za-z]|\s*/|\s*[·⋅]?\s*s\^?[−-]1)",None),
    ("potential",VALUE+r"\s*(?P<unit>mV|V)(?![A-Za-z]|\s*/|\s*[·⋅]?\s*s\^?[−-]1)(?:\s*[\[(]?\s*(?:vs\.?|相对|相对于)?\s*"
                  r"(?P<ref>"+REF+r")\s*[\])]?)?",None),
    ("time",VALUE+r"\s*(?P<unit>min(?:ute)?s?|h(?:ou)?rs?|hours?|h|s(?:ec(?:ond)?s?)?|小时|分钟|秒)(?![a-z])",None),
    ("concentration",VALUE+r"\s*(?P<unit>(?:m|μ)?mol/L|(?:m|μ)?g/L|mM|M)(?![a-z])",None),
    ("leaching_pct",r"(?:浸出率|leach(?:ing)?\s+(?:rate|extraction|efficiency))"+SEP+VALUE+r"\s*%","%"),
    ("recovery_pct",r"(?:回收率|recovery(?:\s+rate)?)"+SEP+VALUE+r"\s*%","%"),
    ("yield_pct",r"(?:产率|yield)"+SEP+VALUE+r"\s*%","%"),
    ("grade",r"(?:品位|grade|assay)"+SEP+VALUE+r"\s*(?P<unit>g/t|g·t[−-]1|%)",None),
]
RULES=[(key,re.compile(r"(?<![\d.])"+pattern,re.I),unit) for key,pattern,unit in RULES]
ANALYTE = re.compile(r"(?<![a-zA-Z])("+ELEMENT+r")\s*$",re.I)
MATERIAL = re.compile(r"黄铁矿|毒砂|黄铜矿|方铅矿|闪锌矿|赤铁矿|磁铁矿|石英|金精矿|金矿|"
                      r"\b(?:pyrite|arsenopyrite|chalcopyrite|galena|sphalerite|hematite|magnetite|quartz)\b",re.I)


def caption_label(s):
    m=CAPTION.match(clean(s))
    if not m or re.match(r"\s*(?:所示|显示|说明|中|可知|表明|给出|shows?\b|illustrates?\b|presents?\b)",m["tail"],re.I):
        return None
    return ("figure" if m["kind"].lower().startswith(("图","fig")) else "table", m["num"])


def measurements(quote):
    found=[]
    for field,regex,default in RULES:
        for m in regex.finditer(quote):
            d=m.groupdict()
            val=m["value"].replace("−","-")
            unit=default or d["unit"].replace(" ","")
            if field=="concentration" and unit.lower()=="m" and unit!="M":
                continue  # a length in metres
            if m["upper"]:
                val+=("±" if m["join"]=="±" else "~")+m["upper"].replace("−","-")
            raw=m[0].strip()
            a=m.start()+len(m[0])-len(m[0].lstrip())
            if any(a<z["span"][1] and a+len(raw)>z["span"][0] for z in found):
                continue
            item=dict(field=field,value=val,unit=unit,span=[a,a+len(raw)],raw=raw,
                      qualifier=d.get("qual") or "")
            if field=="concentration":
                left=re.search(SOLUTE+r"\s*(?:(?:浓度|concentration)\s*)?(?:为|=|:|of)?\s*$",quote[:a])
                right=re.match(r"\s*"+SOLUTE+r"(?![A-Za-z0-9])",quote[m.end():])
                item["solute"]=(left or right)[1] if bool(left)!=bool(right) else None
            if field=="potential":
                item["reference"]=d.get("ref")
            if field in ANALYTE_FIELDS:
                label=ANALYTE.search(quote[:a])
                item["element"]=label[1] if label else None
            found.append(item)
    return sorted(found,key=lambda m:m["span"][0])


def passages(text):
    result=[]
    for line,source in enumerate(text.splitlines(),1):
        s=clean(source)
        if not s or len(s)>2000:
            continue
        caption=caption_label(s)
        snippets=[s] if caption else re.split(r"[。；;!?！？]|(?<!vs\.)(?<!No\.)(?<!ig\.)(?<=\.)\s+(?=[A-Z])",s)
        for snippet in snippets:
            quote=snippet.strip()
            if not quote:
                continue
            fields=measurements(quote)
            if not caption and not fields:
                continue
            samples=list(dict.fromkeys(SAMPLE.findall(quote)))
            tests=list(dict.fromkeys(TEST.findall(quote)))
            flags=[]
            if len(tests)>1:
                flags.append("ambiguous_test")
            if any(f["field"]=="concentration" and not f.get("solute") for f in fields):
                flags.append("missing_solute")
            if len(samples)>1 or re.search(r"(?:samples\b|样品)\s*[A-Z]\d*\s*(?:and|、|与|和|,)\s*[A-Z]\d*\b",quote):
                flags.append("ambiguous_sample")
            if any(f["field"]=="potential" and not f.get("reference") for f in fields):
                flags.append("missing_reference")
            if any(f["field"] in ANALYTE_FIELDS and not f.get("element") for f in fields):
                flags.append("missing_analyte")
            if any("~" in f["value"] or "±" in f["value"] or f["qualifier"] for f in fields):
                flags.append("qualified_value")
            if any((f["field"].endswith("_pct") or f["field"]=="current_efficiency") and re.fullmatch(NUM,f["value"]) and
                   not 0<=float(f["value"])<=100 for f in fields):
                flags.append("outside_percent_range")
            result.append(dict(kind=caption[0] if caption else "text",number=caption[1] if caption else None,
                               line=line,quote=quote,measurements=fields,flags=flags,test=tests[0] if len(tests)==1 else None,
                               sample=samples[0] if samples and "ambiguous_sample" not in flags else None,
                               minerals=list(dict.fromkeys(MATERIAL.findall(quote)))))
    return result
