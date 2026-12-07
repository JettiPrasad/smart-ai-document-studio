"""Custom exception hierarchy for Smart Assistant CLI."""

from __future__ import annotations


class SmartCLIError(Exception):
    """Base exception for all user-facing SmartCLI errors."""

    exit_code: int = 1

    def __init__(self, message: str, hint: str | None = None, exit_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint
        if exit_code is not None:
            self.exit_code = exit_code


class ConfigError(SmartCLIError):
    """Raised when configuration or API credentials are missing or invalid."""

    exit_code = 2


class DocumentError(SmartCLIError):
    """Raised when a document cannot be read, parsed, or is empty/unsupported."""

    exit_code = 3


class ScannedPDFError(DocumentError):
    """Raised when a PDF appears to be image-only / scanned and requires OCR."""

    exit_code = 4


class AIProviderError(SmartCLIError):
    """Raised when the LLM provider returns an error, times out, or produces invalid output."""

    exit_code = 5


class ValidationError(SmartCLIError):
    """Raised when user inputs, schemas, or output paths fail validation."""

    exit_code = 6
