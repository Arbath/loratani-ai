from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Provider AI (OpenAI-compatible)
    ai_base_url: str = Field(min_length=1)
    ai_api_key: SecretStr = Field(min_length=1)
    ai_model: str = Field(min_length=1)
    ai_temperature: float = 0.2
    ai_timeout_seconds: float = 90

    # Cadangan bila provider utama gagal; mati selama key-nya kosong. Bawaannya Venice.
    ai_fallback_base_url: str = "https://api.venice.ai/api/v1"
    ai_fallback_api_key: SecretStr = SecretStr("")
    ai_fallback_model: str = "deepseek-v4-1-flash-1214"

    # Key untuk request masuk dari Loratani
    ai_service_api_key: SecretStr = Field(min_length=1)

    # Callback ke Loratani
    loratani_base_url: str = Field(min_length=1)
    loratani_service_api_key: SecretStr = Field(min_length=1)

    # RAG: folder data dan batas panjang kutipan pustaka
    rag_dir: Path = Path("data")
    rag_max_chars: int = Field(default=12000, ge=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
