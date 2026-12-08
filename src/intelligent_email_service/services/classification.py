from datetime import datetime, timezone

from intelligent_email_service.llm.base import LLMClient
from intelligent_email_service.models.email import Email
from intelligent_email_service.models.llm import LLMResponse
from intelligent_email_service.prompts.classification import (
    build_classification_messages,
)
from intelligent_email_service.services.topic_service import (
    TopicService,
)


class ClassificationService:
    def __init__(
        self,
        llm_client: LLMClient,
        topic_service: TopicService,
        temperature: float = 0.1,
    ) -> None:
        self.llm_client = llm_client
        self.topic_service = topic_service
        self.temperature = temperature

    def classify(
        self,
        email: Email,
        *,
        reference_time: datetime | None = None,
    ) -> LLMResponse:

        if reference_time is None:
            reference_time = datetime.now(timezone.utc)

        topics = self.topic_service.get_topics()

        messages = build_classification_messages(
            email=email,
            topics=topics,
            reference_time=reference_time,
        )

        return self.llm_client.chat(
            messages,
            temperature=self.temperature,
        )
