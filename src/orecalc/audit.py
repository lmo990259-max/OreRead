"""Trace every quantity through conversion; confidence describes evidence, not prediction."""
import json
from math import isfinite
from .models import Quantity, Trial
from . import __version__

# Each column is converted into the first listed unit.
UNITS = {
    "g": {"g": 1, "mg": 0.001, "kg": 1000, "t": 1e6},
    "grade_pct": {"%": 1, "g/t": 0.0001, "mg/kg": 0.0001},
    "%": {"%": 1},
    "g/L": {"g/L": 1, "mg/L": 0.001},
    "L": {"L": 1, "mL": 0.001},
    "A": {"A": 1, "mA": 0.001},
    "s": {"s": 1, "min": 60, "h": 3600},
    "V": {"V": 1, "mV": 0.001},
    "g/mol": {"g/mol": 1},
}


class Audit:
    def __init__(self, tool, context):
        self.tool = tool
        self.context = context
        self.inputs = {}
        self.low = {}
        self.warnings = []

    def record(self, name, value, unit, source, **details):
        self.inputs[name] = dict(value=value, unit=unit, source=source, **details)
        if not source:
            self.low[name] = "未提供具体出处，待回查原始记录"

    def get(self, name: str, q: Quantity, dim: str, *, positive=False) -> float:
        for tag in ("run", "stage", "analyte"):
            given = getattr(q, tag)
            if given is not None and given != self.context[tag]:
                raise ValueError(f"{name} 的 {tag} 与本次核算不一致")
        units = UNITS[dim]
        if q.unit not in units:
            raise ValueError(f"{name} 只接受 {'、'.join(units)}")
        value = q.value * units[q.unit]
        if (positive and value <= 0) or (dim in ("%", "grade_pct") and value > 100):
            raise ValueError(f"{name} 数值超出允许范围，请核实分母、单位或干基")
        if q.value and (value == 0 or value < 1e-30):
            raise ValueError(f"{name} 过小，核对数量级")
        self.record(name, q.value, q.unit, q.source, normalized=value,
                    normalized_unit="%" if dim == "grade_pct" else dim)
        return value

    def flag_range(self, name, value):
        if not isfinite(value):
            raise ValueError("结果超出可计算范围")
        if value < -1e-9 or value > 100 + 1e-9:
            self.warnings.append(f"{name}超出常规 0–100% 范围，保留原值，复核边界与输入")

    def finish(self, formula, substitution, result, scope, status=None):
        notes = [f"{k} · {v}" for k, v in self.low.items()] + self.warnings
        record = {
            "schema": "orecalc.result/1", "tool": self.tool, "version": __version__, "formula": formula,
            "substitution": substitution, "result": result, "scope": scope,
            "status": status or ("review" if notes else "calculated"),
            "warnings": self.warnings, "review_required": True, "training_allowed": False,
            "provenance.json": {"context": self.context, "inputs": self.inputs,
                                "derived_by": self.tool, "formula": formula},
            "confidence.json": {"low_confidence": self.low, "human_verified": False,
                                "reason": "仅核算输入，未核实原文或原始测量"},
            "extraction_log.md": "# OreCalc · " + self.tool + "\n\n" +
                "\n".join("- " + text for text in (notes or ["无已知缺项，仍需人工复核原始条件。"])),
        }
        json.dumps(record, allow_nan=False)
        return record

    @classmethod
    def for_trial(cls, tool, data: Trial):
        return cls(tool, {k: getattr(data, k) for k in ("run", "stage", "analyte")})
