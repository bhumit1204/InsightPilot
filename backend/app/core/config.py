from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "InsightPilot API"
    environment: str = "development"
    log_level: str = "INFO"

    # Comma-separated list, e.g. "http://localhost:3000,https://myapp.vercel.app"
    allowed_origins: str = "http://localhost:3000"

    max_upload_mb: int = 50
    # Apply safe fixes (removing exact duplicate rows) right after upload; each one can be undone.
    auto_clean: bool = True
    storage_dir: Path = Path("sessions")
    # Uploads are deleted this many hours after they were made (0 keeps them forever).
    session_ttl_hours: float = 24
    # Demo datasets shown on the upload page (the repo's samples/ folder by default).
    samples_dir: Path = Path(__file__).resolve().parents[3] / "samples"

    # AI (v2): turns a sentence into a request the app checks and computes itself. Only the
    # question, column names and the date range are sent, never rows. Empty: no AI, the picks
    # still work. SecretStr keeps the key out of logs and error messages.
    openrouter_api_key: SecretStr | None = None
    llm_model: str = ""
    llm_timeout_seconds: float = 30.0
    # Any OpenAI-compatible chat endpoint works; OpenRouter by default.
    llm_url: str = "https://openrouter.ai/api/v1/chat/completions"

    # News around unusual dates (Phase 9). Without a key only GDELT is used, which covers
    # roughly the last three months. Get a free key at https://open-platform.theguardian.com
    guardian_api_key: SecretStr | None = None
    news_enabled: bool = True  # false: never contact news services
    news_timeout_seconds: float = 8.0

    # Unknown entries in .env are ignored instead of stopping the server.
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
