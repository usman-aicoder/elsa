"""Write the OpenAPI schema for the frontend's type generator: python -m app.export_openapi"""

import json

from app.config import BACKEND_DIR
from app.main import app

if __name__ == "__main__":
    out = BACKEND_DIR / "openapi.json"
    out.write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out}")
