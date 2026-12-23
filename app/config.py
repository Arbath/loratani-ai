from functools import lru_cache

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

    # Key untuk request masuk dari Loratani
    ai_service_api_key: SecretStr = Field(min_length=1)

    # Callback ke Loratani
    loratani_base_url: str = Field(min_length=1)
    loratani_service_api_key: SecretStr = Field(min_length=1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
