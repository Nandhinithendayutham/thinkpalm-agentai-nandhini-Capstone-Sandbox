"""Central configuration. Values come from environment variables or a .env file in the project root."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    anthropic_api_key: str = ""
    taas_model: str = "claude-opus-5-5"
    taas_effort: str = "medium"
    taas_offline: bool = False
    taas_feedback_rounds: int = 2          # max Agent 2 -> Agent 1 feedback rounds
    taas_max_upload_mb: int = 10
    taas_data_dir: str = ""                # overridable (tests use a temporary folder)

    @property
    def root(self) -> Path:
        return PROJECT_ROOT

    @property
    def data_dir(self) -> Path:
        return Path(self.taas_data_dir) if self.taas_data_dir else PROJECT_ROOT / "data"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "taas_memory_v3.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def sessions_dir(self) -> Path:
        return self.data_dir / "sessions"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports"

    @property
    def snapshot_path(self) -> Path:
        return self.data_dir / "memory_snapshot.json"

    @property
    def offline(self) -> bool:
        """Offline mode = rule-based agents, no LLM calls. Used when no API key is configured."""
        return self.taas_offline or not self.anthropic_api_key

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.uploads_dir, self.sessions_dir, self.reports_dir):
            d.mkdir(parents=True, exist_ok=True)


def get_settings(**overrides) -> Settings:
    settings = Settings(**overrides)
    settings.ensure_dirs()
    return settings
