from pydantic import BaseModel, Field

from intelligent_email_service.llm.structured import StructuredLLMClient
from intelligent_email_service.models.digest import DigestEntry
from intelligent_email_service.models.email import Email
from intelligent_email_service.prompts.examples import with_examples
from intelligent_email_service.prompts.trash_digest import (
    TRASH_DIGEST_PROMPT_KEY,
    build_trash_digest_messages,
    trash_digest_shots,
)

__all__ = ["TRASH_DIGEST_PROMPT_KEY", "TrashDigestWriter", "fallback_entry"]

MAX_SUMMARY_LENGTH = 400
FALLBACK_SUMMARY = "Summary unavailable."


class _Summary(BaseModel):
    summary: str = Field(min_length=1, max_length=MAX_SUMMARY_LENGTH)


class TrashDigestWriter:
    def __init__(
        self, structured_client: StructuredLLMClient, temperature: float = 0.1
    ) -> None:
        self.structured_client = structured_client
        self.temperature = temperature

    async def entry_for(self, email: Email) -> DigestEntry:
        """Raises LLMError when no valid summary can be produced."""
        messages = with_examples(
            build_trash_digest_messages(email), trash_digest_shots()
        )
        result = await self.structured_client.generate(
            messages, _Summary, temperature=self.temperature
        )
        return DigestEntry(
            sender=email.sender,
            subject=email.subject,
            received_at=email.received_at,
            summary=result.data.summary,
        )


def fallback_entry(email: Email) -> DigestEntry:
    """The entry recorded when no summary can be produced for `email`."""
    return DigestEntry(
        sender=email.sender,
        subject=email.subject,
        received_at=email.received_at,
        summary=FALLBACK_SUMMARY,
    )
