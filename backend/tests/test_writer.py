import os
import threading

import pytest

from app.storage import writer

ORIGINAL = "# Expenses\n- x-a1b2 | 2026-10-27 | 240.00 | SEK | groceries | ICA\n"


def test_failed_rename_leaves_original_intact(tmp_path, monkeypatch):
    path = tmp_path / "expenses.md"
    path.write_text(ORIGINAL, encoding="utf-8")

    def power_cut(src, dst):
        raise OSError("simulated power cut during rename")

    monkeypatch.setattr(writer.os, "replace", power_cut)
    with pytest.raises(OSError):
        writer.atomic_write(path, "half written")
    assert path.read_text(encoding="utf-8") == ORIGINAL
    assert not (tmp_path / "expenses.md.tmp").exists()


def test_failed_write_leaves_original_intact(tmp_path, monkeypatch):
    path = tmp_path / "expenses.md"
    path.write_text(ORIGINAL, encoding="utf-8")

    def disk_full(fd):
        raise OSError("simulated disk full")

    monkeypatch.setattr(writer.os, "fsync", disk_full)
    with pytest.raises(OSError):
        writer.atomic_write(path, "new content")
    assert path.read_text(encoding="utf-8") == ORIGINAL
    assert os.listdir(tmp_path) == ["expenses.md"]


def test_edit_creates_missing_file_with_header(tmp_path):
    path = tmp_path / "notes.md"
    writer.edit_lines(path, "# Notes", lambda ls: writer.append_line(ls, "- n-0001 | x | y"))
    assert path.read_text(encoding="utf-8") == "# Notes\n- n-0001 | x | y\n"


def test_replace_and_remove_touch_only_the_target_line():
    lines = [
        "# Calendar",
        "- e-0001 | 2026-10-30 | all-day | One |",
        "- e-0002 | 2026-02-30 | all-day | Unreadable but kept |",
        "a stray comment",
        "- e-0003 | 2026-10-31 | all-day | Three |",
    ]
    replaced = writer.replace_line(lines, "e-0003", "- e-0003 | 2026-11-01 | all-day | New |")
    assert replaced[:4] == lines[:4]
    assert replaced[4].endswith("New |")
    assert writer.remove_line(lines, "e-0001") == [lines[0], *lines[2:]]


def test_line_id_does_not_match_prefixes_of_other_ids():
    assert writer.line_id("- e-0001 | x") == "e-0001"
    assert writer.line_id("- e-00012 | x") is None
    assert writer.line_id("# Calendar") is None


def test_new_id_avoids_taken_ids(monkeypatch):
    values = iter(["0001", "0001", "0002"])
    monkeypatch.setattr(writer.secrets, "token_hex", lambda n: next(values))
    assert writer.new_id("n", ["- n-0001 | taken"]) == "n-0002"


def test_parallel_edits_never_lose_lines(tmp_path):
    path = tmp_path / "notes.md"
    errors: list[BaseException] = []

    def add(i: int) -> None:
        try:
            writer.edit_lines(path, "# Notes", lambda ls: writer.append_line(ls, f"- line {i}"))
        except BaseException as exc:  # surface thread errors in the test result
            errors.append(exc)

    threads = [threading.Thread(target=add, args=(i,)) for i in range(40)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 41


def test_permission_error_is_retried_on_windows_only(tmp_path, monkeypatch):
    path = tmp_path / "notes.md"
    real_replace = os.replace
    calls = {"n": 0}

    def busy_once(src, dst):
        calls["n"] += 1
        if calls["n"] == 1:
            raise PermissionError("file briefly held open by a virus scanner")
        real_replace(src, dst)

    monkeypatch.setattr(writer.os, "replace", busy_once)
    monkeypatch.setattr(writer.os, "name", "nt")
    writer.atomic_write(path, "ok\n")
    assert path.read_text(encoding="utf-8") == "ok\n" and calls["n"] == 2

    calls["n"] = 0
    monkeypatch.setattr(writer.os, "name", "posix")
    with pytest.raises(PermissionError):
        writer.atomic_write(path, "not retried on Linux\n")
    assert path.read_text(encoding="utf-8") == "ok\n"
