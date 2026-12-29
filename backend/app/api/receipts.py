"""Receipts: upload a photo or PDF, check what was read, save. The file is the raw request
body (no multipart), like the wallpaper upload. Nothing is saved until the confirmed version
is posted to POST /api/receipts."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from fastapi.responses import FileResponse

from app.services.receipts import (
    MAX_BYTES,
    CommitIn,
    Committed,
    Draft,
    ReceiptService,
    ReceiptsStatus,
    Rejected,
)
from app.storage.receipts import Receipt

router = APIRouter(prefix="/api/receipts", tags=["receipts"])

ReceiptId = Annotated[str, Path(pattern=r"^b-[0-9a-f]{4}$")]
DraftId = Annotated[str, Path(pattern=r"^d-[0-9a-f]{12}$")]
MEDIA = {
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
}


def _service(request: Request) -> ReceiptService:
    return request.app.state.receipts


@router.get("/status")
def status(request: Request) -> ReceiptsStatus:
    return _service(request).status()


@router.post("/scan")
async def scan(request: Request) -> Draft:
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_BYTES:
        raise HTTPException(413, "That file is larger than 12 MB.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "That file is larger than 12 MB.")
    try:
        return await _service(request).scan(bytes(data))
    except Rejected as exc:
        raise HTTPException(exc.status, str(exc)) from None


@router.get("/pending/{draft_id}/file", response_model=None)
def pending_file(draft_id: DraftId, request: Request) -> FileResponse:
    path = _service(request).pending_file(draft_id)
    if path is None:
        raise HTTPException(404, "No such receipt is waiting.")
    return FileResponse(path, media_type=MEDIA.get(path.suffix, "application/octet-stream"))


@router.post("/pending/{draft_id}/frontier")
async def reread(draft_id: DraftId, request: Request) -> Draft:
    """Read this waiting receipt again with the frontier model (sends its picture there)."""
    try:
        return await _service(request).reread_with_frontier(draft_id)
    except Rejected as exc:
        raise HTTPException(exc.status, str(exc)) from None


@router.delete("/pending/{draft_id}", status_code=204)
def cancel(draft_id: DraftId, request: Request) -> Response:
    _service(request).cancel(draft_id)
    return Response(status_code=204)


@router.post("", status_code=201)
def save(body: CommitIn, request: Request) -> Committed:
    return _service(request).commit(body)


@router.get("")
def recent(request: Request, limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[Receipt]:
    return _service(request).recent(limit)


@router.get("/{receipt_id}/file", response_model=None)
def file(receipt_id: ReceiptId, request: Request) -> FileResponse:
    service = _service(request)
    path = service.file_of(service.get(receipt_id))
    if path is None:
        raise HTTPException(404, "This receipt has no saved photo.")
    return FileResponse(path, media_type=MEDIA.get(path.suffix, "application/octet-stream"))


@router.delete("/{receipt_id}", status_code=204)
def delete(receipt_id: ReceiptId, request: Request, expenses: bool = False) -> Response:
    _service(request).delete(receipt_id, with_expenses=expenses)
    return Response(status_code=204)
