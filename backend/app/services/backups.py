"""Backups I can keep off the Pi: a zip to download (then onto a USB stick or any drive), or a
copy straight onto a USB drive plugged into the Pi. Either one restores in Settings.

The nightly backups in ~/elsa-backups stay as they are (app.jobs.backup); they are on the
same SD card as the data, so they do not help if the card fails. These do.

The Perplexity key (secrets.json) never leaves the Pi this way: it is not in the zip or on the
drive, and a restore never touches it. Restoring first makes a backup of the data as it is,
in ~/elsa-backups, so a wrong restore can be undone.
"""

import io
import json
import os
import re
import zipfile
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from app.jobs.backup import STAMP, list_backups, run_backup
from app.storage.writer import _lock_for, atomic_write

EXPORT = ("*.md", "appearance.json")  # what leaves the Pi: my data and the look, no key
RESTORABLE = re.compile(r"^(?:[a-z][a-z0-9_-]{0,40}\.md|appearance\.json)$")
DRIVE_FOLDER = "elsa-backups"
DRIVE_KEEP = 30
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ZIP_BYTES = 20 * 1024 * 1024
MAX_FILES = 50


class BackupError(ValueError):
    """Shown to the user as it is."""


class BackupInfo(BaseModel):
    name: str
    at: datetime | None
    files: int
    size: int


class Drive(BaseModel):
    id: str  # the mount path; the only drive ids the API accepts are the ones listed here
    label: str
    free_bytes: int
    total_bytes: int
    backups: list[BackupInfo]


class RestoreOut(BaseModel):
    restored: list[str]
    skipped: list[str]
    safety_backup: str  # the data as it was, in ~/elsa-backups


def is_mount(path: Path) -> bool:
    return os.path.ismount(path)


def find_drives(roots: list[Path]) -> list[Path]:
    """Mounted drives under the roots: /media/<user>/<label> (the desktop mounts USB sticks
    there), /media/<label> and /mnt/<label>. The SD card itself is never one of them."""
    found: list[Path] = []
    for root in roots:
        try:
            children = sorted(p for p in root.iterdir() if p.is_dir())
        except OSError:
            continue
        for child in children:
            if is_mount(child):
                found.append(child)
                continue
            try:
                found += sorted(p for p in child.iterdir() if p.is_dir() and is_mount(p))
            except OSError:
                continue
    return found


def _stamp(name: str) -> datetime | None:
    try:
        return datetime.strptime(name, STAMP)
    except ValueError:
        return None


def info(folder: Path) -> BackupInfo:
    files = [f for f in folder.iterdir() if f.is_file()]
    return BackupInfo(
        name=folder.name,
        at=_stamp(folder.name),
        files=len(files),
        size=sum(f.stat().st_size for f in files),
    )


def backups_in(folder: Path) -> list[BackupInfo]:
    """Newest first."""
    return [info(b) for b in reversed(list_backups(folder))]


def drive_info(path: Path) -> Drive:
    try:
        usage = os.statvfs(path) if hasattr(os, "statvfs") else None
        free = usage.f_bavail * usage.f_frsize if usage else 0
        total = usage.f_blocks * usage.f_frsize if usage else 0
    except OSError:
        free = total = 0
    return Drive(
        id=str(path),
        label=path.name,
        free_bytes=free,
        total_bytes=total,
        backups=backups_in(path / DRIVE_FOLDER),
    )


def to_drive(data_dir: Path, drive: Path, now: datetime) -> BackupInfo:
    try:
        target = run_backup(data_dir, drive / DRIVE_FOLDER, DRIVE_KEEP, now, include=EXPORT)
        if hasattr(os, "sync"):
            os.sync()  # on the stick before I pull it out
    except OSError as exc:
        raise BackupError(f"Could not write to {drive.name}: {exc.strerror or exc}") from exc
    return info(target)


def zip_data(data_dir: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for pattern in EXPORT:
            for src in sorted(data_dir.glob(pattern)):
                z.write(src, src.name)
    return buf.getvalue()


def _check(name: str, data: bytes) -> None:
    if len(data) > MAX_FILE_BYTES:
        raise BackupError(f"{name} is too large to be a Elsa file.")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise BackupError(f"{name} is not a text file.") from exc
    if name.endswith(".json"):
        try:
            json.loads(text)
        except ValueError as exc:
            raise BackupError(f"{name} is damaged.") from exc


def read_zip(data: bytes) -> tuple[dict[str, bytes], list[str]]:
    """The Elsa files in a zip (also when they are inside one folder), and what was left
    out. Nothing outside the known file names is ever written."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise BackupError("This is not a Elsa backup (not a zip file).") from exc
    files: dict[str, bytes] = {}
    skipped: list[str] = []
    with z:
        entries = [e for e in z.infolist() if not e.is_dir()]
        if len(entries) > MAX_FILES:
            raise BackupError("This zip has too many files to be a Elsa backup.")
        for e in entries:
            name = e.filename.replace("\\", "/").rsplit("/", 1)[-1]
            if not RESTORABLE.match(name) or name in files:
                skipped.append(e.filename)
                continue
            if e.file_size > MAX_FILE_BYTES:
                raise BackupError(f"{name} is too large to be a Elsa file.")
            files[name] = z.read(e)
            _check(name, files[name])
    if not any(n.endswith(".md") for n in files):
        raise BackupError("This zip has no Elsa data files (.md) in it.")
    return files, skipped


def read_folder(folder: Path) -> tuple[dict[str, bytes], list[str]]:
    files: dict[str, bytes] = {}
    skipped: list[str] = []
    for f in sorted(folder.iterdir()):
        if f.is_file() and RESTORABLE.match(f.name):
            files[f.name] = f.read_bytes()
            _check(f.name, files[f.name])
        elif f.is_file() and f.name != "secrets.json":  # the key stays as it is, silently
            skipped.append(f.name)
    if not any(n.endswith(".md") for n in files):
        raise BackupError("This backup has no Elsa data files (.md) in it.")
    return files, skipped


def restore(
    files: dict[str, bytes],
    skipped: list[str],
    data_dir: Path,
    backup_dir: Path,
    keep: int,
    now: datetime,
) -> RestoreOut:
    """Back up the data as it is, then write each file. Files that are not in the backup
    stay as they are (a backup from before Circles existed does not delete my circles)."""
    safety = run_backup(data_dir, backup_dir, keep, now)
    for name, data in sorted(files.items()):
        path = data_dir / name
        with _lock_for(path):  # the same lock as every edit, so no edit is half-overwritten
            atomic_write(path, data.decode("utf-8").replace("\r\n", "\n"))
    return RestoreOut(restored=sorted(files), skipped=skipped, safety_backup=safety.name)
