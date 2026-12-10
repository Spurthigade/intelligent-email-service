import json
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from intelligent_email_service.llm.base import LLMClient
from intelligent_email_service.llm.exceptions import (
    LLMOutputTruncatedError,
    LLMStructuredOutputError,
)
from intelligent_email_service.models.llm import (
    ChatMessage,
    LLMResponse,
    StructuredLLMResponse,
)


T = TypeVar("T", bound=BaseModel)


class StructuredLLMClient:

    def __init__(
        self,
        llm_client: LLMClient,
        max_retries: int = 1,
    ) -> None:

        if max_retries < 0:
            raise ValueError(
                "max_retries must be non-negative"
            )

        self.llm_client = llm_client
        self.max_retries = max_retries

    def generate(
        self,
        messages: list[ChatMessage],
        response_model: type[T],
        *,
        temperature: float = 0.1,
        response_schema: dict[str, Any] | None = None,
    ) -> StructuredLLMResponse[T]:

        schema = (
            response_schema
            if response_schema is not None
            else response_model.model_json_schema()
        )

        current_messages = list(messages)

        previous_responses: list[LLMResponse] = []

        for attempt in range(self.max_retries + 1):

            response = self.llm_client.chat(
                current_messages,
                temperature=temperature,
                response_schema=schema,
            )

            if response.finish_reason == "length":
                raise LLMOutputTruncatedError(
                    "Model reached its output token limit"
                )

            try:
                parsed_output = (
                    response_model.model_validate_json(
                        response.content
                    )
                )

            except ValidationError as exc:

                if attempt == self.max_retries:
                    raise LLMStructuredOutputError(
                        "Generated content failed validation "
                        f"after {attempt + 1} attempts"
                    ) from exc

                previous_responses.append(response)

                feedback = self._format_validation_errors(
                    exc
                )

                current_messages = [
                    *messages,
                    ChatMessage(
                        role="assistant",
                        content=response.content,
                    ),
                    ChatMessage(
                        role="user",
                        content=(
                            "Your previous response failed "
                            "output validation.\n"
                            f"Validation errors:\n{feedback}\n"
                            "Correct the response and return "
                            "only a valid JSON object."
                        ),
                    ),
                ]

                continue

            return StructuredLLMResponse[response_model](
                data=parsed_output,
                response=response,
                previous_responses=previous_responses,
            )

        raise RuntimeError("Unreachable generation state")

    @staticmethod
    def _format_validation_errors(
        error: ValidationError,
    ) -> str:

        errors = [
            {
                "field": ".".join(
                    str(part)
                    for part in item["loc"]
                ),
                "error_type": item["type"],
            }
            for item in error.errors(
                include_input=False,
                include_url=False,
                include_context=False,
            )
        ]

        return json.dumps(errors)