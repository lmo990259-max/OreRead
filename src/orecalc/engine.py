"""OreCalc numerical core. No file access, network or implicit tool calls."""
from math import fsum
from decimal import Decimal, localcontext
import re

from . import models as m
from .audit import Audit

FARADAY = 96485.33212
F_SOURCE = "https://physics.nist.gov/cgi-bin/cuu/Value?f="


def metal_balance(x: m.Balance, a: Audit):
    feed = a.get("feed_grade", x.feed_grade, "grade_pct", positive=True)
    a.context.update(complete=x.complete, tolerance_pp=x.tolerance_pp)
    names, rows, subs = set(), [], []
    for index, stream in enumerate(x.products):
        if stream.name.casefold() in names:
            raise ValueError("产品重名，核对干基产率是否重复累计")
        names.add(stream.name.casefold())
        prefix = f"products[{index}]."
        y = a.get(prefix + "yield_pct", stream.yield_pct, "%")
        grade = a.get(prefix + "grade", stream.grade, "grade_pct")
        recovery = y * grade / feed
        a.flag_range(stream.name + "回收率", recovery)
        row = dict(name=stream.name, yield_pct=y, recovery_pct=recovery)
        if stream.reported is not None:
            reported = a.get(prefix + "reported", stream.reported, "%")
            row["difference_pp"] = recovery - reported
            if abs(recovery - reported) > x.tolerance_pp + 1e-9:
                a.warnings.append(stream.name + "与原报回收率差值超过阈值")
        rows.append(row)
        subs.append(f"{stream.name} = {y} × {grade} / {feed} = {recovery:.10g}%")
    mass = fsum(r["yield_pct"] for r in rows)
    metal = fsum(r["recovery_pct"] for r in rows)
    if not x.complete:
        a.warnings.append("只提供了部分产品，无法判定全部产品是否闭合")
    for label, total in [("产率", mass), ("金属回收率", metal)]:
        if (x.complete or total > 100) and abs(total - 100) > x.tolerance_pp + 1e-9:
            a.warnings.append(label + "合计偏离 100% 超过阈值")
    return a.finish("Rᵢ(%) = Yᵢ(%) × βᵢ / α；闭合差(pp) = Σ指标 − 100", subs,
                    dict(products=rows, sum_yield_pct=mass, sum_recovery_pct=metal,
                         mass_gap_pp=mass-100 if x.complete else None,
                         metal_gap_pp=metal-100 if x.complete else None),
                    "同一实验、给矿基准、干基、目标组分。仅合计互斥排出产品，禁止混入中间循环流和合计行。")


def residue_leaching(x: m.Residue, a: Audit):
    feed = a.get("feed_mass", x.feed_mass, "g", positive=True)
    alpha = a.get("feed_grade", x.feed_grade, "grade_pct", positive=True)
    resid = a.get("residue_mass", x.residue_mass, "g")
    beta = a.get("residue_grade", x.residue_grade, "grade_pct")
    eta = 100 * (1 - resid * beta / (feed * alpha))
    a.flag_range("浸出率", eta)
    return a.finish("η(%) = 100 × [1 − m渣 β / (m给 α)]",
                    f"100 × [1 − {resid} × {beta} / ({feed} × {alpha})]",
                    dict(leaching_pct=eta, feed_target_g=feed*alpha/100, residue_target_g=resid*beta/100),
                    "干基浸渣法。需完整回收残渣、无目标组分外加及其他未计固体损失。不能据此判定最终回收率。")


def initial(x, a):
    c = a.get("initial_concentration", x.initial_concentration, "g/L", positive=True)
    v = a.get("initial_volume", x.initial_volume, "L", positive=True)
    return c, v


def solution_decrease(x: m.Solution, a: Audit):
    c0, v0 = initial(x, a)
    c1 = a.get("final_concentration", x.final_concentration, "g/L")
    v1 = a.get("final_volume", x.final_volume, "L", positive=True)
    value = 100 * (1 - c1 * v1 / (c0 * v0))
    a.flag_range("液相减少比例", value)
    return a.finish("D(%) = 100 × [1 − C₁V₁ / (C₀V₀)]",
                    f"100 × [1 − {c1} × {v1} / ({c0} × {v0})]",
                    dict(decrease_pct=value, initial_g=c0*v0, final_g=c1*v1),
                    "仅比较两时刻溶液库存。取样、补液、沉淀及吸附均需单独核查，不能推断阴极回收量。")


