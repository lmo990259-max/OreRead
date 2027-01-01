"""Balanced arrays and ID-based checks for OreLab. No files, external state or global RNG."""
from fractions import Fraction
from itertools import product
from random import Random


def report(name, data, result, warnings, insufficient=False):
    return dict(schema="oremind.lab/1", tool=name, status="insufficient" if insufficient else "review",
                review_required=True, training_allowed=False, result=result, warnings=warnings,
                **{"provenance.json":{"input":data.model_dump(),"design_version":1}})


def array(plan):
    n = len(plan.factors)
    if plan.design == "one_factor":
        return [(i,) for i in range(len(plan.factors[0].levels))]
    if plan.design == "L9":
        return [(a,b,(a+b)%3,(a+2*b)%3)[:n] for a,b in product(range(3),repeat=2)]
    # Independent columns first so even a reduced L8 has eight distinct treatments.
    masks = (1,2,3) if plan.design=="L4" else (1,2,4,3,5,6,7)
    return [tuple((i & mask).bit_count()%2 for mask in masks[:n])
            for i in range(int(plan.design[1:]))]


def assignments(plan):
    result = []
    for idx,levels in enumerate(array(plan),1):
        treatment = f"T{idx:02d}"
        settings = {f.name:f.levels[v] for f,v in zip(plan.factors,levels,strict=True)}
        for rep in range(1,plan.replicates+1):
            result.append(dict(id=f"{treatment}-R{rep:02d}",treatment=treatment,
                               replicate=rep,settings=settings))
    return result


def schedule(plan):
    rows = assignments(plan)
    Random(plan.seed).shuffle(rows)
    for i,row in enumerate(rows,1):
        row.update(order=i,study=plan.study,factor_units={f.name:f.unit for f in plan.factors})
    return rows


def design(plan):
    rows = schedule(plan)
    notes = ["按本次给定水平生成候选试验顺序。请核对现场可行性、批次和固定条件。"]
    if plan.design != "one_factor":
        notes.append("正交主效应可能混入交互作用，需结合工艺确认。")
    return report("lab_design",plan,dict(runs=rows,n_runs=len(rows),
                  n_treatments=len(rows)//plan.replicates,
                  factor_units={f.name:f.unit for f in plan.factors}),notes)


def mean(seq):
    return sum(seq,Fraction()) / len(seq)


def observations(data, metrics):
    """Match by ID and actual settings. A missing value invalidates the complete analysis."""
    expected = {row["id"]:row for row in sorted(schedule(data.plan),key=lambda r:r["id"])}
    seen, units, values, missing = set(), set(), {}, []
    for run in data.runs:
        if run.id not in expected or run.id in seen:
            raise ValueError(f"{run.id} 试验编号未知或重复")
        target = expected[run.id]
        if run.study != data.plan.study or run.factor_units != target["factor_units"]:
            raise ValueError(f"{run.id} 所属研究或因素单位与计划不一致")
        for key in ("order","treatment","replicate"):
            if getattr(run,key) is not None and getattr(run,key)!=target[key]:
                raise ValueError(f"{run.id} 的 {key} 与计划不一致")
        if run.unit_id.casefold() in units:
            raise ValueError("试验单元重复。同一样品的技术平行测量应填在同一 readings 内")
        if run.settings != expected[run.id]["settings"]:
            raise ValueError(f"{run.id} 实际条件与计划不符，不能按行序直接套表")
        seen.add(run.id)
        units.add(run.unit_id.casefold())
        values[run.id] = {}
        for metric in metrics:
            m = run.metrics.get(metric.name)
            if m is None:
                missing.append(f"{run.id} 缺失 {metric.name}")
                continue
            if m.unit != metric.unit:
                raise ValueError(f"{run.id} 的 {metric.name} 单位与指标定义不同")
            for v in m.readings:
                if v is not None:
                    metric.valid_value(v)
            if None in m.readings:
                missing.append(f"{run.id} 的 {metric.name} 有空值")
                continue
            values[run.id][metric.name] = mean([Fraction(str(v)) for v in m.readings])
    missing += [f"缺少试验 {key}" for key in expected if key not in seen]
    if missing:
        return [], missing[:20]+[f"共 {len(missing)} 处缺项。未补零或删行，暂停本次计算。"]
    return [dict(row,values=values[rid]) for rid,row in expected.items()], []
