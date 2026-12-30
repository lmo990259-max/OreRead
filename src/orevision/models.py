"""Explicit axis direction, geometric calibration and source declarations."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Pixel = Annotated[int, Field(ge=0, le=12000)]
Coord = Annotated[list[Pixel], Field(min_length=2, max_length=2)]
Pair = Annotated[list[Coord], Field(min_length=2, max_length=2)]
Num = Annotated[float, Field(ge=-1e30, le=1e30)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Source(Model):
    file: Text = Field(description="授权目录内的 PNG 或 JPEG 文件名")
    source: Text = Field(description="论文图号、样品、曲线名及工况，或原始实验记录位置")


class Axis(Model):
    start: Num = Field(description="横轴左端值或纵轴底端值")
    end: Num = Field(description="横轴右端值或纵轴顶端值")
    unit: Text
    log: bool = False

    @model_validator(mode="after")
    def validate_range(self):
        if self.start == self.end or (self.log and min(self.start, self.end) < 1e-30):
            raise ValueError("坐标轴需有跨度，对数轴两端须为正")
        return self


class Frame(Source):
    left: Pixel
    right: Pixel
    top: Pixel
    bottom: Pixel
    x: Axis
    y: Axis
    reference: Text | None = Field(None, description="若有电位轴，填写参比电极及介质")

    @model_validator(mode="after")
    def validate_frame(self):
        if self.right - self.left < 5 or self.bottom - self.top < 5:
            raise ValueError("标定矩形过小或方向颠倒")
        return self


class Points(Frame):
    points: list[Coord] = Field(min_length=1, max_length=300)


class Trace(Frame):
    color: str = Field(pattern=r"^#[a-fA-F0-9]{6}$", description="曲线颜色 #RRGGBB")
    tolerance: int = Field(30, ge=0, le=100)
    samples: int = Field(51, ge=2, le=300)
    max_thickness: int = Field(14, ge=1, le=80)


class Nyquist(Trace):
    ordinate: Literal["Im", "-Im"] = Field(description="请按原图填写纵轴的符号")


class Peaks(Trace):
    min_prominence: float = Field(gt=0, le=1e20, description="两侧局部落差下限，原图强度单位")
    window_px: int = Field(20, ge=2, le=200)


class Scale(Source):
    scale: Pair = Field(description="原图标尺两端像素坐标")
    length: float = Field(gt=0, le=1e12, description="标尺标注长度")
    unit: Literal["nm", "um", "μm", "µm", "mm"]
    segments: list[Pair] = Field(min_length=1, max_length=100)
