"""Adapt directly re-read paper records and validated lab runs to a shared review shape."""
import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator
from orecalc.models import Strict, Text
from orecalc.audit import UNITS
from ..lab.models import Study, Response
from ..lab.design import observations

Origin = Literal["paper","lab"]
State = Literal["pending","approved","rejected","revoked"]
Digest = Annotated[str,StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Revision = Annotated[int,Field(ge=1)]


class PaperInput(Strict):
    file: Text
    page: int = Field(ge=1,le=400)
    sha256: Digest
    record_ids: list[Text] = Field(min_length=1,max_length=30,
        description="Exact product record IDs from review_evidence on this physical page.")
    include_previous_header: bool = False


class LabInput(Study):
    responses: list[Response] = Field(min_length=1,max_length=8)

    @model_validator(mode="after")
    def names(self):
        if len({m.name.casefold() for m in self.responses})!=len(self.responses):
            raise ValueError("指标名称重复")
        return self


class Search(Strict):
    issue: Literal["missing_condition","unknown_basis","both","with_gap","technical_mean"] | None = None
    origin: Origin
    state: State | None = None
    term: str = Field("",max_length=100)
    limit: int = Field(20,ge=1,le=50)
    offset: int = Field(0,ge=0)


class History(Strict):
    origin: Origin
    id: Digest
    offset: int = Field(0,ge=0)


class Selection(Strict):
    origin: Origin
    selection: dict[Digest,Revision] = Field(min_length=1,max_length=20,
        description="Explicit record IDs mapped to exact approved revision numbers.")


def encoded(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def fingerprint(data):
    return hashlib.sha256(encoded(data).encode()).hexdigest()


def measure(kind, unit, raw, value):
    out = dict(kind=kind,unit=unit,raw=raw,value=value)
    if kind == "grade":
        out["grade_pct"] = value * UNITS["grade_pct"][unit]
    return out


def candidate(origin, key, locator, conditions, units, measurements, flags):
    record = dict(schema="oremind.record/1",id=fingerprint([origin,*key]),origin=origin,
                  locator=locator,conditions=conditions,condition_units=units,
                  measurements=measurements,flags=flags,training_allowed=False)
    if len(encoded(record).encode())>60000:
        raise ValueError("单条记录过长，请缩小指标或来源说明范围")
    return record


def paper_rows(root, data):
    from oreread.documents import Library
    from oreread.review import page_records
    from ..bridge import number

    req = PaperInput.model_validate(data)
    if len(set(req.record_ids))!=len(req.record_ids):
        raise ValueError("重复的论文记录编号")
    source = Library(root).read(req.file,req.page,1,"evidence",
                                include_previous_header=req.include_previous_header)
    if source["sha256"] != req.sha256:
        raise ValueError("原文已经变化，请重新检查记录编号")
    page = page_records(source["pages"][0],req.sha256)
    by_id = {item["id"]:item for item in page["records"]}
    result = []
    for rid in req.record_ids:
        item = by_id.get(rid)
        if not item or item["kind"]!="product" or item["page"]!=req.page:
            raise ValueError("仅接收指定页上的完整产品记录")
        where = page["provenance"][rid]
        if not where.get("table") or not where.get("row"):
            raise ValueError("缺少表格或行坐标")
        values = item["values"]
        fields = page["confidence"][rid]
        measures = {}
        for name,kind in (("grade","grade"),("yield_pct","yield"),("recovery_pct","recovery")):
            unit = item["units"][name]
            val = number(values[name])
            Response(name=name,kind=kind,unit=unit,direction="max").valid_value(val)
            measures[name] = measure(kind,unit,values[name],val)
        if values.get("overall_recovery_pct") is not None:
            raw=values["overall_recovery_pct"]
            measures["overall_recovery_pct"]=measure("recovery","%",raw,number(raw))
        conditions = {k[10:]:v for k,v in values.items() if k.startswith("condition.")}
        flags = list(fields.get("flags",[]))
        if not conditions:
            flags.append("no_conditions")
        if values.get("basis")=="unspecified" and "unknown_basis" not in flags:
            flags.append("unknown_basis")
        locator = {k:where.get(k) for k in ("table","row","printed_table","header_page","bbox","quote")}
        locator.update(sha256=req.sha256,page=req.page,record_id=rid,product=values["product"],
                       element=values["element"],basis=values.get("basis"),confidence=fields["fields"])
        if "stage_source" in where:
            locator["stage_source"]=where["stage_source"]
        if "unit_note" in flags:
            locator["unit_note"]=where["fields"]["grade"]["unit_note"]
        if set(flags) & {"unit_note","dual_recovery","header_typo","product_from_header","stage_pairs"}:
            locator["source_headers"]=where["source_headers"]
        condition_units={k[10:]:v for k,v in item["units"].items() if k.startswith("condition.")}
        result.append(candidate("paper",[req.sha256,req.page,rid],locator,conditions,condition_units,measures,flags))
    return result


def lab_rows(data):
    d = LabInput.model_validate(data)
    rows, missing = observations(d,d.responses)
    if missing:
        raise ValueError(" / ".join(missing[:3]))
    raw = {r.id:r for r in d.runs}
    result = []
    plan_id = fingerprint(d.plan.model_dump())
    for row in rows:
        run = raw[row["id"]]
        locator = dict(study=d.plan.study,plan_id=plan_id,run_id=run.id,unit_id=run.unit_id,
                       source=run.source,controls=d.plan.controls,design=d.plan.design,
                       treatment=row["treatment"],replicate=row["replicate"],planned_order=row["order"])
        measures = {m.name:measure(m.kind,m.unit,run.metrics[m.name].readings,float(row["values"][m.name]))
                    for m in d.responses}
        flags = ["technical_mean"] if any(len(m["raw"])>1 for m in measures.values()) else []
        result.append(candidate("lab",[d.plan.study.casefold(),run.id],locator,run.settings,
                                run.factor_units,measures,flags))
    return result


def issues(record):
    if record["origin"]=="lab":
        return {"technical_mean"} if "technical_mean" in record["flags"] else set()
    condition = record["conditions"]
    missing = (not condition or any(v is None or not str(v).strip() for v in condition.values())
               or bool({"missing_condition","no_conditions"} & set(record["flags"])))
    unknown = (record["locator"].get("basis") not in {"stage","overall"}
               or "unknown_basis" in record["flags"])
    result = set()
    if missing:
        result.add("missing_condition")
    if unknown:
        result.add("unknown_basis")
    if missing and unknown:
        result.add("both")
    if missing or unknown:
        result.add("with_gap")
    return result


def quality(records):
    summary = dict(missing_condition=0,unknown_basis=0,both=0,with_gap=0,technical_mean=0)
    for item in records:
        for tag in issues(item):
            summary[tag] += 1
    return summary
