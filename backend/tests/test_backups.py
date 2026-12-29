import io
import zipfile
from pathlib import Path

import pytest

from app.services import backups
from tests.conftest import make_client, ollama_up
from tests.test_command_api import NOW


@pytest.fixture
def usb(tmp_path, monkeypatch):
    """A USB stick mounted at <tmp>/media/pi/STICK, as the Pi desktop mounts one."""
    stick = tmp_path / "media" / "pi" / "STICK"
    stick.mkdir(parents=True)
    monkeypatch.setattr(backups, "is_mount", lambda p: Path(p) == stick)
    return stick


@pytest.fixture
def api(data_dir, tmp_path, usb):
    with make_client(ollama_up, data_dir=data_dir, clock=lambda: NOW) as c:
        s = c.app.state.settings
        s.backup_dir = tmp_path / "backups"
        s.backup_drive_roots = [tmp_path / "media", tmp_path / "mnt-missing"]
        (data_dir / "secrets.json").write_text('{"perplexity": "pplx-secret"}', "utf-8")
        yield c


def zip_of(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


def test_download_has_the_data_but_never_the_key(api):
    resp = api.get("/api/backups/download")
    assert resp.headers["content-type"] == "application/zip"
    assert 'filename="elsa-backup-' in resp.headers["content-disposition"]
    names = zipfile.ZipFile(io.BytesIO(resp.content)).namelist()
    assert "calendar.md" in names and "expenses.md" in names
    assert "secrets.json" not in names and b"pplx-secret" not in resp.content


def test_restore_a_downloaded_zip_after_losing_data(api, data_dir, tmp_path):
    saved = api.get("/api/backups/download").content
    (data_dir / "notes.md").write_text("# Notes\n", "utf-8")  # all notes lost
    assert api.get("/api/notes").json() == []

    resp = api.post("/api/backups/restore", content=saved,
                    headers={"content-type": "application/zip"})  # fmt: skip
    body = resp.json()
    assert resp.status_code == 200 and "notes.md" in body["restored"]
    assert len(api.get("/api/notes").json()) > 0  # back, without a restart
    # the data as it was just before is kept, so a wrong restore can be undone
    safety = tmp_path / "backups" / body["safety_backup"]
    assert (safety / "notes.md").read_text("utf-8") == "# Notes\n"
    assert (data_dir / "secrets.json").read_text("utf-8") == '{"perplexity": "pplx-secret"}'


def test_restore_takes_files_from_a_folder_in_the_zip_and_ignores_others(api, data_dir):
    data = zip_of({
        "Elsa/notes.md": "# Notes\n- n-0001 | 2026-10-30 09:00 | From the stick\n",
        "Elsa/secrets.json": '{"perplexity": "pplx-other"}',
        "../evil.md": "# x\n",
        "Elsa/run.sh": "rm -rf /",
    })  # fmt: skip
    body = api.post("/api/backups/restore", content=data).json()
    assert body["restored"] == ["evil.md", "notes.md"]  # only the file name is used
    assert set(body["skipped"]) >= {"Elsa/secrets.json", "Elsa/run.sh"}
    assert "pplx-secret" in (data_dir / "secrets.json").read_text("utf-8")  # untouched
    assert not (data_dir.parent / "evil.md").exists()  # never outside the data folder
    assert "From the stick" in (data_dir / "notes.md").read_text("utf-8")


@pytest.mark.parametrize(
    "data, message",
    [
        (b"not a zip", "not a zip file"),
        (zip_of({"photo.jpg": "x"}), "no Elsa data files"),
        (zip_of({"notes.md": "x", "appearance.json": "{broken"}), "appearance.json is damaged"),
    ],
    ids=["not-zip", "no-md", "bad-json"],
)
def test_a_bad_file_changes_nothing(api, data_dir, data, message):
    before = (data_dir / "notes.md").read_text("utf-8")
    resp = api.post("/api/backups/restore", content=data)
    assert resp.status_code == 422 and message in resp.json()["detail"]
    assert (data_dir / "notes.md").read_text("utf-8") == before


def test_back_up_to_a_usb_drive_and_restore_from_it(api, data_dir, usb):
    drives = api.get("/api/backups").json()["drives"]
    assert [(d["id"], d["label"], d["backups"]) for d in drives] == [(str(usb), "STICK", [])]

    made = api.post("/api/backups/drive", json={"drive": str(usb)}).json()
    folder = usb / "elsa-backups" / made["name"]
    assert (folder / "calendar.md").exists() and not (folder / "secrets.json").exists()
    assert api.get("/api/backups").json()["drives"][0]["backups"][0]["name"] == made["name"]

    (data_dir / "calendar.md").write_text("# Calendar\n", "utf-8")
    choice = {"where": "drive", "drive": str(usb), "name": made["name"]}
    body = api.post("/api/backups/restore-from", json=choice).json()
    assert "calendar.md" in body["restored"]
    assert "Dentist" in (data_dir / "calendar.md").read_text("utf-8")


def test_only_listed_drives_and_backups_are_used(api, tmp_path):
    other = str(tmp_path / "data")
    assert api.post("/api/backups/drive", json={"drive": other}).status_code == 404
    assert api.post("/api/backups/drive", json={"drive": "/"}).status_code == 404
    bad = {"where": "pi", "name": "../data"}
    assert api.post("/api/backups/restore-from", json=bad).status_code == 404


def test_back_up_now_on_the_pi_and_restore_it(api, data_dir):
    made = api.post("/api/backups").json()
    assert made["files"] >= 7
    assert api.get("/api/backups").json()["on_pi"][0]["name"] == made["name"]
    (data_dir / "expenses.md").write_text("# Expenses\n", "utf-8")
    api.post("/api/backups/restore-from", json={"where": "pi", "name": made["name"]})
    assert "ICA" in (data_dir / "expenses.md").read_text("utf-8")
    assert "pplx-secret" in (data_dir / "secrets.json").read_text("utf-8")
