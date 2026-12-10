from datetime import datetime, timezone

from intelligent_email_service.llm.structured import (
    StructuredLLMClient,
)
from intelligent_email_service.models.classification import (
    EmailClassification,
)
from intelligent_email_service.models.dynamic import (
    create_classification_output_model,
)
from intelligent_email_service.models.email import Email
from intelligent_email_service.models.llm import (
    StructuredLLMResponse,
)
from intelligent_email_service.prompts.classification import (
    build_classification_messages,
)
from intelligent_email_service.services.topic_service import (
    TopicService,
)


class ClassificationService:

    def __init__(
        self,
        structured_client: StructuredLLMClient,
        topic_service: TopicService,
        temperature: float = 0.1,
    ) -> None:

        self.structured_client = structured_client
        self.topic_service = topic_service
        self.temperature = temperature

        topic_names = tuple(
            sorted(topic_service.get_topic_names())
        )

        self.response_model = (
            create_classification_output_model(topic_names)
        )

    def classify(
        self,
        email: Email,
        *,
        reference_time: datetime | None = None,
    ) -> StructuredLLMResponse[EmailClassification]:

        if reference_time is None:
            reference_time = datetime.now(timezone.utc)

        messages = build_classification_messages(
            email=email,
            topics=self.topic_service.get_topics(),
            reference_time=reference_time,
        )

        result = self.structured_client.generate(
            messages=messages,
            response_model=self.response_model,
            temperature=self.temperature,
        )

        classification = EmailClassification(
            email_id=email.id,
            **result.data.model_dump(),
        )

        return StructuredLLMResponse[EmailClassification](
            data=classification,
            response=result.response,
            previous_responses=result.previous_responses,
        )