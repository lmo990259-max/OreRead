"""Input contracts for single-curve, ordered electrochemical observations."""
from typing import Annotated, Literal

from pydantic import Field, model_validator

from orevision.models import Model, Points, Text


Number = Annotated[float, Field(ge=-1e15, le=1e15)]
Positive = Annotated[float, Field(gt=0, le=1e15)]
Pair = Annotated[list[Number], Field(min_length=2, max_length=2)]
Current = Literal["A", "mA", "uA", "µA", "μA", "A/cm2", "mA/cm2", "A/cm²", "mA/cm²"]
Impedance = Literal["ohm", "Ω", "kohm", "kΩ", "Ω·cm²", "ohm*cm2"]
Mode = Literal["CV", "LSV"]


class Series(Model):
    source: Text = Field(description="Run, sample and source (figure or instrument export).")
    points: list[Pair] = Field(min_length=2, max_length=2000,
                               description="Ordered [x, y] pairs for one trace. Do not sort or fill gaps.")


class SweepOptions(Model):
    continuous: bool = Field(description="Confirm a single uninterrupted acquisition in sampling order.")


class Sweep(Series, SweepOptions):
    mode: Mode
    reference: Text | None = Field(None, description="Reference electrode and medium as reported. No scale conversion.")
    x_unit: Literal["V", "mV"]
    y_unit: Current


class Area(Model):
    cm2: Positive = Field(description="Area in cm² matching the reported current density basis.")
    source: Text


class TimeOptions(Model):
    continuous: bool = Field(description="Confirm there are no known gaps or removed points inside the trace.")
    max_gap_s: Positive = Field(description="Largest permitted interval in seconds, even for a min or ms axis.")
    area: Area | None = None


class TimeTrace(Series, TimeOptions):
    x_unit: Literal["ms", "s", "min", "h"]
    y_unit: Current

    @model_validator(mode="after")
    def area_only_for_density(self):
        if self.area is not None and "/" not in self.y_unit:
            raise ValueError("电流已经是总量，不能重复乘面积")
        return self


class NyquistOptions(Model):
    ordinate: Literal["Im", "-Im"] = Field(description="Sign printed on the source y-axis.")
    frequency_Hz: list[Positive] | None = Field(None, min_length=2, max_length=2000,
                                                 description="Only measured, point-aligned frequencies in Hz.")


class Nyquist(Series, NyquistOptions):
    x_unit: Impedance
    y_unit: Impedance

    @model_validator(mode="after")
    def validate_pairs(self):
        if self.y_unit != self.x_unit:
            raise ValueError("请核对实部、虚部的单位和面积基准，两轴标注必须相同")
        f = self.frequency_Hz
        if f is not None:
            if len(f) != len(self.points):
                raise ValueError("频率必须与原始点一一对应")
            if not (all(a < b for a, b in zip(f, f[1:])) or all(a > b for a, b in zip(f, f[1:]))):
                raise ValueError("仅处理单次频率严格单调的扫描，不能重排频率")
        return self


class SweepImage(SweepOptions):
    kind: Literal["sweep"]
    mode: Mode


class TimeImage(TimeOptions):
    kind: Literal["time"]


class NyquistImage(NyquistOptions):
    kind: Literal["nyquist"]


class ImageReview(Model):
    sha256: str = Field(pattern="^[0-9a-f]{64}$", description="Expected original image digest from calibrated_points.")
    frame: Points = Field(description="Same calibration and ordered pixel clicks as calibrated_points.")
    analysis: SweepImage | TimeImage | NyquistImage = Field(discriminator="kind")
