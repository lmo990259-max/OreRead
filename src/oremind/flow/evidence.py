"""Compare mapped outputs with one authorized PDF table from the same trial."""
from orecalc.audit import UNITS

from .balance import balance, report
from .models import Comparison


def verify_pdf(root, data):
    from ..bridge import Selection, number, verify

    req = Comparison.model_validate(data)
    d, k = req.circuit, req.analyte
    if k not in d.grade_units or (req.stage is not None and req.stage not in d.stages):
        raise ValueError("组分或作业不在指定流程内")
    tool = "flow_verify_pdf"
    check = balance(d)
    notes = list(check["warnings"])
    if not check["result"]:
        return report(tool,req,{},notes,True)
    r = check["result"]
    boundary = r["overall"] if req.stage is None else r["stages"][req.stage]
    names = [link.stream for link in req.links]
    if len(set(names)) != len(names) or not set(names).issubset(boundary["outputs"]):
        raise ValueError("只能对照当前边界内不重复的出口物流")
    incoming = boundary["components"][k]["input"]
    if not incoming or any(boundary["outputs"][n]["recovery_pct"][k] is None for n in names):
        return report(tool,req,{},notes+["指定边界的组分给矿量或出口品位不足。"],True)

    # Reuse the PDF bridge for ID, table, condition, confidence and unit checks.
    unit = d.grade_units[k]
    feed = boundary["feed_grades"][k]
    selection = Selection(file=req.file, page=req.page, include_previous_header=req.include_previous_header,
                          record_ids=[link.record for link in req.links], analyte=k,
                          stage=req.stage or "whole circuit", complete=False,
                          feed_grade=dict(value=feed,unit=unit,source=req.boundary_source))
    checked = verify(root,selection)
    pdf = checked["provenance.json"]["pdf"]
    if pdf["sha256"] != req.sha256:
        raise ValueError("论文摘要与原记录不一致，请重新核对原文")
    expected = "stage" if req.stage is not None else "overall"
    rows = {}
    assays = {s.id:s.grades[k] for s in d.streams}
    for link, calc in zip(req.links,checked["result"]["products"],strict=True):
        record = pdf["records"][link.record]
        v = record["values"]
        conditions = {key.removeprefix("condition."):value for key,value in v.items()
                      if key.startswith("condition.")}
        if conditions != req.conditions or v["product"] != link.product:
            raise ValueError("所选论文试验条件或产品名与声明不一致")
        if v["basis"] not in ("unspecified",expected):
            raise ValueError("原报回收率与指定的作业或全流程口径冲突")
        if v["basis"] == "unspecified" and not rows:
            notes.append("论文未明示回收率口径，仅按声明的边界试算，不能认定可比。")
        out = boundary["outputs"][link.stream]
        value = out["recovery_pct"][k]
        published = number(v["recovery_pct"])
        grade_unit = record["units"]["grade"]
        printed_grade = number(v["grade"])
        converted = printed_grade*UNITS["grade_pct"][grade_unit]/UNITS["grade_pct"][unit]
        yield_diff = out["yield_pct"]-number(v["yield_pct"])
        if abs(yield_diff)>d.tolerance_pp+1e-10:
            notes.append(f"{link.stream} 的产率与原表差异超过阈值。")
        rows[link.stream] = dict(record=link.record, product=v["product"],
            reported_grade=printed_grade, reported_grade_unit=grade_unit,
            reported_grade_in_circuit_unit=converted, circuit_grade=assays[link.stream],
            grade_difference=assays[link.stream]-converted, yield_difference_pp=yield_diff,
            reported_basis=v["basis"], reported_recovery_pct=published,
            circuit_recovery_pct=value, recovery_difference_pp=value-published,
            reported_yield_pct=number(v["yield_pct"]), circuit_yield_pct=out["yield_pct"],
            pdf_recalculated_recovery_pct=calc["recovery_pct"])
        if abs(value-published)>d.tolerance_pp+1e-10:
            notes.append(f"{link.stream} 的流程回收率与原报值差异超过阈值。")
        if abs(calc["recovery_pct"]-published)>d.tolerance_pp+1e-10:
            notes.append(f"{link.stream} 按流程给矿品位复算原表时差异超过阈值。")
    notes.append("试验与出口映射由用户指定。请核对条件、范围、舍入及给矿依据，结果不改写原表。")
    result = report(tool,req,dict(comparison=rows,feed_grade=feed,grade_unit=unit,
                                  boundary=expected,stage=req.stage,circuit_balanced=r["balanced"]),
                    notes,check["status"]=="insufficient")
    result["provenance.json"]["pdf"] = pdf
    return result
