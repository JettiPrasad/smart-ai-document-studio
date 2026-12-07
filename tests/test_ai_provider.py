"""Tests for AI provider error handling, JSON parsing, and API key security."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

try:
    import httpx
except ImportError:  # openai>=3 uses httpx2
    import httpx2 as httpx
import openai
import pytest

from smartcli.ai.client import GEMINI_OPENAI_BASE_URL, get_llm_provider
from smartcli.ai.provider import OpenAICompatibleProvider, extract_json_object
from smartcli.config import Settings
from smartcli.utils.errors import AIProviderError, ConfigError


def test_missing_api_key_raises_config_error_without_leaking() -> None:
    settings = Settings(llm_api_key="your_api_key_here", llm_model="gpt-4o-mini")
    with pytest.raises(ConfigError, match="LLM_API_KEY is missing"):
        settings.validate_for_ai()

    secret_settings = Settings(llm_api_key="sk-super-secret-12345")
    assert "sk-super-secret-12345" not in repr(secret_settings)


def test_extract_json_object_handles_fences_and_malformed_json() -> None:
    fenced = 'Here is the result:\n```json\n{"company": "Acme"}\n```'
    assert extract_json_object(fenced) == {"company": "Acme"}

    with pytest.raises(AIProviderError, match="non-JSON"):
        extract_json_object("This is plain text without any braces.")


def test_openai_provider_maps_auth_rate_limit_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    dummy_request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    dummy_response = httpx.Response(401, request=dummy_request)

    provider = OpenAICompatibleProvider(api_key="sk-test", model="gpt-4o-mini", timeout=5, max_retries=0)

    # AuthenticationError
    mock_create = MagicMock(
        side_effect=openai.AuthenticationError("Invalid key", response=dummy_response, body=None)
    )
    monkeypatch.setattr(provider._client.chat.completions, "create", mock_create)
    with pytest.raises(AIProviderError, match="Authentication failed"):
        provider.complete("sys", "usr")

    # RateLimitError
    rate_resp = httpx.Response(429, request=dummy_request)
    mock_create.side_effect = openai.RateLimitError("Too many requests", response=rate_resp, body=None)
    with pytest.raises(AIProviderError, match="rate limit"):
        provider.complete("sys", "usr")

    # APITimeoutError
    mock_create.side_effect = openai.APITimeoutError(request=dummy_request)
    with pytest.raises(AIProviderError, match="timed out"):
        provider.complete("sys", "usr")

    # Empty choices
    mock_create.side_effect = None
    mock_create.return_value = SimpleNamespace(choices=[])
    with pytest.raises(AIProviderError, match="no choices"):
        provider.complete("sys", "usr")


def test_gemini_openai_compatible_configuration_and_bearer_auth() -> None:
    settings = Settings(
        llm_provider="openai",
        llm_api_key="AIza-fake-gemini-key",
        llm_model="gemini-4-hydrogen",
        llm_base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
    )
    provider = get_llm_provider(settings)
    assert isinstance(provider, OpenAICompatibleProvider)
    assert provider.model_name == "gemini-4-hydrogen"
    assert str(provider._client.base_url) == GEMINI_OPENAI_BASE_URL
    assert provider._client.api_key == "AIza-fake-gemini-key"
    # Verify OpenAI SDK constructs the chat completions path and Bearer auth header
    built = provider._client._build_request(
        openai._models.FinalRequestOptions(
            method="post",
            url="/chat/completions",
            json_data={"model": "gemini-4-hydrogen", "messages": []},
        )
    )
    assert str(built.url) == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert built.headers["authorization"] == "Bearer AIza-fake-gemini-key"
    assert "AIza-fake-gemini-key" not in repr(settings)


def test_google_provider_alias_defaults_to_gemini_endpoint() -> None:
    settings = Settings(
        llm_provider="google",
        llm_api_key="AIza-fake-gemini-key",
        llm_model="gemini-4-hydrogen",
        llm_base_url=None,
    )
    provider = get_llm_provider(settings)
    assert isinstance(provider, OpenAICompatibleProvider)
    assert str(provider._client.base_url) == GEMINI_OPENAI_BASE_URL
    assert provider.model_name == "gemini-4-hydrogen"
