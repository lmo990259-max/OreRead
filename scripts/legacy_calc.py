"""OreCalc preview. Standard library only, one explicitly selected basis at a time."""
import argparse
import json
import math
from pathlib import Path
import sys

F=96485.33212  # C/mol, rounded for display. https://physics.nist.gov/cgi-bin/cuu/Value?f=
VERSION="0.1.0a1"


def keys(d,required,optional=()):
    if not isinstance(d,dict) or not set(required)<=set(d) or set(d)-set(required)-set(optional):
        raise ValueError("核对字段和单位，必需字段 "+", ".join(required))


def number(x,name,*,positive=False,maximum=1e15):
    if (type(x) not in (int,float) or not 0<=x<=maximum or not math.isfinite(x)
            or (positive and x<=0) or (x and x<1e-15)):
        raise ValueError("数值或范围无效 "+name)
    return x


def grade_limit(unit):
    if unit not in ("g/t","%"):
        raise ValueError("同一组品位请统一使用 % 或 g/t")
    return 100 if unit=="%" else 1e6


def metal(d,warnings):
    keys(d,["feed_grade","element","grade_unit","products"])
    if not isinstance(d["element"],str) or not d["element"].strip():
        raise ValueError("缺少组分")
    maximum=grade_limit(d["grade_unit"])
    feed=number(d["feed_grade"],"feed_grade",positive=True,maximum=maximum)
    products=d["products"]
    if not isinstance(products,list) or not 2<=len(products)<=100:
        raise ValueError("需要 2 至 100 个互斥产品")
    names=set()
    streams=[]
    for p in products:
        keys(p,["name","grade","yield_pct"],["recovery_pct"])
        if not isinstance(p["name"],str):
            raise ValueError("缺少产品名")
        name="".join(p["name"].casefold().split())
        if not name or name in names or name in {"原矿","给矿","合计","总计","小计","feed","rawore","total","subtotal"}:
            raise ValueError("排除重复产品、给矿及合计")
        names.add(name)
        y=number(p["yield_pct"],"yield_pct",maximum=100)
        g=number(p["grade"],"grade",maximum=maximum)
        calc=y*g/feed
        reported=number(p["recovery_pct"],"recovery_pct",maximum=100) if "recovery_pct" in p else None
        if reported is None:
            warnings.append(name+" 缺原文回收率")
        elif abs(calc-reported)>.100000001:
            warnings.append(name+" 回收率差异超过 0.10 个百分点")
        streams.append(dict(name=p["name"],calculated_pct=calc,reported_pct=reported,substitution=f"{y} × {g} / {feed}"))
    total=sum(p["yield_pct"] for p in products)
    weighted=sum(p["yield_pct"]*p["grade"]/100 for p in products)
    recovery=sum(p["calculated_pct"] for p in streams)
    reported=sum(p["reported_pct"] for p in streams) if all(p["reported_pct"] is not None for p in streams) else None
    for k,v in (("产率",total),("反算回收率",recovery),("原文回收率",reported)):
        if v is not None and abs(v-100)>.100000001:
            warnings.append(k+"合计偏离 100%")
    return ("εᵢ(%) = γᵢ(%) × βᵢ / α, α* = Σγᵢβᵢ/100",
            "各产品代入值见 products.substitution",
            dict(weighted_feed_grade=weighted,grade_unit=d["grade_unit"],yield_sum_pct=total,
                 calculated_sum_pct=recovery,reported_sum_pct=reported,products=streams),
            "同一次试验、同一作业口径、同一组分，全部互斥干基产品；不得重复计算循环中矿。")


# Each scheme declares every input and identifies which must be positive.
FIELDS={
    "residue_leaching":("feed_g feed_grade residue_g residue_grade grade_unit","feed_g feed_grade residue_g"),
    "solution_depletion":("initial_mg_L initial_L final_mg_L final_L removed_sample_mg","initial_mg_L initial_L final_L"),
    "electrode_recovery":("initial_mg_L initial_L assayed_metal_mg","initial_mg_L initial_L"),
    "current_efficiency":("current_A time_s electrons molar_mass_g_mol assayed_metal_g","current_A time_s electrons molar_mass_g_mol"),
    "specific_energy":("cell_V current_A time_h assayed_metal_g","cell_V current_A time_h assayed_metal_g"),
}


