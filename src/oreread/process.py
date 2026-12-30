"""Conservative single-tier process tables, independent of flotation product accounting."""
from collections import Counter
import re

from .extraction import NAMES, SKIP, MISSING, SAMPLE, YIELD, axis, clean, compact
from .passages import AQUEOUS_RATES, REF, ELEMENT, NUM

IDENTIFIERS={
    "sample":r"编号|样品号|矿样号|samplecode|试样号",
    "test":r"试验组|试验编号|组别|条件|试验|方案|test(?:id|no\.?)?|run(?:id|no\.?)?|condition",
    "minerals":r"矿物|矿物名称|mineral(?:s)?",
    "medium":r"溶液|电解液|介质|体系|solution|medium|electrolyte",
    "reference":r"参比电极|reference(?:electrode)?|ref\.?",
}
AQUEOUS_NAMES = set(AQUEOUS_RATES) | {"extraction_pct", "leaching_pct", "recovery_pct"}
ELECTRIC = {"potential", "current", "density", "charge", "cell_voltage", "electrode_area"}
CONDITIONS = ELECTRIC | {"temperature", "time", "ph", "concentration"}
ENDPOINTS = AQUEOUS_NAMES | {"current_efficiency", "deposit_mass", "specific_energy"}
ELEMENT_NAMES = {"锂":"Li","锰":"Mn","钪":"Sc","钕":"Nd","铝":"Al", **NAMES}
METRICS=[
    *((k,pattern.replace(r"\s+", ""),"%") for k,pattern in AQUEOUS_RATES.items()),
    ("extraction_pct", r"提取率|萃取率|extraction(?:efficiency)?", "%"),
    ("charge", r"电量|通过电量|charge|totalcharge|Q", r"C|mC"),
    ("electrode_area", r"ECSA|电化学活性面积|electrochemicallyactivesurfacearea", r"cm\^?2|m\^?2"),
    ("deposit_mass", r"沉积质量|沉积物质量|depositmass|massofdeposit", r"g|mg"),
    ("temperature",r"温度|浸出温度|temperature|T",r"°C|K"),
    ("time",r"时间|浸出时间|电解时间|反应时间|time|t|duration|leachingtime",r"min|h|s|小时|分钟|秒"),
    ("potential",r"电位|电极电位|阴极电位|potential|electrodepotential|E",r"mV|V"),
    ("cell_voltage",r"槽压|槽电压|cellvoltage|Ucell",r"mV|V"),
    ("density",r"电流密度|阴极电流密度|currentdensity|j",r"(?:m|μ)?A/c?m\^?2"),
    ("current",r"电流|current|I",r"mA|A"),
    ("concentration",r"浓度|concentration",r"mol/L|mmol/L|mg/L|g/L"),
    ("leaching_pct",r"浸出率|leaching(?:efficiency|rate|extraction)?",r"%"),
    ("recovery_pct",r"回收率|电积回收率|recovery(?:rate)?",r"%"),
    ("current_efficiency",r"电流效率|currentefficiency|CE",r"%"),
    ("specific_energy",r"单位电耗|比能耗|specificenergy(?:consumption)?",r"kWh/kg|kWh/t"),
    ("resistance",r"Rct|电荷转移电阻|chargetransferresistance",r"Ω(?:·?cm2)?|ohm"),
]
LABELS=[(k,re.compile(r"(?:"+v+r")",re.I)) for k,v in IDENTIFIERS.items()]
CYCLE = re.compile(r"cycles?(?:no\.?|id)?|循环(?:号|编号|次数)?",re.I)


def cycle_column(s):
    text = compact(s)
    if CYCLE.fullmatch(text):
        return dict(name="cycle")
    if YIELD.fullmatch(text):
        return dict(name="yield_pct", unit="%")
    if text in ("ER", "富集比", "Enrichmentratio"):
        return dict(name="er", unit="1")
    if (a := axis(text)):
        e, role, unit, _ = a
        return dict(name="grade" if role=="grade" else "recovery_pct", unit=unit, element=e)
    return column(s)


