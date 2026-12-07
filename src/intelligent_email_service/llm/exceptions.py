class LLMError(Exception):
    """Base exception for LLM-related failures."""


class LLMConnectionError(LLMError):
    """Failed to communicate with the LLM provider."""


class LLMTimeoutError(LLMError):
    """The LLM request exceeded its configured timeout."""


class LLMResponseError(LLMError):
    """The LLM provider returned an invalid response."""
