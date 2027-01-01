"""Read-only OreData MCP. The separately invoked local CLI owns all journal writes."""
from typing import Any
from mcp.types import ToolAnnotations

from .sources import History, LabInput, PaperInput, Search, Selection, encoded, lab_rows, paper_rows, quality
from .store import Store

READ_ONLY = ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False)


def response(result):
    if len(encoded(result).encode()) > 360000:
        raise ValueError("响应过长，请缩小选择范围，或使用本机命令检查完整结果")
    if "candidates" in result:
        result["quality"] = quality(result["candidates"])
    return dict(result,review_required=True,training_allowed=False)


def register(app,store_root,paper_root=None,lab=False):
    store = Store(store_root)
    store.check()

    @app.tool(annotations=READ_ONLY)
    def data_list(data: Search) -> dict[str, Any]:
        """List current record IDs in one explicitly selected local source, paper or lab.
        Filter missing conditions, unknown bases or technical means. Counts cover all matching revisions.
        Pending records are unverified. Do not combine source types or send data for training."""
        return response(store.find(**data.model_dump()))

    @app.tool(annotations=READ_ONLY)
    def data_history(data: History) -> dict[str, Any]:
        """Read up to five revisions of one record, newest first. No reviewer names or private decision notes."""
        return response(store.history(data.origin,data.id,data.offset))

    @app.tool(annotations=READ_ONLY)
    def data_export(data: Selection) -> dict[str, Any]:
        """Return JSON for the exact, currently approved revisions of one source. No file or training writes.
        Stale, pending, rejected or revoked entries block the entire request."""
        return response(store.export(data.origin,data.selection))

    if paper_root is not None:
        @app.tool(annotations=READ_ONLY)
        def data_from_pdf(data: PaperInput) -> dict[str, Any]:
            """Preview candidate records by re-reading named review_evidence IDs and the authorized PDF digest.
            Preserve printed grades, bounds and the source page. Nothing is saved or approved."""
            return response(dict(origin="paper",candidates=paper_rows(paper_root,data)))

    if lab:
        @app.tool(annotations=READ_ONLY)
        def data_from_lab(data: LabInput) -> dict[str, Any]:
            """Preview selected metrics from one complete OreLab study. Average technical readings per unit.
            Keep the raw observations and settings. Nothing is saved or approved."""
            return response(dict(origin="lab",candidates=lab_rows(data)))
