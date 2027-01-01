"""Optional, read-only electrochemical review tools for the shared OreMind server."""
from typing import Any

from mcp.types import ToolAnnotations

from .analysis import calculate
from .models import ImageReview, Nyquist, Sweep, TimeTrace

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                            idempotentHint=True, openWorldHint=False)


def review_image(root, data):
    """Recompute authorized clicks. Do not accept replacement coordinates, units or source."""
    from orevision.core import evaluate

    request = ImageReview.model_validate(data)
    f = request.frame
    original = evaluate("calibrated_points", f, root)
    provenance = original["provenance.json"]
    if provenance["sha256"] != request.sha256:
        raise ValueError("图像摘要与原估读记录不同，请重新核对原图与标定。")
    points = original["result"]["points"]
    options = request.analysis.model_dump(exclude={"kind"})
    kind = request.analysis.kind
    if kind == "sweep":
        options["reference"] = f.reference
    tool = {"sweep":"electro_sweep", "time":"electro_charge", "nyquist":"electro_nyquist"}[kind]
    projected = dict(source=f.source, x_unit=f.x.unit, y_unit=f.y.unit,
                     points=[[p["x"], p["y"]] for p in points], **options)
    result = calculate(tool, projected)
    result["tool"] = "electro_review_points"
    result["analysis_tool"] = tool
    result["provenance.json"]["vision"] = dict(provenance, points=points)
    result["warnings"].extend(original["warnings"])
    result["warnings"].append("按人工选点顺序估读。像素区间未传播到计算结果，请核实标定、点序和曲线归属。")
    return result


def register(app, image_root=None):
    @app.tool(annotations=READ_ONLY)
    def electro_sweep(data: Sweep) -> dict[str, Any]:
        """Review one ordered CV reversal or an LSV branch. Report strict interior extrema only.
        Preserve the reference and current units. Do not infer redox peaks or mechanisms."""
        return calculate("electro_sweep", data)

    @app.tool(annotations=READ_ONLY)
    def electro_charge(data: TimeTrace) -> dict[str, Any]:
        """Integrate continuous current vs time in order. Split signed charge at zero crossings.
        Withhold total charge for density without sourced area. No gap filling or efficiency claim."""
        return calculate("electro_charge", data)

    @app.tool(annotations=READ_ONLY)
    def electro_nyquist(data: Nyquist) -> dict[str, Any]:
        """Check signed Nyquist coordinates and compute impedance modulus and phase.
        Supply measured frequencies only. Never infer frequency or fit an equivalent circuit."""
        return calculate("electro_nyquist", data)

    if image_root is not None:
        @app.tool(annotations=READ_ONLY)
        def electro_review_points(data: ImageReview) -> dict[str, Any]:
            """Re-read one authorized image using its original digest and calibrated_points input.
            Review the ordered clicks as sweep, time or nyquist. Keep the same calibration and clicks."""
            return review_image(image_root, data)
