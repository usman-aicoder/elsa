"""The only code that writes data files. Edits single lines so headers and unreadable
lines are kept exactly as they are (PROJECT.md §7, rules 3 and 4)."""

import os
import re
import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path

ENTRY_ID = re.compile(r"^\s*-\s+([a-z]-[0-9a-f]{4})\s*(\||$)")

_locks: dict[Path, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(path: Path) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(path.resolve(), threading.Lock())


def _replace(src: Path, dst: Path, attempts: int = 20) -> None:
    """os.replace, retried briefly on Windows, where a virus scanner or the search indexer
    may hold the just-written file open for a moment. On Linux the first try succeeds."""
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if os.name != "nt" or attempt == attempts - 1:
                raise
            time.sleep(0.025)


def atomic_write(path: Path, text: str) -> None:
    """Write to a temp file, flush it to disk, then rename over the original.
    A power cut leaves either the old file or the new one, never half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        _replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    if hasattr(os, "O_DIRECTORY"):  # Linux: make the rename itself durable
        fd = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def line_id(line: str) -> str | None:
    m = ENTRY_ID.match(line)
    return m.group(1) if m else None


def edit_lines(path: Path, header: str, change: Callable[[list[str]], list[str]]) -> None:
    """Read the file's lines, let `change` return the new lines, write atomically.
    One lock per file, so two requests never interleave a read-modify-write."""
    with _lock_for(path):
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else [header]
        atomic_write(path, "\n".join(change(lines)) + "\n")


def new_id(prefix: str, lines: list[str]) -> str:
    taken = {line_id(line) for line in lines}
    for _ in range(1000):
        candidate = f"{prefix}-{secrets.token_hex(2)}"
        if candidate not in taken:
            return candidate
    raise RuntimeError(f"no free id left for prefix '{prefix}'")


def append_line(lines: list[str], line: str) -> list[str]:
    return [*lines, line]


def replace_line(lines: list[str], entry_id: str, line: str) -> list[str]:
    return [line if line_id(old) == entry_id else old for old in lines]


def remove_line(lines: list[str], entry_id: str) -> list[str]:
    return [old for old in lines if line_id(old) != entry_id]
