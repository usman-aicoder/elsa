"""Settings → Backups: download a zip, restore one, and back up to a USB drive on the Pi."""

import asyncio
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app.jobs.backup import list_backups, run_backup
from app.services import backups as svc

router = APIRouter(prefix="/api/backups", tags=["backups"])


class BackupsOut(BaseModel):
    on_pi: list[svc.BackupInfo]  # the nightly ones in ~/elsa-backups, newest first
    drives: list[svc.Drive]  # USB drives plugged into the Pi


class DriveIn(BaseModel):
    drive: str


class RestoreFrom(BaseModel):
    where: Literal["pi", "drive"]
    name: str
    drive: str | None = None


def _drive(request: Request, drive: str | None) -> Path:
    """Only a drive the Pi lists itself, never a path the browser made up."""
    for d in svc.find_drives(request.app.state.settings.backup_drive_roots):
        if str(d) == drive:
            return d
    raise HTTPException(404, "That drive is not plugged in (any more).")


def _now(request: Request):
    return request.app.state.clock()


@router.get("")
def overview(request: Request) -> BackupsOut:
    s = request.app.state.settings
    drives = [svc.drive_info(d) for d in svc.find_drives(s.backup_drive_roots)]
    return BackupsOut(on_pi=svc.backups_in(s.backup_dir), drives=drives)


@router.post("")
async def backup_now(request: Request) -> svc.BackupInfo:
    s = request.app.state.settings
    target = await asyncio.to_thread(
        run_backup, s.app_data_dir, s.backup_dir, s.backup_keep, _now(request)
    )
    return svc.info(target)


@router.get("/download", response_class=Response)
def download(request: Request) -> Response:
    """A zip of the data files and the look (not the Perplexity key)."""
    data = svc.zip_data(request.app.state.settings.app_data_dir)
    name = f"elsa-backup-{_now(request):%Y-%m-%d_%H%M}.zip"
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.post("/drive")
async def to_drive(body: DriveIn, request: Request) -> svc.BackupInfo:
    drive = _drive(request, body.drive)
    try:
        return await asyncio.to_thread(
            svc.to_drive, request.app.state.settings.app_data_dir, drive, _now(request)
        )
    except svc.BackupError as exc:
        raise HTTPException(507, str(exc)) from exc


async def _restore(request: Request, files: dict, skipped: list) -> svc.RestoreOut:
    s = request.app.state.settings
    return await asyncio.to_thread(
        svc.restore, files, skipped, s.app_data_dir, s.backup_dir, s.backup_keep, _now(request)
    )


@router.post(
    "/restore",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def restore_zip(request: Request) -> svc.RestoreOut:
    """Body: a zip downloaded from Settings → Backups (at most 20 MB)."""
    if int(request.headers.get("content-length") or 0) > svc.MAX_ZIP_BYTES:
        raise HTTPException(413, "This file is too large to be a Elsa backup.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > svc.MAX_ZIP_BYTES:
            raise HTTPException(413, "This file is too large to be a Elsa backup.")
    try:
        files, skipped = svc.read_zip(bytes(data))
    except svc.BackupError as exc:
        raise HTTPException(422, str(exc)) from exc
    return await _restore(request, files, skipped)


@router.post("/restore-from")
async def restore_from(body: RestoreFrom, request: Request) -> svc.RestoreOut:
    s = request.app.state.settings
    folder = s.backup_dir if body.where == "pi" else _drive(request, body.drive) / svc.DRIVE_FOLDER
    chosen = next((b for b in list_backups(folder) if b.name == body.name), None)
    if chosen is None:
        raise HTTPException(404, "That backup is not there (any more).")
    try:
        files, skipped = svc.read_folder(chosen)
    except svc.BackupError as exc:
        raise HTTPException(422, str(exc)) from exc
    return await _restore(request, files, skipped)
