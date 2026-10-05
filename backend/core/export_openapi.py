"""Writes openapi.json so the frontend generates its types: uv run python -m core.export_openapi"""

import json
from pathlib import Path

from core.app import app

DESTINATION = Path(__file__).resolve().parents[1] / "openapi.json"

if __name__ == "__main__":
    DESTINATION.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OpenAPI escrito en {DESTINATION}")
