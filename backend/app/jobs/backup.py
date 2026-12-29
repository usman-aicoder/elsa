"""Nightly copy of the data files. Keeps the newest `keep` backups.

Run by hand:  python -m app.jobs.backup            (makes a backup now)
              python -m app.jobs.backup --list     (shows the backups)
Restore:      see docs/design/PI_BUILD_LOG.md, "Restoring a backup".
"""

import logging
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger(__name__)

STAMP = "%Y-%m-%d_%H%M%S"
INCLUDE = ("*.md", "secrets.json", "appearance.json")
# Not cache/ or logs/ (rebuilt automatically), nor wallpapers/ (large; 14 copies would fill
# the SD card, and the built-in scenes are always there).


def list_backups(backup_dir: Path) -> list[Path]:
    if not backup_dir.exists():
        return []
    return sorted(p for p in backup_dir.iterdir() if p.is_dir() and not p.name.endswith(".tmp"))


def run_backup(
    data_dir: Path, backup_dir: Path, keep: int, now: datetime, include: tuple = INCLUDE
) -> Path:
    target = backup_dir / now.strftime(STAMP)
    while target.exists():  # two backups in the same second (a restore right after one)
        now += timedelta(seconds=1)
        target = backup_dir / now.strftime(STAMP)
    tmp = backup_dir / (target.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    copied = 0
    for pattern in include:
        for src in data_dir.glob(pattern):
            try:
                shutil.copy2(src, tmp / src.name)  # keeps file modes, so secrets stay 600
            except PermissionError:  # a FAT/exFAT USB stick cannot keep modes or times
                shutil.copyfile(src, tmp / src.name)
            copied += 1
    tmp.rename(target)  # a half-finished backup never looks like a real one
    for old in list_backups(backup_dir)[:-keep]:
        shutil.rmtree(old)
    log.info("Backup %s: %d files", target.name, copied)
    return target


if __name__ == "__main__":
    from app.config import Settings
    from app.timeutil import now_local

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    s = Settings()
    if "--list" in sys.argv:
        for b in list_backups(s.backup_dir):
            print(b.name, ", ".join(sorted(f.name for f in b.iterdir())))
    else:
        print(run_backup(s.app_data_dir, s.backup_dir, s.backup_keep, now_local(s.tz)))
