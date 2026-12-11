from typing import Any

import httpx

from intelligent_email_service.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
    LLMResponseError,
    LLMTimeoutError,
)

UNSUPPORTED_STRICT_KEYWORDS = {
    "default",
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "minItems",
    "maxItems",
}


async def post_json(
    http_client: httpx.AsyncClient,
    path: str,
    payload: dict[str, Any],
    *,
    headers: dict[str, str],
    provider: str,
) -> Any:
    try:
        response = await http_client.post(path, json=payload, headers=headers)
        response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise LLMTimeoutError(f"{provider} request timed out") from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status in (401, 403):
            raise LLMAuthenticationError(
                f"{provider} rejected the API key (HTTP {status})"
            ) from None
        raise LLMResponseError(f"{provider} returned HTTP {status}") from None
    except httpx.RequestError as exc:
        raise LLMConnectionError(f"Failed to communicate with {provider}") from exc
    try:
        return response.json()
    except ValueError as exc:
        raise LLMResponseError(f"Invalid {provider} response") from exc


def to_strict_schema(schema: Any) -> Any:
    """Adapt a pydantic JSON schema to the providers' strict structured outputs."""
    if isinstance(schema, list):
        return [to_strict_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    strict = {
        key: to_strict_schema(value)
        for key, value in schema.items()
        if key not in UNSUPPORTED_STRICT_KEYWORDS
    }
    if "properties" in strict:
        strict["properties"] = {
            name: to_strict_schema(value)
            for name, value in schema["properties"].items()
        }
        strict["required"] = list(strict["properties"])
        strict["additionalProperties"] = False
    return strict
