"""Steady state from user-specified stage splits. No reconciliation or hidden fitting."""
from math import fsum

import numpy as np

from orecalc.audit import UNITS

from .balance import amounts, assumptions, balance, report
from .models import Prediction


def solve(data):
    d = Prediction.model_validate(data)
    tool = "flow_solve"
    notes = assumptions(d)
    for f in d.feeds:
        for k,v in f.grades.items():
            if v is None:
                notes.append(f"{f.id} 的 {k} 给矿品位未知，不能预测全流程。")
    if notes:
        return report(tool,d,{},notes,True)

    def stop(reason):
        return report(tool,d,{},[reason],True)

    idx = {k:i for i,k in enumerate(d.stages)}
    n = len(idx)
    feed_content = {s.id:amounts(s,d.grade_units) for s in d.feeds}
    predicted = {s.id:{} for s in d.routes}
    for k in [None,*d.grade_units]:
        label = "干矿" if k is None else k
        share = {s.id:s.mass_pct if k is None else s.distribution_pct[k] for s in d.routes}
        for name in idx:
            value = fsum(share[s.id] for s in d.routes if s.origin==name)
            if abs(value-100) > 1e-9:
                raise ValueError(f"{name} 的 {label} 出口分配合计为 {value:g}%，应为 100%，未自动归一化")
        # x = f + A x, where x contains ALL stage inputs, including returns.
        matrix = np.eye(n)
        fresh = np.zeros(n)
        for f in d.feeds:
            fresh[idx[f.target]] += f.mass if k is None else feed_content[f.id][k]
        for s in d.routes:
            if s.target is not None:
                matrix[idx[s.target],idx[s.origin]] -= share[s.id]/100
        try:
            # Solve also for the amplification of one unit fed at each node.
            sol = np.linalg.solve(matrix, np.column_stack((fresh, np.eye(n))))
        except np.linalg.LinAlgError:
            return stop(f"{label} 存在无解或不唯一的循环，请检查各出口的分配比例。")
        if not np.isfinite(sol).all() or np.max(np.abs(sol[:,1:])) > 1e6:
            return stop(f"{label} 的回路放大过大，无法稳定求解。")
        inputs = sol[:,0]
        if np.min(inputs) < 0:
            return stop(f"{label} 出现负物流，请核对循环和作业参数。")
        for s in d.routes:
            predicted[s.id][k] = float(inputs[idx[s.origin]])*share[s.id]/100

    streams = [f.model_dump() for f in d.feeds]
    for s in d.routes:
        row = predicted[s.id]
        mass = row[None]
        if not 1e-12 <= mass <= 1e12:
            return stop(f"{s.id} 的干矿量超出计算范围。")
        grades = {}
        for k,unit in d.grade_units.items():
            fraction = row[k]/mass
            if fraction > 1+1e-12:
                return stop(f"{s.id} 的 {k} 推算质量大于干矿量，分配条件不合理。")
            grades[k] = min(1.0,fraction)*100/UNITS["grade_pct"][unit]
        edge = s.model_dump(exclude={"mass_pct","distribution_pct"})
        streams.append(dict(edge,mass=mass,grades=grades))

    measured = d.model_dump(exclude={"feeds","routes"})
    checked = balance(dict(measured,streams=streams))
    r = checked["result"]
    # Verify residuals independently of the user's reporting tolerance.
    for b in [r["overall"], *r["stages"].values()]:
        for c in [b["mass"], *b["components"].values()]:
            gap = c["gap_pp"]
            if (gap is not None and abs(gap)>1e-6) or (gap is None and c["residual"]):
                return stop("回代未通过数值守恒检查，请核对分配比例的精度。")
    r.update(basis="model",solved_streams=streams)
    notes = ["基于固定分配比例的稳态预测。数学闭合不能证明工艺参数正确，需用实测数据复核。"]
    return report(tool,d,r,notes+checked["warnings"],checked["status"]=="insufficient")
