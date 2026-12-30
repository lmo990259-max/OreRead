"""Evaluate a fixed synthetic example without accepting paths, gold or private IDs."""
from pathlib import Path
from typing import Any, Literal
import json
from oreread.review import collect
from oreread.score import score
from oreread.server import READ_ONLY

DEMO=Path(__file__).with_name("demo")
LABEL="synthetic-products-v1"


def public_benchmark():
    data=collect(DEMO/"OreRead-demo.pdf")
    gold=json.loads((DEMO/"demo-gold.json").read_text("utf8"))
    result=score(data,gold)
    fields=("metric","evaluated_tables","expected","predicted","hits","extra","precision","recall","f1")
    return {**{k:result[k] for k in fields}, "dataset":LABEL, "synthetic":True,
            "review_required":True,"training_allowed":False}


def register(app):
    @app.tool(annotations=READ_ONLY)
    def bench_validate(dataset: Literal["synthetic-products-v1"]="synthetic-products-v1") -> dict[str,Any]:
        """Validate only the bundled synthetic fixture and versioned reference. No file argument."""
        report=public_benchmark()
        return dict(dataset=dataset,valid=True,metric=report["metric"],synthetic=True,
                    training_allowed=False,review_required=True)

    @app.tool(annotations=READ_ONLY)
    def bench_report(dataset: Literal["synthetic-products-v1"]="synthetic-products-v1") -> dict[str,Any]:
        """Re-run the fixed synthetic example. Aggregate scores only, no external files."""
        return public_benchmark()