def column(s):
    text=compact(s)
    if SAMPLE.fullmatch(text):
        return dict(name="sample")
    for k,pattern in LABELS:
        if pattern.fullmatch(text):
            return dict(name=k)
    if text.lower()=="ph":
        return dict(name="ph",unit="1")
    # NFKC converts superscript minus and digits, but not the unit separator.
    text = re.sub(r"([mμ]?A)[·⋅]?(c?m)\^?[−-]2", r"\1/\g<2>2", text)
    text = re.sub(r"(m?g|m?mol)[·⋅]?L\^?[−-]1", r"\1/L", text)
    text = re.sub(r"kWh[·⋅]?(kg|t)\^?[−-]1", r"kWh/\1", text)
    initial = re.fullmatch(r"\[("+ELEMENT+r")\]att=0[(/,](mg/L|g/L)\)?",text,re.I)
    deposit = re.fullmatch(r"deposit("+ELEMENT+r")[(/,](?:wt\.?)?%\)?",text,re.I)
    if initial or deposit:
        e=(initial or deposit)[1]
        return dict(name="initial_concentration" if initial else "deposit_grade_pct",
                    unit=initial[2] if initial else "%",element=ELEMENT_NAMES.get(e.lower(),e.title()))
    for k,role,unit in METRICS:
        element=(r"(?P<element>"+ELEMENT+r")?") if k in AQUEOUS_NAMES or k=="concentration" else ""
        ref=r"(?:[)\]]?(?:vs\.?|相对于|相对)?(?P<ref>"+REF+r"))?" if k=="potential" else ""
        m=re.fullmatch(element+r"(?:"+role+r")[(/,，\[]*(?P<unit>"+unit+r")"+ref+r"[)\]]*",text,re.I)
        if m:
            meta=m.groupdict()
            item=dict(name=k,unit=meta["unit"].replace("^",""))
            if "element" in meta:
                e=meta["element"]
                if e or k!="concentration":
                    item["element"]=ELEMENT_NAMES.get(e.lower(),e.title()) if e else None
            if k=="current_efficiency" and text.upper().startswith("CE"):
                item["abbreviated"]=True
            if "ref" in meta:
                item["reference"]=meta["ref"]
            return item


def distinguish(cols):
    """Keep a repeated metric only when all its analyte labels are explicit and unique."""
    groups = {}
    for c in cols:
        if c and c["name"] in AQUEOUS_NAMES | {"concentration", "initial_concentration"}:
            groups.setdefault(c["name"], []).append(c)
    for group in groups.values():
        elements = {c.get("element") for c in group}
        if len(group)>1 and None not in elements and len(elements)==len(group):
            for c in group:
                c["name"] += "." + c["element"]


