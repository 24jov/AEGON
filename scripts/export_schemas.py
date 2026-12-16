"""Export the public Pydantic contracts as standalone JSON Schemas.

Run from the repository root:
    python scripts/export_schemas.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aegon.main import app  # noqa: E402
from aegon.schemas.alerts import CorrelateAlertsRequest, CorrelateAlertsResponse  # noqa: E402
from aegon.schemas.pr_review import PRReviewRequest, PRReviewResponse  # noqa: E402
from aegon.schemas.triage import (  # noqa: E402
    SarifTriageRequest,
    SarifTriageResponse,
    TriageFindingRequest,
    TriageFindingResponse,
)

SCHEMAS = {
    "pr-review.request.json": PRReviewRequest,
    "pr-review.response.json": PRReviewResponse,
    "triage-finding.request.json": TriageFindingRequest,
    "triage-finding.response.json": TriageFindingResponse,
    "triage-sarif.request.json": SarifTriageRequest,
    "triage-sarif.response.json": SarifTriageResponse,
    "alerts-correlate.request.json": CorrelateAlertsRequest,
    "alerts-correlate.response.json": CorrelateAlertsResponse,
}


def main() -> None:
    out_dir = ROOT / "schemas"
    out_dir.mkdir(parents=True, exist_ok=True)
    for filename, model in SCHEMAS.items():
        schema = model.model_json_schema(mode="validation")
        schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", **schema}
        (out_dir / filename).write_text(
            json.dumps(schema, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"wrote {filename}")
    openapi = app.openapi()
    (out_dir / "openapi.json").write_text(
        json.dumps(openapi, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print("wrote openapi.json")


if __name__ == "__main__":
    main()