def compute(kind,d):
    required,positive=FIELDS[kind]
    keys(d,required.split())
    limit=grade_limit(d["grade_unit"]) if "grade_unit" in d else 1e15
    a=[number(d[k],k,positive=k in positive.split(),maximum=limit if k.endswith("grade") else 1e15)
       for k in required.split() if k!="grade_unit"]
    if kind=="residue_leaching":
        f,g,r,b=a
        return ("L(%) = 100 × (1 − mᵣβ / (m₀α))",f"100 × (1 − {r} × {b} / ({f} × {g}))",
                dict(leached_pct=100*(1-r*b/(f*g))),
                "干基给矿与全部浸渣、同一组分同一品位单位。流失的固体会使浸出率偏高。")
    if kind=="solution_depletion":
        c,v,end,vol,sample=a
        change=c*v-end*vol-sample
        return ("D(%) = 100 × (C₀V₀ − C₁V₁ − m_sample)/(C₀V₀)",
                f"100 × ({c} × {v} − {end} × {vol} − {sample}) / ({c} × {v})",
                dict(depletion_pct=100*change/(c*v),removed_from_solution_mg=change),
                "无外加目标金属，计入所有取样带走的金属。溶液减少还可能来自沉淀、吸附等，不能当作阴极回收量。")
    if kind=="electrode_recovery":
        c,v,m=a
        return ("R(%) = 100 × m_cathode / (C₀V₀)",f"100 × {m} / ({c} × {v})",
                dict(recovery_pct=100*m/(c*v)),
                "以初始溶液金属为分母。阴极金属质量须经净增量和纯度校正，无其他金属来源。")
    if kind=="current_efficiency":
        cur,t,z,M,m=a
        if not float(z).is_integer():
            raise ValueError("电子转移数须为正整数")
        theory=M*cur*t/(z*F)
        return ("m* = MIt/(zF), η(%) = 100 × m/m*",
                f"100 × {m} / ({M} × {cur} × {t} / ({z} × {F}))",
                dict(theoretical_g=theory,efficiency_pct=100*m/theory,charge_C=cur*t,faraday_C_mol=F),
                "恒电流绝对值，单一已知电子转移数，使用实测纯金属增量。混合价态需另算，变电流需积分。")
    u,i,t,m=a
    return ("E(kWh/kg) = U_cell(V) × I(A) × t(h) / m(g)",f"{u} × {i} × {t} / {m}",
            dict(kWh_per_kg=u*i*t/m,electricity_kWh=u*i*t/1000),
            "恒槽压与恒电流的直流槽电耗，不含辅助设备。参比电极电位不能代替槽电压。")


def calculate(operation,inputs):
    warnings=[]
    if operation=="metal_balance":
        formula,substitution,results,limits=metal(inputs,warnings)
    elif isinstance(operation,str) and operation in FIELDS:
        formula,substitution,results,limits=compute(operation,inputs)
        for name,value in results.items():
            if name.endswith("_pct") and not 0<=value<=100:
                warnings.append(name+" 超过物理范围，原计算值保留。核对基准、单位、取样及测量误差。")
    else:
        raise ValueError("不支持的计算类型")
    return dict(version=VERSION,operation=operation,inputs=inputs,formula=formula,
                substitution=substitution,results=results,limitations=limits,warnings=warnings,
                training_allowed=False,review_required=True)


def main():
    p=argparse.ArgumentParser(description="OreCalc · explicitly supplied measurements only")
    p.add_argument("--version",action="version",version=VERSION)
    p.add_argument("input",type=Path)
    args=p.parse_args()
    try:
        job=json.loads(args.input.read_text(encoding="utf-8-sig"))
        keys(job,["operation","inputs"])
        result=calculate(**job)
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    except (ValueError,OSError,TypeError) as err:
        p.error(str(err))
    return int(bool(result["warnings"]))

if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