def process_table(rows,spans=()):
    if len(rows)<2:
        return
    for i,h in enumerate(rows[:3]):
        cycles = sum(bool(CYCLE.fullmatch(compact(s))) for s in h)
        if cycles > 1:
            return
        cols=[column(s) for s in h]
        names={c["name"] for c in cols if c}
        electric = bool(names & ELECTRIC)
        if cycles and electric and names & ENDPOINTS:
            # Electrochemical cycle count is not a locked flotation circuit.
            for j,s in enumerate(h):
                if CYCLE.fullmatch(compact(s)):
                    cols[j]=dict(name="pulse_cycles",unit="1")
            cycles=0
        detect = cycle_column if cycles else column
        if cycles:
            cols=[detect(s) for s in h]
            if not any(c and c["name"]=="grade" for c in cols):
                continue
        if not electric:
            cols=[None if c and c.get("abbreviated") else c for c in cols]
        names={c["name"] for c in cols if c}
        identified = bool(names & {"test","sample","minerals","medium","cycle"})
        # An anonymous conditions table needs a control and a measured endpoint.
        # Exclude product tables even if the grade or mass yield was not recognized.
        anonymous = (not cycles and names & CONDITIONS and names & ENDPOINTS and
                     not any(re.fullmatch(r"产品(?:名称)?|products?|streams?|产率.*|yield.*",compact(s),re.I)
                             for s in h))
        if (identified or anonymous) and sum(bool(c and "unit" in c) for c in cols)>=2:
            distinguish(cols)
            break
    else:
        return
    repeat=Counter(c["name"] for c in cols if c)
    issues=[]
    extra=[str(j+1) for j,c in enumerate(cols) if not c or repeat[c["name"]]>1]
    if extra:
        issues.append(dict(row=i+1,reason="以下列的指标、单位或唯一性待核，已保留分列　"+"、".join(extra)))
    inherited={(s["row"],s["column"]):s["from_row"] for s in spans}
    result=[]
    for index,row in enumerate(rows[i+1:],i+2):
        if len(row)!=len(h) or any(SKIP.fullmatch(clean(s)) for s in row[:1]):
            issues.append(dict(row=index,reason="列数不符或合计行，不作为条件记录"))
            continue
        if any((c := detect(s)) and "unit" in c for s in row):
            issues.append(dict(row=index,reason="疑似重复或切换表头，后续行待人工核对"))
            break
        v,u,fields,flags,weak={},{},{},[],[]
        if extra:
            flags.append("unknown_columns")
        for j,col in enumerate(cols):
            if not col or repeat[col["name"]]>1:
                continue
            name=col["name"]
            source=index
            if "unit" not in col and not clean(row[j]):
                source=inherited.get((index,j+1),index)
                if source!=index:
                    flags.append("merged")
            raw=rows[source-1][j]
            val=clean(raw)
            f=dict(row=source,column=j+1,header=clean(h[j]),raw=raw,derived=source!=index)
            if "unit" in col:
                u[name]=col["unit"]
                if col.get("abbreviated"):
                    weak.append(name)
                    flags.append("abbreviated_efficiency")
                val=val.replace("−","-")
                if col["unit"]=="%":
                    val=val.removesuffix("%").strip()
                if (not re.fullmatch(NUM,val) or (col["unit"]=="%" and not 0<=float(val)<=100)
                        or (name in ("grade","er") and not 0<=float(val)<=1e6)
                        or (name in ("electrode_area","deposit_mass","specific_energy","time")
                            and float(val)<0)
                        or (name.split(".")[0] in ("initial_concentration","concentration") and float(val)<0)
                        or (name=="pulse_cycles" and not re.fullmatch(r"[0-9]+",val))):
                    issues.append(dict(row=index,reason=f"第 {j+1} 列缺值、有限定符、超界或单位不明确"))
                    flags.append("invalid_cell")
                    val=None
                if "element" in col:
                    f["element"]=col["element"]
                    if not col["element"]:
                        flags.append("missing_analyte")
                        weak.append(name)
            elif MISSING.fullmatch(val):
                val=None
            v[name]=val
            fields[name]=f
        if not cycles and any(k.split(".")[0]=="recovery_pct" for k in u):
            flags.append("unknown_basis")
        if not identified and not (any(v[k] is not None and k.split(".")[0] in CONDITIONS for k in u)
                                   and any(v[k] is not None and k.split(".")[0] in ENDPOINTS for k in u)):
            issues.append(dict(row=index,reason="无编号的行缺少可配对条件或结果"))
            continue
        if "potential" in v:
            header_ref=cols[fields["potential"]["column"]-1]["reference"]
            row_ref=v.get("reference")
            ref=header_ref or row_ref
            if row_ref and header_ref and compact(row_ref).lower()!=compact(header_ref).lower():
                ref=None
                flags.append("reference_conflict")
            fields["potential"]["reference"]=ref
            if not ref:
                weak.append("potential")
                flags.append("missing_reference")
        if cycles:
            if re.search(r"(?i)average|mean|avg\.?|平均|均值", v.get("cycle") or ""):
                flags.append("cycle_summary")
            else:
                flags.append("cycle_observation")
            if "recovery_pct" in v:
                flags.append("unknown_basis")
            if "er" in v and compact(fields["er"]["header"]) == "ER":
                flags.append("check_er")
                weak.append("er")
        if not any(v.get(k) for k in ("sample","test","minerals","medium","cycle")):
            flags.append("missing_sample")
            weak.extend(u)
        if not any(v[k] is not None for k in u):
            issues.append(dict(row=index,reason="无可验证的过程测量值"))
            continue
        result.append(dict(row=index,header_row=i+1,values=v,units=u,fields=fields,flags=flags,weak=weak))
    return dict(process=result,issues=issues)
