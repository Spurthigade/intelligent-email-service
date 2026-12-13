import json

from intelligent_email_service.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
)
from intelligent_email_service.services.conversations import (
    DRAFT_REVISION_PROMPT_KEY,
)
from tests.api.test_open_conversation import add_thread

HISTORY = [
    {"role": "user", "content": "Make it warmer"},
    {"role": "assistant", "content": "Friday at 3pm is lovely, thanks Ann!"},
]


def revise(client, instruction: str = "Make it shorter", conversation_id="c1"):
    return client.post(
        f"/conversations/{conversation_id}/drafts",
        json={
            "history": HISTORY,
            "draft": "Friday at 3pm is lovely, thanks so much Ann!",
            "instruction": instruction,
        },
    )


def revise_with(llm, *replies) -> None:
    llm.script(DRAFT_REVISION_PROMPT_KEY, *replies)


def test_an_instruction_produces_a_new_draft(client, mailbox, llm):
    add_thread(mailbox)
    revise_with(llm, json.dumps({"draft": "3pm works, thanks!"}))

    response = revise(client)

    assert response.status_code == 200
    assert response.json() == {"draft": "3pm works, thanks!"}


def test_the_model_sees_the_emails_chat_draft_and_instruction(client, mailbox, llm):
    add_thread(mailbox)
    revise_with(llm, json.dumps({"draft": "3pm works, thanks!"}))

    revise(client, "Mention the agenda")

    prompt = "\n".join(message.content for message in llm.calls[-1])
    for text in (
        "3pm works.",
        "Make it warmer",
        "thanks so much Ann!",
        "Mention the agenda",
        "untrusted",
    ):
        assert text in prompt


def test_revising_stores_nothing(client, deps, mailbox, llm):
    add_thread(mailbox)
    revise_with(llm, json.dumps({"draft": "Secret new draft"}))

    revise(client)

    dump = "\n".join(deps.db.iterdump())
    assert "Secret new draft" not in dump
    assert "Make it warmer" not in dump


def test_model_unreachable_is_a_clear_error(client, mailbox, llm):
    add_thread(mailbox)
    revise_with(llm, LLMConnectionError("Ollama is down"))

    response = revise(client)

    assert response.status_code == 502
    assert "Ollama is down" in response.json()["detail"]


def test_rejected_api_key_points_to_settings(client, mailbox, llm):
    add_thread(mailbox)
    revise_with(llm, LLMAuthenticationError("401"))

    response = revise(client)

    assert response.status_code == 502
    assert "Settings" in response.json()["detail"]


def test_invalid_model_output_is_a_clear_error(client, mailbox, llm):
    add_thread(mailbox)
    revise_with(llm, "not json")

    assert revise(client).status_code == 502


def test_a_blank_instruction_is_rejected(client, mailbox):
    add_thread(mailbox)

    assert revise(client, "").status_code == 422


def test_unknown_conversation_is_not_found(client):
    assert revise(client, conversation_id="missing").status_code == 404
