from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_path: Path = Path("data/app.sqlite3")
    host: str = "127.0.0.1"
    port: int = 8000
    frontend_url: str = "http://localhost:5173"
    google_client_file: Path = Path("client_secret.json")

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "gemma4:12b"
    ollama_timeout_seconds: float = Field(default=120, gt=0)

    llm_temperature: float = Field(default=0.2, ge=0, le=2)
    llm_context_window: int = Field(default=16384, gt=0)
    llm_max_output_tokens: int = Field(default=512, gt=0)
    llm_cloud_max_output_tokens: int = Field(default=4096, gt=0)
    llm_cloud_timeout_seconds: float = Field(default=120, gt=0)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
