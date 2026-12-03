"""Export the versioned contracts: the cassette JSON Schema and the live OpenAPI document.

Run from the project root:  PYTHONPATH=backend python eval/export_contracts.py
A unit test fails when the checked-in files drift from the Python models.
"""

import json
from pathlib import Path

from app.contracts import cassette_json_schema
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    (ROOT / "fixtures" / "schema").mkdir(parents=True, exist_ok=True)
    (ROOT / "fixtures" / "schema" / "cassette.v1.schema.json").write_text(
        json.dumps(cassette_json_schema(), indent=2) + "\n", encoding="utf-8"
    )
    (ROOT / "api").mkdir(exist_ok=True)
    (ROOT / "api" / "openapi.json").write_text(
        json.dumps(create_app().openapi(), indent=2) + "\n", encoding="utf-8"
    )
    print("wrote fixtures/schema/cassette.v1.schema.json and api/openapi.json")
