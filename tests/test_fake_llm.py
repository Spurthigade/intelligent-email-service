import pytest

from intelligent_email_service.llm.exceptions import LLMConnectionError
from intelligent_email_service.models.llm import ChatMessage


def chat(kind: str) -> list[ChatMessage]:
    return [
        ChatMessage(role="system", content=f"You are a {kind} assistant."),
        ChatMessage(role="user", content="Email"),
    ]


async def test_replies_are_scripted_per_prompt_type_and_the_last_one_repeats(llm):
    llm.script("summary", "first", "second")
    llm.script("reply", "draft")

    replies = [
        (await llm.chat(chat("summary"))).content,
        (await llm.chat(chat("reply"))).content,
        (await llm.chat(chat("summary"))).content,
        (await llm.chat(chat("summary"))).content,
    ]

    assert replies == ["first", "draft", "second", "second"]
    assert len(llm.calls) == 4


async def test_a_scripted_error_is_raised(llm):
    llm.script("summary", LLMConnectionError("model unreachable"))

    with pytest.raises(LLMConnectionError):
        await llm.chat(chat("summary"))


async def test_an_unscripted_prompt_fails_loudly(llm):
    with pytest.raises(AssertionError, match="No scripted reply"):
        await llm.chat(chat("summary"))
