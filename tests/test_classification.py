from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from intelligent_email_service.models.classification import (
    EmailClassification,
    Priority,
    Topic,
    TopicConfig,
)
from intelligent_email_service.models.email import Email
from intelligent_email_service.models.llm import (
    ChatMessage,
    LLMResponse,
    TokenUsage,
)
from intelligent_email_service.prompts.classification import (
    build_classification_messages,
)
from intelligent_email_service.services.classification import (
    ClassificationService,
)
from intelligent_email_service.services.topic_service import (
    TopicService,
)


class FakeLLMClient:
    def __init__(self) -> None:
        self.last_messages: list[ChatMessage] = []
        self.last_temperature: float | None = None

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.2,
    ) -> LLMResponse:

        self.last_messages = messages
        self.last_temperature = temperature

        return LLMResponse(
            model="fake-model",
            content=(
                "Topic: production_incident\n"
                "Priority: critical\n"
                "Explanation: Active production outage."
            ),
            usage=TokenUsage(
                input_tokens=100,
                output_tokens=20,
            ),
            latency_ms=10,
            finish_reason="stop",
        )


@pytest.fixture
def email() -> Email:
    return Email(
        id="email-001",
        thread_id="thread-001",
        sender="manager@example.com",
        recipients=["employee@example.com"],
        subject="Production outage",
        body="The payment service is unavailable.",
        received_at="2026-12-03T09:00:00Z",
    )


@pytest.fixture
def topic_service() -> TopicService:
    config = TopicConfig(
        topics=[
            Topic(
                name="production_incident",
                description="Production outages and incidents.",
            ),
            Topic(
                name="engineering",
                description="Engineering tasks and discussions.",
            ),
            Topic(
                name="other",
                description="Uncategorized emails.",
            ),
        ]
    )

    return TopicService(config)


@pytest.fixture
def reference_time() -> datetime:
    return datetime(
        2026,
        12,
        3,
        12,
        0,
        tzinfo=timezone.utc,
    )


def test_classification_service(
    email,
    topic_service,
    reference_time,
):
    fake_client = FakeLLMClient()

    service = ClassificationService(
        llm_client=fake_client,
        topic_service=topic_service,
        temperature=0.1,
    )

    result = service.classify(
        email,
        reference_time=reference_time,
    )

    assert result.model == "fake-model"
    assert "production_incident" in result.content
    assert result.usage.total_tokens == 120
    assert fake_client.last_temperature == 0.1

    assert len(fake_client.last_messages) == 2
    assert fake_client.last_messages[0].role == "system"
    assert fake_client.last_messages[1].role == "user"


def test_prompt_contains_topics(
    email,
    topic_service,
    reference_time,
):
    messages = build_classification_messages(
        email=email,
        topics=topic_service.get_topics(),
        reference_time=reference_time,
    )

    system_prompt = messages[0].content

    assert "production_incident" in system_prompt
    assert "engineering" in system_prompt
    assert "other" in system_prompt
    assert "PRIORITY RUBRIC" in system_prompt


def test_prompt_contains_email(
    email,
    topic_service,
    reference_time,
):
    messages = build_classification_messages(
        email=email,
        topics=topic_service.get_topics(),
        reference_time=reference_time,
    )

    user_prompt = messages[1].content

    assert email.subject in user_prompt
    assert email.body in user_prompt
    assert email.sender in user_prompt
    assert reference_time.isoformat() in user_prompt


def test_duplicate_topics():
    with pytest.raises(
        ValidationError,
        match="Topic names must be unique",
    ):
        TopicConfig(
            topics=[
                Topic(name="other", description="Fallback"),
                Topic(name="other", description="Duplicate"),
            ]
        )


def test_missing_fallback_topic():
    with pytest.raises(
        ValidationError,
        match="fallback topic",
    ):
        TopicConfig(
            topics=[
                Topic(
                    name="engineering",
                    description="Engineering tasks",
                ),
            ]
        )


def test_topic_membership(topic_service):
    assert topic_service.is_valid_topic("engineering")
    assert not topic_service.is_valid_topic("unknown")


def test_valid_classification():
    result = EmailClassification(
        email_id="email-001",
        topic="production_incident",
        priority="critical",
        explanation="Active outage.",
    )

    assert result.priority is Priority.CRITICAL


@pytest.mark.parametrize(
    "topic_name",
    [
        "engineering",
        "production_incident",
        "finance_2",
    ],
)
def test_valid_topic_names(topic_name):
    topic = Topic(
        name=topic_name,
        description="Test description",
    )

    assert topic.name == topic_name


@pytest.mark.parametrize(
    "topic_name",
    [
        "",
        "Engineering",
        "production incident",
        "2engineering",
        "engineering!",
    ],
)
def test_invalid_topic_names(topic_name):
    with pytest.raises(ValidationError):
        Topic(
            name=topic_name,
            description="Test description",
        )


@pytest.mark.parametrize(
    "priority",
    [
        "critical",
        "high",
        "medium",
        "low",
    ],
)
def test_valid_priorities(priority):
    result = EmailClassification(
        email_id="email-001",
        topic="engineering",
        priority=priority,
        explanation="Test explanation",
    )

    assert result.priority.value == priority


@pytest.mark.parametrize(
    "priority",
    [
        "urgent",
        "extreme",
        "unknown",
        "",
    ],
)
def test_invalid_priorities(priority):
    with pytest.raises(ValidationError):
        EmailClassification(
            email_id="email-001",
            topic="engineering",
            priority=priority,
            explanation="Test explanation",
        )
