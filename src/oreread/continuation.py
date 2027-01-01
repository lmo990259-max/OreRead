"""Reuse only a verified header on the next sheet of a numbered product grid."""
import re

from .extraction import analyze, clean, heading, resolve, SKIP
from .grids import tables

NUMBER = r"S?[0-9]+(?:[-.][0-9]+)*[a-z]?"
CONTINUED = re.compile(
    rf"(?:续表\s*({NUMBER})|表\s*({NUMBER})\s*\(续(?:表)?\)|"
    rf"tab(?:le)?\.?\s*({NUMBER})\s*[.:,-]?\s*"
    r"(?:\(\s*(?:continued|cont\.?)\s*\)|continued|cont\.?))[.。]?", re.I
)
PRODUCT_NAME = re.compile(
    r"(?:.*\b(?:concentrate|tailings?|middlings?|concentrates)|.*(?:精矿|中矿|尾矿))", re.I
)


def continuation_number(caption):
    match = CONTINUED.fullmatch(clean(caption))
    return next((n for n in match.groups() if n), None) if match else None


def compatible_grid(old, new):
    # Odd/even margins can differ. Compare all column edges at physical scale.
    left = old.get("column_edges", [])
    right = new.get("column_edges", [])
    if len(left) != len(right) or not 5 <= len(left) <= 33:
        return False
    return all(abs((a-left[0]) - (b-right[0])) <= 2.5 for a, b in zip(left,right))


def previous_header(prev, current, target, number):
    """One page of lookback at most. Never copy data, merged cells or experiment IDs."""
    if prev is None or prev.page_number + 1 != current.page_number:
        return
    if target["bbox"][1] > current.bbox[1] + current.height * .34:
        return
    candidates = tables(prev)
    if not candidates or len(candidates) > 8:
        return
    prior = candidates[-1]
    if (prior["method"] != "grid" or prior.get("printed_table") != number or
            sum(t.get("printed_table") == number for t in candidates) != 1 or
            prior["bbox"][3] < prev.bbox[1] + prev.height * .66 or
            not compatible_grid(prior, target)):
        return
    rows = prior["rows"]
    layout, depth = resolve(rows, 0)
    if not layout or layout.mass is None or layout.cautions:
        return
    source = analyze(rows, prior.get("spans", ()))
    if len(source["headers"]) != 1 or not source["experiments"]:
        return
    if any(heading(r) for r in rows[depth:]):
        return
    products = {v["product"].casefold() for v in source["experiments"]}
    for row in target["rows"]:
        if len(row) != len(layout.headers):
            return
        label = clean(row[layout.product])
        if not (label.casefold() in products or SKIP.fullmatch(label) or PRODUCT_NAME.fullmatch(label)):
            return
    return dict(page=prev.page_number, table=len(candidates), printed_table=number,
                row=1, depth=depth, rows=rows[:depth], bbox=prior["bbox"])


def attach_header(page, found, previous, warnings):
    if not found or found[0]["method"] != "grid":
        return
    target = found[0]
    number = continuation_number(target.get("caption"))
    if (not number or target.get("printed_table") != number or
            any(heading(row) for row in target["rows"])):
        return
    if previous is None:
        warnings.append("本页为无表头续表，请将上一物理页一并纳入复核。")
        return False
    try:
        source = previous_header(previous, page, target, number)
    except Exception:
        warnings.append("未能核对续表的上一页表头，已保留本页原始分列。")
        return False
    finally:
        previous.close()
    if source is None:
        warnings.append("续表的表号、位置、列界或表头不够明确，未沿用上一页表头。")
        return False
    target["header_source"] = source
    target["source_headers"] = source["rows"]
    warnings.append(f"表 {number} 为续表，仅沿用第 {source['page']} 页的表头。请同时核对两页。")
