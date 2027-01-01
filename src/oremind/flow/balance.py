"""Dry-solids and component balances, with separate operation and external cuts."""
from math import fsum

from orecalc.audit import UNITS

from .models import Measured


def report(tool, data, result, warnings, insufficient=False):
    return {
        "schema": "oremind.flow/1", "tool": tool, "result": result,
        "status": "insufficient" if insufficient else "review",
        "review_required": True, "training_allowed": False, "warnings": warnings,
        "provenance.json": {"input": data.model_dump(), "basis": "dry steady state",
                            "formula": "gap_pp = 100 * (output - input) / input",
                            "component_mass_unit": getattr(data, "circuit", data).mass_unit},
    }


def assumptions(d):
    return [msg for valid,msg in (
        (d.dry_basis, "未确认统一干基，请先核对含水率和质量基准。"),
        (d.steady_state, "未确认稳态，不能忽略作业中的物料积存。"),
        (d.complete, "物流不完整，未计算全流程或作业闭合差。"),
    ) if not valid]


def ratio(a, b):
    return None if a is None or not b else 100*a/b


def total(values):
    return None if None in values else fsum(values)


def state(flags):
    return False if False in flags else None if None in flags else True


def closure(enter, leave, tolerance):
    residual = gap = within = None
    if enter is not None and leave is not None:
        residual = leave-enter
        gap = ratio(residual, enter)
        if gap is not None:
            within = abs(gap) <= tolerance+1e-10
        elif leave:
            within = False
    return dict(input=enter, output=leave, residual=residual, gap_pp=gap, within_tolerance=within)


def amounts(s, units):
    return {k: None if v is None else s.mass*v*UNITS["grade_pct"][units[k]]/100
            for k,v in s.grades.items()}


def balance(data):
    d = Measured.model_validate(data)
    notes = assumptions(d)
    if notes:
        return report("flow_balance", d, {}, notes, True)
    contents = {s.id:amounts(s,d.grade_units) for s in d.streams}
    for sid, values in contents.items():
        for k,v in values.items():
            if v is None:
                notes.append(f"{sid} 的 {k} 品位未知，相关金属量未补零。")

    def boundary(label, incoming, outgoing):
        mass = closure(fsum(s.mass for s in incoming), fsum(s.mass for s in outgoing), d.tolerance_pp)
        components = {k:closure(total([contents[s.id][k] for s in incoming]),
                                total([contents[s.id][k] for s in outgoing]), d.tolerance_pp)
                      for k in d.grade_units}
        flags = []
        for name,metric in [("干矿",mass), *components.items()]:
            flags.append(metric["within_tolerance"])
            if metric["within_tolerance"] is False:
                notes.append(f"{label} 的 {name} 收支超限，核对来源、工况、单位及边界。")
            if metric["input"] == 0:
                notes.append(f"{label} 的 {name} 输入为零，回收率与相对闭合差无定义。")
        outputs = {}
        for s in outgoing:
            recoveries = {k:ratio(contents[s.id][k], c["input"]) for k,c in components.items()}
            outputs[s.id] = dict(yield_pct=ratio(s.mass,mass["input"]), recovery_pct=recoveries)
        blended = {k:None if c["input"] is None else
                   (100*c["input"]/mass["input"])/UNITS["grade_pct"][d.grade_units[k]]
                   for k,c in components.items()}
        return dict(inputs=[s.id for s in incoming], mass=mass, components=components, feed_grades=blended,
                    outputs=outputs, balanced=state(flags))

    overall = boundary("全流程", [s for s in d.streams if s.role=="feed"],
                       [s for s in d.streams if s.role=="product"])
    stages = {k:boundary(k, [s for s in d.streams if s.target==k],
                         [s for s in d.streams if s.origin==k]) for k in d.stages}
    loads = {s.id:ratio(s.mass,overall["mass"]["input"]) for s in d.streams if s.role=="recycle"}
    result = dict(basis="supplied", mass_unit=d.mass_unit, grade_units=d.grade_units,
                  balanced=state([overall["balanced"], *(s["balanced"] for s in stages.values())]),
                  overall=overall, stages=stages, recycle_load_pct=loads, component_mass=contents)
    insufficient = any(c["gap_pp"] is None for b in [overall,*stages.values()]
                       for c in b["components"].values())
    return report("flow_balance", d, result, notes, insufficient)
