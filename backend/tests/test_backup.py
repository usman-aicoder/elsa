import shutil
from datetime import datetime, timedelta

from app.jobs.backup import list_backups, run_backup
from app.storage.store import DataStore

NOW = datetime(2026, 10, 31, 3, 15)


def test_backup_copies_data_files_only(data_dir, tmp_path):
    (data_dir / "cache").mkdir()
    (data_dir / "cache" / "weather.json").write_text("{}")
    target = run_backup(data_dir, tmp_path / "backups", keep=14, now=NOW)
    assert target.name == "2026-10-31_031500"
    assert sorted(p.name for p in target.iterdir()) == [
        "calendar.md",
        "circles.md",
        "expenses.md",
        "food.md",
        "notes.md",
        "preferences.md",
        "reminders.md",
    ]


def test_keeps_only_the_newest(data_dir, tmp_path):
    backups = tmp_path / "backups"
    for day in range(20):
        run_backup(data_dir, backups, keep=14, now=NOW + timedelta(days=day))
    kept = list_backups(backups)
    assert len(kept) == 14
    assert kept[0].name == "2026-11-06_031500" and kept[-1].name == "2026-11-19_031500"


def test_unfinished_backup_is_not_listed(data_dir, tmp_path):
    backups = tmp_path / "backups"
    (backups / "2026-10-30_031500.tmp").mkdir(parents=True)
    run_backup(data_dir, backups, keep=14, now=NOW)
    assert [b.name for b in list_backups(backups)] == ["2026-10-31_031500"]


def test_restore_into_clean_folder_gives_same_data(data_dir, tmp_path):
    backup = run_backup(data_dir, tmp_path / "backups", keep=14, now=NOW)
    restored = tmp_path / "restored"
    shutil.copytree(backup, restored)
    original, copy = DataStore(data_dir), DataStore(restored)
    assert copy.calendar().items == original.calendar().items
    assert copy.expenses().items == original.expenses().items
    assert copy.reminders().items == original.reminders().items
    assert copy.notes().items == original.notes().items
