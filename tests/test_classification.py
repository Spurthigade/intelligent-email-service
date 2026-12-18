import json
from datetime import timedelta

import pytest
from pydantic import ValidationError

from intelligent_email_service.llm.exceptions import LLMStructuredOutputError
from intelligent_email_service.llm.structured import StructuredLLMClient
from intelligent_email_service.models.classification import Priority, Topic
from intelligent_email_service.services.classification import (
    CLASSIFICATION_PROMPT_KEY,
    ClassificationService,
)
from tests.support import NOW

TOPICS = [
    Topic(name="receipts", description="Order and payment confirmations."),
    Topic(name="other", description="Anything else."),
]


@pytest.fixture
def service(llm) -> ClassificationService:
    return ClassificationService(StructuredLLMClient(llm))


@pytest.fixture
def first_email(mailbox):
    mailbox.add_email(
        "c1",
        "shop@example.com",
        "Your order",
        "Paid $20 for order 42",
        NOW - timedelta(days=1),
    )
    mailbox.add_email("c1", "me@example.com", "Re: Your order", "Thanks", NOW)
    return mailbox


def reply(topic: str, priority: str, **extra: str) -> str:
    return json.dumps({"topic": topic, "priority": priority, **extra})


async def test_classifies_the_first_email_into_a_topic_and_priority(
    service, llm, first_email
):
    llm.script(CLASSIFICATION_PROMPT_KEY, reply("receipts", "low"))
    conversation = await first_email.get_conversation("c1")

    result = await service.classify(
        conversation.first_email, TOPICS, reference_time=NOW
    )

    assert result.topic == "receipts"
    assert result.priority is Priority.LOW
    [messages] = llm.calls
    system, *_, user = messages
    assert "- receipts: Order and payment confirmations." in system.content
    assert "Paid $20 for order 42" in user.content
    assert "Thanks" not in user.content
    assert NOW.isoformat() in user.content


async def test_three_worked_examples_come_before_the_email(service, llm, first_email):
    llm.script(CLASSIFICATION_PROMPT_KEY, reply("receipts", "low"))
    email = (await first_email.get_conversation("c1")).first_email

    await service.classify(email, TOPICS, reference_time=NOW)

    [messages] = llm.calls
    assert [m.role for m in messages] == ["system", *["user", "assistant"] * 3, "user"]
    answers = [json.loads(m.content) for m in messages if m.role == "assistant"]
    assert all(set(a) == {"topic", "priority"} for a in answers)
    assert "Paid $20 for order 42" in messages[-1].content


async def test_topic_outside_the_given_topics_fails_after_one_retry(
    service, llm, first_email
):
    llm.script(CLASSIFICATION_PROMPT_KEY, reply("invented", "low"))
    email = (await first_email.get_conversation("c1")).first_email

    with pytest.raises(LLMStructuredOutputError):
        await service.classify(email, TOPICS, reference_time=NOW)

    assert len(llm.calls) == 2


@pytest.mark.parametrize(
    "output",
    [
        reply("receipts", "critical"),
        reply("receipts", "low", explanation="Because."),
        "not json",
    ],
)
async def test_invalid_outputs_are_rejected(service, llm, first_email, output):
    llm.script(CLASSIFICATION_PROMPT_KEY, output)
    email = (await first_email.get_conversation("c1")).first_email

    with pytest.raises(LLMStructuredOutputError):
        await service.classify(email, TOPICS, reference_time=NOW)


async def test_retry_feedback_lets_the_model_correct_itself(service, llm, first_email):
    llm.script(
        CLASSIFICATION_PROMPT_KEY, reply("receipts", "urgent"), reply("other", "high")
    )
    email = (await first_email.get_conversation("c1")).first_email

    result = await service.classify(email, TOPICS, reference_time=NOW)

    assert (result.topic, result.priority) == ("other", Priority.HIGH)
    assert "failed output validation" in llm.calls[1][-1].content


def test_priority_has_exactly_three_levels():
    assert [p.value for p in Priority] == ["high", "medium", "low"]


@pytest.mark.parametrize("name", ["receipts", "finance_2", "a"])
def test_valid_topic_names(name):
    assert Topic(name=name, description="Test").name == name


@pytest.mark.parametrize("name", ["", "Receipts", "two words", "2fa", "bad!", "a" * 51])
def test_invalid_topic_names(name):
    with pytest.raises(ValidationError):
        Topic(name=name, description="Test")
