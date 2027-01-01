"""Join exactly the selected page-local evidence to a user-sourced feed assay."""
import re
from pathlib import Path

from pydantic import Field
from orecalc.models import Strict, Text, Quantity
from orecalc.engine import calculate
from oreread.documents import Library
from oreread.review import page_records
from oreread.server import review


class Selection(Strict):
    file: Text = Field(description="Authorized PDF filename, identical to review_evidence")
    page: int = Field(ge=1, le=400, description="Physical page number starting at 1")
    include_previous_header: bool = Field(default=False, description=(
        "Allow the preceding page's verified grid header for a numbered continuation. "
        "Use the same scope as review_evidence."))
    record_ids: list[Text] = Field(min_length=1, max_length=30,
                                   description="Explicit product IDs from review_evidence, same page/table/test only")
    analyte: Text = Field(description="Exact element or component label")
    stage: Text = Field(description="User-confirmed feed boundary for this operation")
    feed_grade: Quantity = Field(description="Separate feed grade with value, unit and original source")
    complete: bool = Field(description="True only if all mutually exclusive final products have been selected")


def number(text):
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{1,18}(?:\.[0-9]{1,24})?", text):
        raise ValueError("无法将限定值、区间或缺值当作精确单值")
    return float(text)


def link_products(req: Selection, page: dict, digest: str):
    if not req.feed_grade.source:
        raise ValueError("请给出给矿品位的独立出处")
    if len(set(req.record_ids)) != len(req.record_ids):
        raise ValueError("所选记录重复")
    if req.complete and len(req.record_ids)<2:
        raise ValueError("单个产品不可作为完整闭合核算")
    by_id = {row["id"]: row for row in page["records"]}
    products, traces, flags = [], {}, {}
    group = None
    seen_rows = set()
    prefix = f"{digest[:16]}-p{req.page:04d}-"
    for rid in req.record_ids:
        row = by_id.get(rid)
        if not rid.startswith(prefix) or not row or row["page"] != req.page or row["kind"] != "product":
            raise ValueError("记录未找到、文档或页码已变化，或该行不是完整产品行")
        v, units = row["values"], row["units"]
        loc = page["provenance"][rid]
        fields = page["confidence"][rid]
        if v["element"] != req.analyte or units["grade"] not in {"%","g/t","mg/kg"}:
            raise ValueError("目标组分或品位单位不匹配")
        if units.get("yield_pct") != "%" or units.get("recovery_pct") != "%":
            raise ValueError("产率、回收率单位须为 %")
        if not loc.get("table") or not loc.get("row") or loc["row"] in seen_rows:
            raise ValueError("产品重复或表格定位不明确")
        seen_rows.add(loc["row"])
        conditions = {k:v[k] for k in v if k.startswith("condition.")}
        if not conditions or not all(conditions.values()):
            raise ValueError("试验条件不明确，禁止自动关联")
        identity = (loc["table"],loc.get("header",{}).get("row"),conditions,v["basis"])
        if group is not None and group != identity:
            raise ValueError("选择了不同表格、表头、试验组或回收率口径")
        group = identity
        if v["product"].strip().casefold() in {"给矿","原矿","合计","总计","小计","feed","total","subtotal"}:
            raise ValueError("给矿或合计行不能作为产品")
        if any(fields["fields"].get(k) in {"missing","low"} for k in ("product","grade","yield_pct","recovery_pct")):
            raise ValueError("有低置信度或缺失的产品字段，请先复查原文")
        def quantity(key):
            return dict(value=number(v[key]),unit=units[key],
                        source=f"{rid} / table {loc['table']} / row {loc['row']} / {key}")
        products.append(dict(name=v["product"],yield_pct=quantity("yield_pct"),
                             grade=quantity("grade"),reported=quantity("recovery_pct")))
        traces[rid] = dict(locator=loc,values=v,units=units)
        flags[rid] = fields

    run = f"{digest[:16]} / page {req.page} / table {group[0]}"
    result = calculate("metal_balance",dict(run=run,stage=req.stage,analyte=req.analyte,
                        feed_grade=req.feed_grade.model_dump(),products=products,complete=req.complete))
    result["tool"] = "verify_pdf_balance"
    result["provenance.json"]["pdf"] = dict(file=req.file,sha256=digest,page=req.page,
                                             ids=req.record_ids,records=traces)
    result["confidence.json"]["pdf"] = flags
    warning = "计算以给定给矿品位及选定产品为前提，需核实作业边界、互斥性及是否包含全部产品。"
    if group[-1] == "unspecified":
        warning += " 原文未明确回收率基准，仅作条件复算。"
    result["status"] = "review"
    result["warnings"].append(warning)
    result["extraction_log.md"] += "\n- " + warning
    return review(result)


def verify(directory: Path, req: Selection):
    data = Library(directory).read(req.file, req.page, 1, "evidence",
                                   include_previous_header=req.include_previous_header)
    page = page_records(data["pages"][0],data["sha256"])
    return link_products(req,page,data["sha256"])
