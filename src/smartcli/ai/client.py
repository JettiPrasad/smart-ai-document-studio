"""AI client factory for Smart Assistant CLI."""

from __future__ import annotations

from smartcli.ai.provider import LLMProvider, OpenAICompatibleProvider
from smartcli.config import Settings, load_settings
from smartcli.utils.errors import ConfigError


GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


def get_llm_provider(settings: Settings | None = None) -> LLMProvider:
    """Instantiate the configured LLM provider after validating credentials."""
    cfg = settings or load_settings()
    cfg.validate_for_ai()

    if cfg.llm_provider in {"openai", "openai-compatible", "azure-openai", "custom"}:
        return OpenAICompatibleProvider(
            api_key=cfg.llm_api_key,
            model=cfg.llm_model,
            base_url=cfg.llm_base_url,
            timeout=cfg.request_timeout,
            max_retries=cfg.max_retries,
        )

    if cfg.llm_provider in {"google", "gemini"}:
        return OpenAICompatibleProvider(
            api_key=cfg.llm_api_key,
            model=cfg.llm_model,
            base_url=cfg.llm_base_url or GEMINI_OPENAI_BASE_URL,
            timeout=cfg.request_timeout,
            max_retries=cfg.max_retries,
        )

    raise ConfigError(
        f"Unsupported LLM_PROVIDER '{cfg.llm_provider}'.",
        hint="Set LLM_PROVIDER=openai (with optional LLM_BASE_URL) or LLM_PROVIDER=google.",
    )
