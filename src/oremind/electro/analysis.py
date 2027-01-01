"""Review ordered observations. Never infer frequency, reference, area or missing samples."""
import math
from decimal import Decimal

from .models import Nyquist, Sweep, TimeTrace


def report(data, tool, result, warnings):
    return {
        "schema": "oremind.electro/1", "tool": tool,
        "status": "review" if result else "insufficient", "result": result,
        "review_required": True, "training_allowed": False, "warnings": warnings,
        "provenance.json": {"input": data.model_dump(), "index_base": 1},
    }


def sweep(data: Sweep):
    tool = "electro_sweep"

    def stop(reason):
        return report(data, tool, {}, [reason])

    missing = {"?", "n/a", "na", "-", "unknown", "none", "not reported", "unspecified",
               "未知", "未注明", "未说明", "未标注", "未提供", "不详", "无", "未给出"}
    if not data.reference or data.reference.casefold() in missing:
        return stop("缺少电位参比信息，请查明参比电极和介质后再复核。")
    if not data.continuous:
        return stop("扫描不连续，不能跨断点判断极值。")
    p = data.points
    if any(a[0] == b[0] for a, b in zip(p, p[1:])):
        return stop("存在相邻等电位点，无法确定扫描方向，请核对采样顺序。")
    increasing = [b[0] > a[0] for a, b in zip(p, p[1:])]
    turns = [i for i in range(1, len(increasing)) if increasing[i] != increasing[i-1]]
    if len(turns) != (1 if data.mode == "CV" else 0):
        return stop("本工具仅支持一次折返的 CV 片段或单向 LSV。请按原顺序选择一个片段。")

    boundaries = [0, *turns, len(p)-1]
    branches = []
    notes = ["仅列出离散点的严格局部极值。未扣除背景，不能据此指认氧化还原峰或反应机理。"]
    factor = 1 if data.x_unit == "V" else 0.001
    for start, end in zip(boundaries, boundaries[1:]):
        if end - start < 2:
            return stop("每个扫描方向至少需三个点，含端点。")
        hits = []
        for i in range(start+1, end):
            x, y = p[i]
            before, after = p[i-1][1], p[i+1][1]
            if y > max(before, after) or y < min(before, after):
                key = "current_density" if "/" in data.y_unit else "current"
                hits.append({"index": i+1, "type": "maximum" if y > before else "minimum",
                             "potential_V": x*factor, key: y})
        if not hits:
            notes.append(f"第 {start+1} 至 {end+1} 点无严格内部极值。端点、换向点和平台不计。")
        branches.append(dict(direction="increasing" if increasing[start] else "decreasing",
                             start_index=start+1, end_index=end+1, extrema=hits))
    return report(data, tool, dict(mode=data.mode, reference=data.reference, branches=branches,
                                   current_unit=data.y_unit, density="/" in data.y_unit), notes)


def _integrals(values):
    positive = math.fsum(v for v in values if v > 0)
    negative = math.fsum(v for v in values if v < 0)
    return dict(positive=positive, negative=negative, net=math.fsum(values))


def charge(data: TimeTrace):
    tool = "electro_charge"
    if not data.continuous:
        return report(data, tool, {}, ["存在已知断点，请分段提交。未对缺失时间区间补线。"])
    timescale = {"ms": .001, "s": 1, "min": 60, "h": 3600}[data.x_unit]
    current = data.y_unit.split("/")[0]
    scale = {"A": 1, "mA": .001, "uA": 1e-6, "µA": 1e-6, "μA": 1e-6}[current]
    density = "/" in data.y_unit
    pieces, crossings, intervals = [], [], []
    # Honor the declared limit at the decimal precision of the supplied times.
    limit = Decimal(str(data.max_gap_s))
    seconds = Decimal(str(timescale))
    for i, ((t0, y0), (t1, y1)) in enumerate(zip(data.points, data.points[1:]), 1):
        interval = (Decimal(str(t1))-Decimal(str(t0)))*seconds
        dt = float(interval)
        if dt <= 0:
            return report(data, tool, {}, [f"第 {i} 至 {i+1} 点的时间未严格递增，未重排或积分。"])
        if interval > limit:
            return report(data, tool, {}, [f"第 {i} 至 {i+1} 点间隔 {interval} s 超过允许值 {limit} s，未积分。"])
        intervals.append(dt)
        a, b = y0*scale, y1*scale
        if a < 0 < b or b < 0 < a:
            # Two triangles. Calculate both durations directly to retain a short tail.
            span = abs(a)+abs(b)
            left, right = dt*(abs(a)/span), dt*(abs(b)/span)
            crossings.append(t0*timescale + left)
            pieces.extend((a*left/2, b*right/2))
        else:
            pieces.append((a+b)*dt/2)
    per_area = _integrals(pieces) if density else None
    notes = ["只积分给定时间窗，点间按线性变化。正负号沿用输入，未扣背景，不能直接推断金属沉积量或电流效率。"]
    if density and data.area is None:
        total = None
        notes.append("缺少同一基准下的电极面积，仅给出面积电量，不能换算总电量。")
    else:
        area = data.area.cm2 if density else 1
        total = _integrals([v*area for v in pieces])
    return report(data, tool, dict(charge_C=total, charge_C_cm2=per_area,
                                   duration_s=math.fsum(intervals), largest_gap_s=max(intervals),
                                   zero_crossings_s=crossings,
                                   method="piecewise linear trapezoids split at sign changes"), notes)


def nyquist(data: Nyquist):
    result = []
    notes = ["逐点计算，不拟合等效电路，未推断溶液电阻或电荷转移电阻。"]
    if data.frequency_Hz is None:
        notes.append("没有逐点频率，不能据图形位置推断频率。")
    for i, (real, vertical) in enumerate(data.points):
        imag = -vertical if data.ordinate == "-Im" else vertical
        modulus = math.hypot(real, imag)
        phase = math.degrees(math.atan2(imag or 0.0, real)) if modulus else None
        result.append(dict(index=i+1, re=real, im=imag, magnitude=modulus, phase_deg=phase,
                           frequency_Hz=data.frequency_Hz[i] if data.frequency_Hz else None))
    if any(r["phase_deg"] is None for r in result):
        notes.append("零阻抗点的相角无定义，保留为空。")
    return report(data, "electro_nyquist", dict(points=result, unit=data.x_unit,
                                                ordinate=data.ordinate), notes)


TOOLS = {
    "electro_sweep": (Sweep, sweep),
    "electro_charge": (TimeTrace, charge),
    "electro_nyquist": (Nyquist, nyquist),
}


def calculate(tool, data):
    model, fn = TOOLS[tool]
    return fn(model.model_validate(data))
