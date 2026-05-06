from __future__ import annotations

from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "resume-agent-api"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    database_url: str = "sqlite:///./data/resume_agent.db"

    model_provider: str = "deepseek"
    model_enhanced: bool = False
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "gemma3:4b"
    model_retry_max: int = 2
    model_retry_backoff_ms: int = 150

    max_upload_size_mb: int = 10

    model_config = SettingsConfigDict(env_file=".env", env_prefix="", case_sensitive=False)

    @property
    def cors_origins_list(self) -> List[str]:
        return [item.strip() for item in self.app_cors_origins.split(",") if item.strip()]


settings = Settings()
