"""Replaceable LLM provider abstraction and OpenAI-compatible implementation."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any

import openai
from openai import OpenAI

from smartcli.utils.errors import AIProviderError


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from raw model output, stripping markdown code fences if present."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        # Attempt to locate the outermost JSON object if extra prose surrounded it
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError:
                raise AIProviderError(
                    f"Model returned malformed JSON: {exc}",
                    hint="Try again or use a model with stronger JSON adherence.",
                ) from exc
        else:
            raise AIProviderError(
                f"Model returned non-JSON response: {exc}",
                hint="Try again or use a model with stronger JSON adherence.",
            ) from exc

    if not isinstance(parsed, dict):
        raise AIProviderError("Expected a JSON object from the model, but received a different JSON type.")
    return parsed


class LLMProvider(ABC):
    """Abstract interface for LLM providers."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return the configured model identifier."""

    @abstractmethod
    def complete(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        """Generate a text completion from system and user prompts."""

    def complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Generate and parse a JSON object completion."""
        raw = self.complete(system_prompt=system_prompt, user_prompt=user_prompt, json_mode=True)
        return extract_json_object(raw)


class OpenAICompatibleProvider(LLMProvider):
    """OpenAI and OpenAI-compatible API provider."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str | None = None,
        timeout: int = 60,
        max_retries: int = 2,
    ) -> None:
        self._model = model
        self._client = OpenAI(
            api_key=api_key,
            base_url=base_url or None,
            timeout=float(timeout),
            max_retries=max_retries,
        )

    @property
    def model_name(self) -> str:
        return self._model

    def complete(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1 if json_mode else 0.2,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        try:
            response = self._client.chat.completions.create(**kwargs)
        except openai.BadRequestError as exc:
            # Some OpenAI-compatible endpoints do not support response_format=json_object
            if json_mode and "response_format" in str(exc).lower():
                kwargs.pop("response_format", None)
                try:
                    response = self._client.chat.completions.create(**kwargs)
                except Exception as retry_exc:
                    raise self._map_exception(retry_exc) from retry_exc
            else:
                raise self._map_exception(exc) from exc
        except Exception as exc:
            raise self._map_exception(exc) from exc

        choices = getattr(response, "choices", None)
        if not choices:
            raise AIProviderError("LLM provider returned an empty response with no choices.")

        content = getattr(choices[0].message, "content", None)
        if not content or not content.strip():
            raise AIProviderError("LLM provider returned empty message content.")

        return content.strip()

    @staticmethod
    def _map_exception(exc: Exception) -> AIProviderError:
        if isinstance(exc, openai.AuthenticationError):
            return AIProviderError(
                "Authentication failed with the AI provider.",
                hint="Verify that LLM_API_KEY in your .env file is valid and active.",
            )
        if isinstance(exc, openai.PermissionDeniedError):
            return AIProviderError(
                "Permission denied by the AI provider.",
                hint="Verify your API key permissions and that the configured model is enabled for your account.",
            )
        if isinstance(exc, openai.NotFoundError):
            return AIProviderError(
                f"AI provider endpoint or model not found: {exc}",
                hint="Check LLM_MODEL and LLM_BASE_URL in your .env file.",
            )
        if isinstance(exc, openai.RateLimitError):
            return AIProviderError(
                "AI provider rate limit or quota exceeded.",
                hint="Wait a moment and retry, or check your API billing/quota.",
            )
        if isinstance(exc, openai.APITimeoutError):
            return AIProviderError(
                "AI provider request timed out.",
                hint="Increase SMARTCLI_REQUEST_TIMEOUT in .env or try a smaller chunk size.",
            )
        if isinstance(exc, openai.APIConnectionError):
            return AIProviderError(
                "Could not connect to the AI provider.",
                hint="Check your internet connection and LLM_BASE_URL setting.",
            )
        if isinstance(exc, openai.APIError):
            return AIProviderError(f"AI provider API error: {exc}")
        return AIProviderError(f"Unexpected AI provider failure: {exc}")
