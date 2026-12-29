"""secrets.json: API keys entered on the Settings page (PROJECT.md §7, §11 Phase 5).

Written only through this class, created with mode 600 (owner read/write) and replaced
atomically. Values are never logged and never returned by the API: only "set" and the
last 4 characters are.
"""

import json
import logging
import os
import threading
from pathlib import Path

log = logging.getLogger(__name__)


class SecretStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()

    def _read(self) -> dict[str, str]:
        try:
            data = json.loads(self.path.read_text("utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            log.warning("secrets.json is unreadable; treating it as empty")
            return {}
        return {k: v for k, v in data.items() if isinstance(v, str)}

    def get(self, name: str) -> str | None:
        return self._read().get(name)

    def set(self, name: str, value: str) -> None:
        with self._lock:
            data = self._read()
            data[name] = value
            self._write(data)

    def delete(self, name: str) -> None:
        with self._lock:
            data = self._read()
            if data.pop(name, None) is not None:
                self._write(data)

    def _write(self, data: dict[str, str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        # Created 600 from the start, so the key is never readable by others, even briefly.
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)  # in case tmp existed with other bits
        os.replace(tmp, self.path)


def masked(value: str | None) -> str | None:
    return value[-4:] if value and len(value) >= 8 else None
