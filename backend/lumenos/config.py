from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every setting can be overridden with a LUMENOS_* environment variable."""

    model_config = SettingsConfigDict(env_prefix="LUMENOS_", env_file=(".env", "../.env"), extra="ignore")

    database_url: str = ""
    data_dir: Path = Path.home() / ".lumenos"
    # Fernet key for provider credentials. When empty, one is created in data_dir with mode 0600.
    secret_key: str = ""

    web_origin: str = "http://localhost:3100"
    cookie_secure: bool = False
    session_days: int = 14
    allow_registration: bool = True

    embedded_worker: bool = True
    worker_concurrency: int = 2
    job_lease_seconds: int = 60
    provider_timeout_seconds: float = 180

    max_upload_mb: int = 20
    max_image_megapixels: int = 50

    # The fixture adapter draws labelled test cards. It never calls an AI model.
    enable_fixtures: bool = False

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{self.data_dir / 'lumenos.db'}"

    @property
    def asset_dir(self) -> Path:
        return self.data_dir / "assets"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.asset_dir.mkdir(parents=True, exist_ok=True)
    return settings
