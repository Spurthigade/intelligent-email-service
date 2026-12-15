class LLMError(Exception):
    """Base exception for LLM-related failures."""


class LLMConnectionError(LLMError):
    """Failed to communicate with the LLM provider."""


class LLMTimeoutError(LLMError):
    """The LLM request exceeded its configured timeout."""


class LLMResponseError(LLMError):
    """The LLM provider returned an invalid response."""


class LLMStructuredOutputError(LLMError):
    """The generated content failed output validation."""


class LLMOutputTruncatedError(LLMStructuredOutputError):
    """Generation ended before the output was completed."""


class LLMAuthenticationError(LLMError):
    """The provider rejected the API key."""
