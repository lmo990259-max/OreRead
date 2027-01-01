"""Strict, single-run circuit contracts. External endpoints must be explicit nulls."""
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, StringConstraints, model_validator
from orecalc.models import Strict, Text
from orecalc.audit import UNITS

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
def unique_keys(value):
    if isinstance(value, dict):
        keys = {k.strip().casefold() for k in value if isinstance(k, str)}
        if len(keys) != len(value):
            raise ValueError("字段名称重复或不是文字，请核对空格与大小写")
    return value


Grade = Annotated[float, Field(ge=0, le=1e6)]
NoDuplicates = BeforeValidator(unique_keys)
Pct = Annotated[float, Field(ge=0, le=100)]
GradeUnit = Literal["%", "g/t", "mg/kg"]


class Edge(Strict):
    id: Name
    role: Literal["feed", "transfer", "product", "recycle"]
    origin: Name | None = Field(description="Sending stage, null only for fresh feed.")
    target: Name | None = Field(description="Receiving stage, null only for an external product.")
    source: Text = Field(description="Run log or original table location for this stream.")
    run: Name | None = None


class Stream(Edge):
    mass: float = Field(ge=1e-12, le=1e12, description="Positive dry mass or rate in the circuit mass unit.")
    grades: Annotated[dict[Name, Grade | None], NoDuplicates] = Field(min_length=1, max_length=8,
        description="One key per component. Explicit null for an unavailable assay.")


class Route(Edge):
    mass_pct: float = Field(gt=0, le=100, description="Share of this stage's incoming dry solids, in percent.")
    distribution_pct: Annotated[dict[Name, Pct], NoDuplicates] = Field(min_length=1, max_length=8,
        description="Share of each incoming component sent along this outlet, in percent.")


class Circuit(Strict):
    run: Name
    stages: list[Name] = Field(min_length=1, max_length=32)
    mass_unit: Literal["t/h", "kg/h", "t", "kg", "g"] = Field(
        description="One dry rate or dry mass over one common time window for every stream.")
    grade_units: Annotated[dict[Name, GradeUnit], NoDuplicates] = Field(min_length=1, max_length=8)
    dry_basis: bool
    steady_state: bool
    complete: bool = Field(description="All mutually exclusive external and internal streams, no totals.")
    tolerance_pp: float = Field(default=0.5, ge=0, le=10, description="Closure screening tolerance in percentage points.")

    @model_validator(mode="after")
    def consistent(self):
        for names in (self.stages, self.grade_units):
            if len({k.casefold() for k in names}) != len(names):
                raise ValueError("作业或组分标识重复")
        return self

    def check(self, edges):
        if len({s.id.casefold() for s in edges}) != len(edges):
            raise ValueError("物流标识重复，请检查是否把同一物流重复录入")
        forward = {stage:set() for stage in self.stages}
        starts, ends = set(), set()
        for s in edges:
            if s.run is not None and s.run != self.run:
                raise ValueError(f"{s.id} 与本次试验编号不符")
            if s.origin not in (None, *self.stages) or s.target not in (None, *self.stages):
                raise ValueError(f"{s.id} 使用未声明的作业")
            if (s.origin is None) != (s.role == "feed") or (s.target is None) != (s.role == "product"):
                raise ValueError(f"{s.id} 的进出端点与物流类型不一致")
            if s.role == "feed":
                starts.add(s.target)
            elif s.role == "product":
                ends.add(s.origin)
            elif s.role == "transfer":
                forward[s.origin].add(s.target)
            if isinstance(s, Stream):
                if s.grades.keys() != self.grade_units.keys():
                    raise ValueError(f"{s.id} 缺少组分或存在其他组分。未知品位请用 null")
                for k, value in s.grades.items():
                    if value and value < 1e-24:
                        raise ValueError(f"{s.id} 的 {k} 品位小于可用计算范围，请核实数量级")
                    if value is not None and value*UNITS["grade_pct"][self.grade_units[k]] > 100:
                        raise ValueError(f"{s.id} 的 {k} 品位超过 100%")
            elif s.distribution_pct.keys() != self.grade_units.keys():
                raise ValueError(f"{s.id} 各组分分配比例必须逐项提供")

        def visit(node, graph):
            seen, pending = set(), list(graph[node])
            while pending:
                nxt = pending.pop()
                if nxt not in seen:
                    seen.add(nxt)
                    pending.extend(graph[nxt])
            return seen

        downstream = {k:visit(k,forward) for k in self.stages}
        if any(k in downstream[k] for k in self.stages):
            raise ValueError("正向物流形成闭环，请明确标出每条返回物流")
        if any(k not in starts and not any(k in downstream[f] for f in starts) for k in self.stages):
            raise ValueError("存在无法从新给矿沿正向物流到达的作业")
        for s in edges:
            if s.role == "recycle":
                if s.origin != s.target and s.origin not in downstream[s.target]:
                    raise ValueError(f"{s.id} 不构成返回上游作业的循环")
        # A stage may return its entire output to another stage with a final exit.
        for s in edges:
            if s.role == "recycle":
                forward[s.origin].add(s.target)
        if any(k not in ends and not (visit(k, forward) & ends) for k in self.stages):
            raise ValueError("存在无最终出口的物流回路")
        # Separate plants may close in aggregate while hiding individual discrepancies.
        undirected = {k:set(v) for k,v in forward.items()}
        for origin, targets in forward.items():
            for target in targets:
                undirected[target].add(origin)
        first = self.stages[0]
        if visit(first,undirected) | {first} != set(self.stages):
            raise ValueError("请分别提交互不相连的流程，不能合并给矿和回收率")


class Measured(Circuit):
    streams: list[Stream] = Field(min_length=2, max_length=100)

    @model_validator(mode="after")
    def topology(self):
        self.check(self.streams)
        return self


class Prediction(Circuit):
    feeds: list[Stream] = Field(min_length=1, max_length=20)
    routes: list[Route] = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def topology(self):
        if any(s.role != "feed" for s in self.feeds) or any(s.role == "feed" for s in self.routes):
            raise ValueError("feeds 只能包含新给矿，routes 只能包含作业输出")
        self.check(self.feeds + self.routes)
        return self


class Link(Strict):
    stream: Name
    record: Text = Field(description="Exact product record ID from review_evidence.")
    product: Text = Field(description="Exact printed product name for this stream.")


class Comparison(Strict):
    circuit: Measured
    file: Text
    page: int = Field(ge=1, le=400)
    sha256: str = Field(pattern="^[a-f0-9]{64}$")
    include_previous_header: bool = False
    analyte: Name
    stage: Name | None = Field(description="Null for whole circuit, otherwise one named operation.")
    boundary_source: Text = Field(description="Evidence that this run and boundary correspond to the selected table.")
    conditions: Annotated[dict[Name, Text], NoDuplicates] = Field(min_length=1, max_length=20,
        description="Exact table conditions, omitting the condition. prefix.")
    links: list[Link] = Field(min_length=1, max_length=30)
