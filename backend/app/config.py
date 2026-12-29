"""Settings read from backend/.env (and the environment)."""

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_data_dir: Path = Path.home() / "elsa-data"
    frontend_dir: Path = BACKEND_DIR.parent / "frontend-dist"  # the built dashboard, if present
    backup_dir: Path = Path.home() / "elsa-backups"
    backup_keep: int = 14
    backup_hour: int = 3
    backup_minute: int = 15
    # Where USB drives are mounted on the Pi (Settings → Backups)
    backup_drive_roots: list[Path] = [Path("/media"), Path("/mnt")]
    briefing_hour: int = 5
    briefing_minute: int = 30
    ollama_url: str = "http://127.0.0.1:11434"
    llm_model: str = "qwen2.5:0.5b"
    tz: str = "Europe/Stockholm"
    location_name: str = "Stockholm"
    location_lat: float = 59.33
    location_lon: float = 18.07
    currency: str = "SEK"
    week_start: str = "mon"
    perplexity_model: str = "sonar"
    needle_enabled: bool = True
    speech_enabled: bool = True  # Whistle, for the mic in the Ask bubble (VOICE.md)
    # Decision thresholds for chat commands (PROJECT.md §10)
    refuse_below: float = 0.1
    read_auto_at: float = 0.4
    note_auto_at: float = 0.7
    ollama_timeout_s: float = 1.5  # status checks; answers use llm_timeout_s
    llm_timeout_s: float = 180.0
    # Read by the Hugging Face and Needle libraries, not by us. They only see
    # real environment variables, so export_library_env() copies them there.
    hf_hub_offline: bool = True
    needle_telemetry: bool = False
    do_not_track: bool = True

    def library_env(self) -> dict[str, str]:
        return {
            "HF_HUB_OFFLINE": str(int(self.hf_hub_offline)),
            "NEEDLE_TELEMETRY": str(int(self.needle_telemetry)),
            "DO_NOT_TRACK": str(int(self.do_not_track)),
        }

    def export_library_env(self) -> None:
        """Must run before needle (and huggingface_hub) is imported."""
        os.environ.update(self.library_env())
