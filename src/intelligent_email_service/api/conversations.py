from fastapi import APIRouter, HTTPException

from intelligent_email_service.api.deps import Deps
from intelligent_email_service.mailbox.base import (
    ConversationNotFoundError,
    MailboxAuthError,
    MailboxError,
)
from intelligent_email_service.services.conversations import (
    OpenedConversation,
    open_conversation,
)

router = APIRouter()


@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, deps: Deps) -> OpenedConversation:
    try:
        return await open_conversation(deps.db, deps.mailbox, deps.llm, conversation_id)
    except ConversationNotFoundError:
        raise HTTPException(
            404, "This Conversation is no longer in the Mailbox."
        ) from None
    except MailboxAuthError as exc:
        raise HTTPException(401, str(exc)) from None
    except MailboxError as exc:
        raise HTTPException(502, f"Couldn't open the Conversation: {exc}") from None
