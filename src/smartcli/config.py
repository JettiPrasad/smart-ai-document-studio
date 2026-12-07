"""Configuration management for Smart Assistant CLI."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from smartcli.utils.errors import ConfigError

PLACEHOLDER_KEYS = {"", "your_api_key_here", "sk-your-key-here", "changeme"}


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    llm_provider: str = "openai"
    llm_api_key: str = field(default="", repr=False)
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str | None = None
    chunk_size: int = 6000
    chunk_overlap: int = 400
    request_timeout: int = 60
    max_retries: int = 2
    max_upload_mb: int = 25

    def validate_for_ai(self) -> None:
        """Ensure required AI credentials and settings are present."""
        if not self.llm_api_key or self.llm_api_key.strip().lower() in PLACEHOLDER_KEYS:
            raise ConfigError(
                "LLM_API_KEY is missing or still set to a placeholder value.",
                hint=(
                    "Copy .env.example to .env in your project root and set LLM_API_KEY=<your-key>, "
                    "or export LLM_API_KEY in your shell environment."
                ),
            )
        if not self.llm_model.strip():
            raise ConfigError(
                "LLM_MODEL is not configured.",
                hint="Set LLM_MODEL in your .env file (e.g., LLM_MODEL=gpt-4o-mini).",
            )
        if self.chunk_size < 500:
            raise ConfigError("SMARTCLI_CHUNK_SIZE must be at least 500 characters.")
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ConfigError("SMARTCLI_CHUNK_OVERLAP must be >= 0 and smaller than SMARTCLI_CHUNK_SIZE.")


def _parse_int(env_name: str, default: int) -> int:
    raw = os.getenv(env_name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"Environment variable {env_name} must be an integer, got '{raw}'.") from exc


def load_settings(env_file: Path | None = None) -> Settings:
    """Load settings from .env (if present) and environment variables."""
    if env_file is not None:
        load_dotenv(dotenv_path=env_file, override=False)
    else:
        load_dotenv(override=False)

    base_url_raw = os.getenv("LLM_BASE_URL", "").strip()
    return Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "openai").strip().lower() or "openai",
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        llm_base_url=base_url_raw if base_url_raw else None,
        chunk_size=_parse_int("SMARTCLI_CHUNK_SIZE", 6000),
        chunk_overlap=_parse_int("SMARTCLI_CHUNK_OVERLAP", 400),
        request_timeout=_parse_int("SMARTCLI_REQUEST_TIMEOUT", 60),
        max_retries=_parse_int("SMARTCLI_MAX_RETRIES", 2),
        max_upload_mb=_parse_int("SMARTCLI_MAX_UPLOAD_MB", 25),
    )
