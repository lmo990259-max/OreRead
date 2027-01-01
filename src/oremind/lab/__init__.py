"""Optional OreLab tools for one balanced experiment. No storage or file access."""
from typing import Any

from mcp.types import ToolAnnotations

from .design import design
from .models import Plan, RangeStudy, AnovaStudy, Comparison
from .statistics import ranges, anova, compare

TOOLS = {
    "lab_design": (Plan,design),
    "lab_range": (RangeStudy,ranges),
    "lab_anova": (AnovaStudy,anova),
    "lab_compare": (Comparison,compare),
}

READ_ONLY = ToolAnnotations(readOnlyHint=True,destructiveHint=False,
                            idempotentHint=True,openWorldHint=False)


def calculate(tool,data):
    model, fn = TOOLS[tool]
    return fn(model.model_validate(data))


def register(app):
    @app.tool(annotations=READ_ONLY)
    def lab_design(data: Plan) -> dict[str, Any]:
        """Propose a randomized single-factor, L4, L8 or L9 plan using explicit levels.
        Stable IDs identify treatment and independent replicate. Keep the order and fixed controls."""
        return design(data)

    @app.tool(annotations=READ_ONLY)
    def lab_range(data: RangeStudy) -> dict[str, Any]:
        """Check a complete plan, summarize level means and rank main-effect ranges with ties.
        Match actual settings by run ID. Never infer significance or an untested optimum."""
        return ranges(data)

    @app.tool(annotations=READ_ONLY)
    def lab_anova(data: AnovaStudy) -> dict[str, Any]:
        """Decompose one balanced experiment by main effects. Technical readings are averaged.
        F tests need independent replication and positive pure error. Check model assumptions."""
        return anova(data)

    @app.tool(annotations=READ_ONLY)
    def lab_compare(data: Comparison) -> dict[str, Any]:
        """Filter by treatment mean or each run mean, then compare treatment means by Pareto dominance.
        Preserve ties and trade-offs. No implicit weights or untested combinations."""
        return compare(data)
