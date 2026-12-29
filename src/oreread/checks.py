"""Check a single group of complete, mutually exclusive products."""
import csv
import io
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from .balance import check, FIELDS, TOL

Percent = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False, strict=True)]


class Mass(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    product: str = Field(min_length=1, max_length=120)
    yield_pct: Percent


class Assay(Mass):
    grade: float = Field(ge=0, le=1_000_000, allow_inf_nan=False, strict=True)
    recovery_pct: Percent | None = None


def mass(products):
    if not 2 <= len(products) <= 100:
        raise ValueError("需要 2 至 100 项互斥产品")
    names = {"原矿", "给矿", "合计", "总计", "小计", "total", "feed", "subtotal"}
    total = Decimal(0)
    for row in products:
        key = "".join(row.product.casefold().split())
        if key in names:
            raise ValueError("请排除重复产品、给矿、合计与小计")
        names.add(key)
        total += Decimal(str(row.yield_pct))
    return dict(yield_sum_pct=float(total), difference_pp=float(total - 100),
                tolerance_pp=float(TOL), within_tolerance=abs(total - 100) <= TOL)


def metal(test, stage, element, unit, feed_grade, products):
    mass(products)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
    writer.writerow(FIELDS)
    for p in products:
        writer.writerow([test, stage, element, unit, feed_grade, p.product,
                         p.yield_pct, p.grade, p.recovery_pct])
    stream.seek(0)
    return check(stream)
