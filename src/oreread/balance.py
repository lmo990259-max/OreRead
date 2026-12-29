"""OreRead. Check a single group of mutually exclusive dry products offline."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import json
import sys

FIELDS = "test stage element unit feed_grade product yield_pct grade recovery_pct".split()
TOL = Decimal("0.10")  # percentage points, a review flag only


def number(value, maximum):
    try:
        v = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"无效数值 {value!r}") from None
    if not v.is_finite() or not 0 <= v <= maximum or (v and v.adjusted() < -30):
        raise ValueError(f"超出核算范围 {value!r}")
    return v


def fmt(v):
    return None if v is None else format(v, ".4f")


def check(stream):
    rows = csv.DictReader(stream, strict=True)
    if rows.fieldnames != FIELDS:
        raise ValueError("请使用 examples/copper.csv 的表头和列顺序")
    scope, names, results, flags = None, set(), [], []
    total = calculated = reported = weighted = Decimal(0)
    for line, row in enumerate(rows, 2):
        if None in row or None in row.values():
            raise ValueError(f"第 {line} 行列数不符")
        test, stage, element, unit, feed, product, y, grade, rec = (
            row[k].strip() for k in FIELDS
        )
        if not all((test, stage, element, product)) or unit not in ("%", "g/t"):
            raise ValueError(f"第 {line} 行缺少分组、产品或不支持单位")
        maximum = 100 if unit == "%" else 1_000_000
        f = number(feed, maximum)
        group = (test, stage, element, unit, f)
        if not f or (scope is not None and scope != group):
            raise ValueError("给矿品位须大于零，且每个 CSV 只允许一组试验、阶段、组分、单位和给矿品位")
        scope = group
        key = "".join(product.casefold().split())
        if key in names or key in {"给矿", "原矿", "合计", "小计", "总计", "feed", "total", "subtotal"}:
            raise ValueError(f"非独立产品或重复名称 {product}")
        names.add(key)
        y, grade = number(y, 100), number(grade, maximum)
        r = number(rec, 100) if rec else None
        value = y * grade / f
        total += y
        weighted += y * grade / 100
        calculated += value
        if r is None:
            reported = None
            flags.append(f"{product} 缺原文回收率")
        else:
            if reported is not None:
                reported += r
            if abs(r - value) > TOL:
                flags.append(f"{product} 原文与反算回收率不符")
        results.append(dict(product=product, reported_pct=fmt(r), calculated_pct=fmt(value)))
    if len(results) < 2:
        raise ValueError("至少需要两项互斥的完整产品")
    for label, value in (("产率", total), ("反算回收率", calculated), ("原文回收率", reported)):
        if value is not None and abs(value - 100) > TOL:
            flags.append(f"{label}合计偏离 100%")
    return dict(test=test, stage=stage, element=element, unit=unit, feed_grade=fmt(f),
                weighted_feed_grade=fmt(weighted), yield_sum_pct=fmt(total),
                calculated_sum_pct=fmt(calculated), reported_sum_pct=fmt(reported),
                products=results, warnings=flags, review_required=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", help="UTF-8 CSV, one test and one component")
    args = parser.parse_args()
    try:
        with open(args.csv, encoding="utf-8-sig", newline="") as stream:
            result = check(stream)
    except (OSError, csv.Error, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result["warnings"]))


if __name__ == "__main__":
    sys.exit(main())
