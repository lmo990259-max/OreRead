"""Explicit treatment assignments, response units and experimental unit identities."""
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, StringConstraints, model_validator
from orecalc.models import Strict, Text

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Number = Annotated[float, Field(ge=-1e12, le=1e12)]
Value = Number | Label


def unique_keys(value):
    if isinstance(value, dict):
        keys = {s.strip().casefold() for s in value if isinstance(s, str)}
        if len(keys) != len(value):
            raise ValueError("字段名称重复或格式不符，请检查大小写和空格")
    return value


class Factor(Strict):
    name: Label
    unit: Label = Field(description="Explicit factor unit. Use 1 for dimensionless or categorical levels.")
    levels: list[Value] = Field(min_length=2, max_length=16)

    @model_validator(mode="after")
    def check(self):
        if len({type(v) for v in self.levels}) != 1:
            raise ValueError("同一因素的水平需全部为数值或全部为类别")
        values = {v.casefold() if isinstance(v,str) else v for v in self.levels}
        if len(values) != len(self.levels):
            raise ValueError("同一因素的水平重复")
        return self


class Plan(Strict):
    study: Label
    design: Literal["one_factor", "L4", "L8", "L9"]
    factors: list[Factor] = Field(min_length=1, max_length=7)
    replicates: int = Field(ge=1, le=32, description="Independent runs per treatment, not repeat instrument readings.")
    seed: int = Field(ge=0, le=2147483647, description="Seed for the proposed execution order.")
    controls: Text = Field(description="Fixed sample, process, boundary and other controlled conditions.")

    @model_validator(mode="after")
    def shape(self):
        n = len(self.factors)
        if len({f.name.casefold() for f in self.factors}) != n:
            raise ValueError("因素名重复")
        if self.design == "one_factor":
            if n != 1:
                raise ValueError("单因素设计只改变一个因素")
            count = len(self.factors[0].levels)
        else:
            lo, hi, size = {"L4":(2,3,2), "L8":(3,7,2), "L9":(2,4,3)}[self.design]
            if not lo <= n <= hi or any(len(f.levels)!=size for f in self.factors):
                raise ValueError(f"{self.design} 需要 {lo} 至 {hi} 个因素，每个因素 {size} 个水平")
            count = int(self.design[1:])
        if count*self.replicates > 256:
            raise ValueError("每个计划最多 256 次试验")
        return self


class Measurement(Strict):
    unit: Label
    readings: list[Number | None] = Field(min_length=1, max_length=32,
        description="Technical readings on this one experimental unit. Null denotes missing.")


class Run(Strict):
    study: Label
    factor_units: Annotated[dict[Label, Label], BeforeValidator(unique_keys)] = Field(min_length=1,max_length=7)
    order: int | None = Field(None,ge=1,le=256,description="Planned order copied from lab_design.")
    treatment: Label | None = None
    replicate: int | None = Field(None,ge=1,le=32)
    id: Label = Field(description="Stable treatment and replicate ID from lab_design.")
    unit_id: Label = Field(description="Unique physical experimental unit ID. Never number re-readings as new units.")
    settings: Annotated[dict[Label, Value], BeforeValidator(unique_keys)] = Field(min_length=1,max_length=7)
    source: Text
    metrics: Annotated[dict[Label, Measurement], BeforeValidator(unique_keys)] = Field(min_length=1,max_length=8)


class Response(Strict):
    name: Label
    unit: Label
    kind: Literal["recovery","yield","grade","other"]
    direction: Literal["max","min"]

    @model_validator(mode="after")
    def units(self):
        if self.kind in ("recovery","yield") and self.unit != "%":
            raise ValueError("回收率与产率使用 %")
        if self.kind == "grade" and self.unit not in ("%","g/t","mg/kg"):
            raise ValueError("品位支持 %、g/t 或 mg/kg")
        return self

    def valid_value(self, value):
        if self.kind != "other":
            limit = 100 if self.unit=="%" else 1e6
            if not 0 <= value <= limit:
                raise ValueError(f"{self.name} 数值超出单位范围")
        if value and abs(value)<1e-24:
            raise ValueError(f"{self.name} 数值过小，请核对计量单位")


class Criterion(Response):
    scope: Literal["mean","each_run"] = Field("mean",
        description="Apply this bound to the treatment mean or to every independent run mean.")
    minimum: Number | None = Field(None, description="Inclusive lower bound under the specified scope.")
    maximum: Number | None = Field(None, description="Inclusive upper bound under the specified scope.")

    @model_validator(mode="after")
    def bounds(self):
        for value in (self.minimum,self.maximum):
            if value is not None:
                self.valid_value(value)
        if self.minimum is not None and self.maximum is not None and self.minimum>self.maximum:
            raise ValueError("指标下限大于上限")
        return self


class Study(Strict):
    plan: Plan
    runs: list[Run] = Field(min_length=1,max_length=256)


class RangeStudy(Study):
    response: Response


class AnovaStudy(RangeStudy):
    independent: bool = Field(description="Confirmed independent experimental units under each treatment.")


class Comparison(Study):
    criteria: list[Criterion] = Field(min_length=2,max_length=8)

    @model_validator(mode="after")
    def distinct(self):
        if len({c.name.casefold() for c in self.criteria})!=len(self.criteria):
            raise ValueError("请勿重复选择同一指标")
        return self