def deposit(x, a, *, positive=False):
    mass = a.get("deposit", x.deposit, "g", positive=positive)
    pct = a.get("purity", x.purity, "%", positive=positive)
    return mass * pct / 100, f"m = {mass} × {pct} / 100 g"


def cathode_recovery(x: m.Cathode, a: Audit):
    mass, expr = deposit(x, a)
    c, v = initial(x, a)
    value = 100 * mass / (c * v)
    a.flag_range("阴极实际回收率", value)
    return a.finish("m = m净沉积物 × 纯度(%) / 100；R(%) = 100 m / (C₀V₀)",
                    [expr, f"100 × {mass} / ({c} × {v})"],
                    dict(cathode_recovery_pct=value, target_mass_g=mass, initial_g=c*v),
                    "批次初始溶液中目标金属为基准。无外加目标金属，沉积物应扣除基底并按干基纯度校正。")


def integrate(x, a, *, power):
    values, terms = [], []
    for index, period in enumerate(x.segments):
        key = f"segments[{index}]."
        amps = a.get(key+"current", period.current, "A")
        sec = a.get(key+"duration", period.duration, "s", positive=True)
        factors = [amps, sec]
        if power:
            factors.insert(0, a.get(key+"voltage", period.voltage, "V"))
        terms.append(" × ".join(map(str, factors)))
        values.append(amps * sec * (factors[0] if power else 1))
    total = fsum(values)
    if total <= 0:
        raise ValueError("有效总电量或能量必须大于零")
    return total, " + ".join(terms)


def current_efficiency(x: m.Efficiency, a: Audit):
    mass, expr = deposit(x, a)
    charge, terms = integrate(x, a, power=False)
    molar = a.get("molar_mass", x.molar_mass, "g/mol", positive=True)
    a.record("electrons", x.electrons, "1", x.electrons_source)
    a.record("F", FARADAY, "C/mol", F_SOURCE)
    theoretical = molar * charge / (x.electrons * FARADAY)
    value = 100 * mass / theoretical
    a.flag_range("表观电流效率", value)
    return a.finish("m = m净沉积物 × 纯度(%) / 100；Q = ΣIΔt；η(%) = 100 mzF / (MQ)",
                    [expr, f"Q = {terms} C", f"100 × {mass} × {x.electrons} × {FARADAY} / ({molar} × {charge})"],
                    dict(charge_C=charge, target_mass_g=mass, theoretical_g=theoretical, current_efficiency_pct=value),
                    "恒定分段单向沉积，指定目标反应电子数和摩尔质量。假定目标产物无后续损失、化学增重或再溶解。")


def specific_energy(x: m.Energy, a: Audit):
    mass, expr = deposit(x, a, positive=True)
    joules, terms = integrate(x, a, power=True)
    kwh = joules / 3.6e6
    return a.finish("m = m净沉积物 × 纯度(%) / 100；e = Σ(UIΔt) / 3600000 / (m克/1000)",
                    [expr, f"({terms}) / 3600000 / ({mass} / 1000)"],
                    dict(energy_kWh=kwh, target_mass_g=mass, specific_energy_kWh_kg=kwh/(mass/1000)),
                    "分段恒定直流槽电压和电流，仅计槽电耗。分母为目标金属净质量，未计泵、加热或整流损失。")


ROW_FIELDS = ("feed_grade", "grade", "yield_pct", "recovery_pct")


def rounding_range(metrics):
    """Conservative extrema for a ratio of non-negative printed decimals.

    No distribution is assumed. Overlap never proves the source is correct.
    """
    if not all(isinstance(metrics[k], str) for k in ROW_FIELDS):
        return None
    with localcontext() as ctx:
        ctx.prec = 90

        def bounds(k):
            v = Decimal(metrics[k].strip())
            half = Decimal(5).scaleb(v.as_tuple().exponent - 1)
            return max(Decimal(0), v - half), v + half

        (al, ah), (bl, bh), (yl, yh), (rl, rh) = map(bounds, ROW_FIELDS)
        if al <= 0:
            return None
        lo = yl * bl / ah
        hi = min(Decimal(100), yh) * bh / al
        return dict(low_pct=float(lo), high_pct=float(hi),
                    compatible=bool(lo <= min(Decimal(100), rh) and hi >= rl),
                    assumption="各字段按显示末位四舍五入，向两侧各放宽半个末位。仅作相容性筛查。")


