"""Start fresh: remove the sample/test entries so onboarding runs again.

    python -m app.jobs.reset_data          # shows what would happen
    python -m app.jobs.reset_data --yes    # backs up first, then resets

Stop Uvicorn first. Empties calendar, reminders, expenses and notes, removes profile.md
(so the onboarding screen appears) and the cached briefings (they quote old entries).
Keeps preferences.md, secrets.json (the Perplexity key) and the logs. The backup it makes
can be restored as described in docs/design/PI_BUILD_LOG.md, "Restoring a backup".
"""

import sys
from pathlib import Path

from app.jobs.backup import run_backup
from app.storage.writer import atomic_write

EMPTY = {
    "calendar.md": "# Calendar\n",
    "reminders.md": "# Reminders\n",
    "expenses.md": "# Expenses\n",
    "notes.md": "# Notes\n",
    "receipts.md": "# Receipts\n",
    "products.md": "# Products\n",
    "grocery.md": "# Groceries\n",
    "health.md": "# Health\n",
}


def reset(data_dir: Path) -> list[str]:
    done = []
    for name, header in EMPTY.items():
        atomic_write(data_dir / name, header)
        done.append(f"emptied {name}")
    for path in [data_dir / "profile.md", *sorted((data_dir / "cache").glob("briefing-*.json")),
                 data_dir / "cache" / "dinner-history.json"]:  # fmt: skip
        if path.exists():
            path.unlink()
            done.append(f"removed {path.relative_to(data_dir)}")
    return done


if __name__ == "__main__":
    from app.config import Settings
    from app.timeutil import now_local

    s = Settings()
    if "--yes" not in sys.argv:
        print(f"Would back up {s.app_data_dir} to {s.backup_dir}, then empty "
              f"{', '.join(EMPTY)} and remove profile.md and cached briefings.")  # fmt: skip
        print("Run again with --yes to do it (stop Uvicorn first).")
        sys.exit(1)
    backup = run_backup(s.app_data_dir, s.backup_dir, s.backup_keep, now_local(s.tz))
    print(f"backup: {backup}")
    for line in reset(s.app_data_dir):
        print(line)
