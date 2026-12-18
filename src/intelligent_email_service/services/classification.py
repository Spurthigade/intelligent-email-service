from datetime import datetime

from intelligent_email_service.llm.structured import StructuredLLMClient
from intelligent_email_service.models.classification import Classification, Topic
from intelligent_email_service.models.dynamic import create_classification_model
from intelligent_email_service.models.email import Email
from intelligent_email_service.prompts.classification import (
    CLASSIFICATION_PROMPT_KEY,
    build_classification_messages,
    classification_shots,
)
from intelligent_email_service.prompts.examples import with_examples

__all__ = ["CLASSIFICATION_PROMPT_KEY", "ClassificationService"]


class ClassificationService:
    def __init__(
        self, structured_client: StructuredLLMClient, temperature: float = 0.1
    ) -> None:
        self.structured_client = structured_client
        self.temperature = temperature

    async def classify(
        self, first_email: Email, topics: list[Topic], *, reference_time: datetime
    ) -> Classification:
        """Raises LLMError when no valid Classification can be produced."""
        response_model = create_classification_model(
            tuple(topic.name for topic in topics)
        )
        result = await self.structured_client.generate(
            with_examples(
                build_classification_messages(first_email, topics, reference_time),
                classification_shots(topics),
            ),
            response_model,
            temperature=self.temperature,
        )
        return Classification(topic=result.data.topic, priority=result.data.priority)
