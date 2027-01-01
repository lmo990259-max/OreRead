"""OreFlow. Numeric tools do not read files. The PDF bridge needs read and calc."""
from typing import Any

from mcp.types import ToolAnnotations

from .balance import balance
from .evidence import verify_pdf
from .models import Comparison, Measured, Prediction
from .solver import solve

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                            idempotentHint=True, openWorldHint=False)


def register(app, pdf_root=None):
    @app.tool(annotations=READ_ONLY)
    def flow_balance(data: Measured) -> dict[str, Any]:
        """Audit one steady dry circuit by stage and across the whole plant.
        Count each transfer or recycle once, never as a final product. Supply explicit endpoints,
        a common mass unit and grades for each component. Use null for unknown grades."""
        return balance(data)

    @app.tool(annotations=READ_ONLY)
    def flow_solve(data: Prediction) -> dict[str, Any]:
        """Predict steady-state streams from fresh feeds and explicit stage outlet splits.
        Dry mass and each component must separately distribute to 100% per stage.
        Do not infer splits or present a model result as a measured observation."""
        return solve(data)

    if pdf_root is not None:
        @app.tool(annotations=READ_ONLY)
        def flow_verify_pdf(data: Comparison) -> dict[str, Any]:
            """Re-read explicitly mapped review_evidence records in one authorized PDF table.
            Compare the supplied circuit outlets with matching printed products and conditions.
            Stage null means external products only. Always check unspecified recovery bases."""
            return verify_pdf(pdf_root,data)