def check_oreread_row(x: m.RowCheck, a: Audit):
    """One-way data projection from an already supplied evidence row. Never load a URL."""
    row = x.row
    scope = "单条干基选矿记录。以相同作业给矿及相同品位单位为前提。差值为计算值减原报值，单位为百分点。"
    a.context.update(row.model_dump(exclude={"metrics", "locator"}, by_alias=True),
                     same_grade_unit=x.same_grade_unit, tolerance_pp=x.tolerance_pp)

    def abstain(reason, status="insufficient"):
        a.warnings.append(reason)
        return a.finish("Y × β / α", [], {}, scope, status=status)

    if row.process not in {"浮选", "磁选/重选", "联合流程"} or row.basis not in {
        "表内给矿", "作业给矿", "试验给矿", "单段"
    }:
        return abstain("不支持的工艺或给矿基准，禁止套用选矿公式", "out_of_scope")
    if x.same_grade_unit is False:
        return abstain("品位单位或计量对象不同，请先核实换算")
    if row.grade_unit is not None and row.grade_unit not in {"%", "g/t", "mg/kg"}:
        return abstain("无法确认原表品位单位，不能使用浓度或药剂量代替品位")
    if row.feed_grade_unit is not None and row.feed_grade_unit != row.grade_unit:
        return abstain("给矿和产品单位标注不一致，需人工核对")
    unknown_unit = x.same_grade_unit is None and not row.grade_unit
    numbers = {}
    for k in ROW_FIELDS:
        raw = row.metrics.get(k)
        loc = row.locator.get(k)
        unit = "%" if k.endswith("_pct") else (row.grade_unit or "原表品位单位")
        a.record(k, raw, unit, (row.source + " / " + loc) if loc and loc.strip() else None)
        if raw is None or not re.fullmatch(r"[0-9]{1,18}(?:\.[0-9]{1,24})?", str(raw).strip()):
            a.low[k] = "缺值或无法唯一解析为非负数，保留原表"
            continue
        value = float(raw)
        if (k == "feed_grade" and value == 0) or (k.endswith("_pct") and value > 100):
            a.low[k] = "分母为零或百分比超出范围"
            continue
        if k in ("feed_grade", "grade") and row.grade_unit is not None:
            upper = 100 if row.grade_unit == "%" else 1_000_000
            if value > upper:
                a.low[k] = "品位质量分数超过 100%，请核对单位"
                continue
        numbers[k] = value
    if len(numbers) != len(ROW_FIELDS):
        return abstain("字段不足或超范围，未核算，未补值")
    alpha, beta, y, reported = (numbers[k] for k in ROW_FIELDS)
    value = y * beta / alpha
    diff = value - reported
    a.flag_range("计算回收率", value)
    if abs(diff) > x.tolerance_pp + 1e-9:
        a.warnings.append("差值超过阈值，核对精度、单位及基准，禁止自动改写原值")
    rounding = rounding_range(row.metrics)
    if rounding is not None and not rounding["compatible"]:
        a.warnings.append("按给定末位舍入假设仍无交集，建议核对原始数字与计算基准")
    if row.grade_unit and x.same_grade_unit is None:
        a.warnings.append("按整行标注的品位单位试算，仍需复核原表单位、干基及给矿范围")
    if unknown_unit:
        a.warnings.append("未确认品位单位及干基相同，仅给出条件估算")
        a.low["same_grade_unit"] = "原记录未显式核实可比性"
    return a.finish("R(%) = Y(%) × β / α；Δ(pp) = R − R原报",
                    [f"{y} × {beta} / {alpha}", f"{value:.10g} − {reported}"],
                    dict(calculated_pct=value, reported_pct=reported, difference_pp=diff, rounding=rounding),
                    scope, status="conditional" if unknown_unit else None)


TOOLS = {
    "metal_balance": (m.Balance, metal_balance),
    "residue_leaching": (m.Residue, residue_leaching),
    "solution_decrease": (m.Solution, solution_decrease),
    "cathode_recovery": (m.Cathode, cathode_recovery),
    "current_efficiency": (m.Efficiency, current_efficiency),
    "specific_energy": (m.Energy, specific_energy),
    "check_oreread_row": (m.RowCheck, check_oreread_row),
}


def calculate(tool: str, data: dict | m.Strict) -> dict:
    if tool not in TOOLS:
        raise ValueError("未知工具")
    model, fn = TOOLS[tool]
    validated = model.model_validate(data)
    audit = Audit.for_trial(tool, validated) if isinstance(validated, m.Trial) else Audit(tool, {})
    return fn(validated, audit)
