"""Local settings shared by the server and tests."""
from pathlib import Path
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MOSAIC_", env_file=ROOT / ".env")
    data_dir: Path = Path("data")
    population_size: int = Field(20000, ge=1, le=200000)
    seed: int = 42
    max_upload_mb: int = Field(10, ge=1, le=50)
    max_pages: int = Field(30, ge=1, le=100)
    tesseract_cmd: str = "tesseract"
    fernet_key: SecretStr | None = None

    @property
    def directory(self) -> Path:
        return ROOT / self.data_dir
