from __future__ import annotations

import os
from pathlib import Path
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: str = "ollama"  # "ollama" | "openai_compat"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:7b"
    # Tokens per call, prompt plus answer. Ollama's own default is often 4096, too small for a full article.
    ollama_num_ctx: int = 16384

    api_base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    api_model: str = "gpt-4o-mini"

    database_path: str = str(BASE_DIR / "data" / "signal_game.db")


class RuntimeLLMConfig(BaseModel):
    llm_provider: str
    ollama_base_url: str
    ollama_model: str
    api_base_url: str
    api_key: str = ""
    api_model: str


settings = Settings()

# Mutable in-memory runtime override (editable via the Settings UI without touching .env)
runtime_llm_config = RuntimeLLMConfig(
    llm_provider=settings.llm_provider,
    ollama_base_url=settings.ollama_base_url,
    ollama_model=settings.ollama_model,
    api_base_url=settings.api_base_url,
    api_key=settings.api_key,
    api_model=settings.api_model,
)


def get_db_path() -> Path:
    db_path = Path(os.environ.get("SIGNAL_GAME_DB", settings.database_path))
    if not db_path.is_absolute():
        db_path = (BASE_DIR.parent / db_path).resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path
