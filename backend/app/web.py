"""The built frontend (frontend-dist, made by `npm run build`), served by the backend, so the Pi
alone is Elsa: open http://<pi>:8000 from any computer or phone at home.

Files that exist are sent as they are (hashed assets cached for a year); any other path that
is not /api gets index.html, so /calendar or /settings work when typed or reloaded.
"""

import mimetypes
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

NO_CACHE = {"Cache-Control": "no-cache"}
FOREVER = {"Cache-Control": "public, max-age=31536000, immutable"}
# Python guesses types from the Windows registry, which can say text/plain for .js: browsers
# then refuse to run the app (a blank page). The types are fixed here instead.
TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css",
         ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json",
         ".json": "application/json", ".woff2": "font/woff2"}  # fmt: skip


def serve_frontend(app: FastAPI, dist: Path) -> bool:
    """Add the routes when dist/index.html exists; False (and nothing added) otherwise.
    Call it last, so every API route is matched first."""
    index = dist / "index.html"
    if not index.is_file():
        return False
    root = dist.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        if path:
            file = (root / path).resolve()
            if file.is_relative_to(root) and file.is_file():
                headers = FOREVER if path.startswith("assets/") else NO_CACHE
                kind = TYPES.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0]
                return FileResponse(file, headers=headers, media_type=kind)
        return FileResponse(index, headers=NO_CACHE)

    return True
