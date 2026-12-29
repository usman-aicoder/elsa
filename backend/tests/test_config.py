import os

from app.config import Settings


def test_library_env_defaults_are_private():
    assert Settings(_env_file=None).library_env() == {
        "HF_HUB_OFFLINE": "1",
        "NEEDLE_TELEMETRY": "0",
        "DO_NOT_TRACK": "1",
    }


def test_values_from_env_file_reach_os_environ(tmp_path, monkeypatch):
    for name in ("HF_HUB_OFFLINE", "NEEDLE_TELEMETRY", "DO_NOT_TRACK"):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("HF_HUB_OFFLINE=0\nNEEDLE_TELEMETRY=0\nDO_NOT_TRACK=1\n")

    Settings(_env_file=env_file).export_library_env()

    assert os.environ["HF_HUB_OFFLINE"] == "0"
    assert os.environ["NEEDLE_TELEMETRY"] == "0"
    assert os.environ["DO_NOT_TRACK"] == "1"
