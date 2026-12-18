class LLMError(Exception):
    """Base exception for LLM-related failures."""


class LLMConnectionError(LLMError):
    """Failed to communicate with the LLM provider."""


class LLMTimeoutError(LLMError):
    """The LLM request exceeded its configured timeout."""


class LLMResponseError(LLMError):
    """The LLM provider returned an invalid response."""


class LLMTemporaryError(LLMResponseError):
    """The provider is rate limiting or failing for now (HTTP 429 or 5xx)."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class LLMModelNotFoundError(LLMResponseError):
    """The provider has no model with the configured name."""


class LLMStructuredOutputError(LLMError):
    """The generated content failed output validation."""


class LLMOutputTruncatedError(LLMStructuredOutputError):
    """Generation ended before the output was completed."""


class LLMAuthenticationError(LLMError):
    """The provider rejected the API key."""
