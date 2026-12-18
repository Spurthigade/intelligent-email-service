import asyncio
import base64
import html
import time
from collections import deque
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from email.message import EmailMessage, Message
from email.policy import default as default_policy
from email.utils import getaddresses
from html.parser import HTMLParser
from typing import Any

import httpx

from intelligent_email_service.auth.google import OAuthError
from intelligent_email_service.auth.session import (
    AuthRequiredError,
    AuthSession,
    GoogleNotConfiguredError,
)
from intelligent_email_service.mailbox.base import (
    ConversationNotFoundError,
    MailboxAuthError,
    MailboxError,
)
from intelligent_email_service.models.email import (
    Conversation,
    Email,
    Recipients,
    reply_recipients,
)

GMAIL_BASE_URL = "https://gmail.googleapis.com/gmail/v1/users/me"
REPLY_HEADERS = ["From", "To", "Cc", "Reply-To", "Subject", "Message-ID", "References"]
REAUTH_MESSAGE = "Google rejected the saved login; sign in again"
AUTH_REASONS = {"authError", "insufficientPermissions"}
RATE_LIMIT_REASONS = {"rateLimitExceeded", "userRateLimitExceeded"}
BACKOFF_SECONDS = (1, 2, 4)
QUOTA_UNITS_PER_MINUTE = 5000
MESSAGES_LIST_UNITS = 5
MESSAGES_SEND_UNITS = 100
THREADS_GET_UNITS = 40
THREADS_GET_FULL_UNITS = 120
THREADS_TRASH_UNITS = 20
THREADS_MODIFY_UNITS = 10
GET_PROFILE_UNITS = 1


class GmailMailbox:
    """The user's Gmail as the Mailbox, over the Gmail REST API."""

    def __init__(
        self,
        auth: AuthSession,
        http: httpx.AsyncClient,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        quota_units_per_minute: int = QUOTA_UNITS_PER_MINUTE,
    ) -> None:
        self._auth = auth
        self._http = http
        self._sleep = sleep
        self._quota = _QuotaWindow(quota_units_per_minute, monotonic, sleep)
        self._address: str | None = None

    async def list_conversation_ids(self, *, since: datetime) -> list[str]:
        params = {
            "includeSpamTrash": "true",
            "q": f"after:{int(since.timestamp()) - 1} -in:trash -in:drafts",
            "maxResults": "500",
        }
        ids: dict[str, None] = {}
        while True:
            page = await self._request(
                "GET", "/messages", MESSAGES_LIST_UNITS, params=params
            )
            for message in page.get("messages", []):
                ids[message["threadId"]] = None
            if "nextPageToken" not in page:
                return list(ids)
            params = {**params, "pageToken": page["nextPageToken"]}

    async def get_conversation(self, conversation_id: str) -> Conversation:
        messages = await self._thread_messages(
            conversation_id, THREADS_GET_FULL_UNITS, {"format": "full"}
        )
        emails = [_to_email(message, conversation_id) for message in messages]
        emails.sort(key=lambda email: email.received_at)
        return Conversation(id=conversation_id, emails=emails)

    async def trash_conversation(self, conversation_id: str) -> None:
        await self._request(
            "POST", f"/threads/{conversation_id}/trash", THREADS_TRASH_UNITS
        )

    async def send_reply(
        self, conversation_id: str, body: str, *, reply_all: bool
    ) -> None:
        messages = await self._thread_messages(
            conversation_id,
            THREADS_GET_UNITS,
            {"format": "metadata", "metadataHeaders": REPLY_HEADERS},
        )
        latest = max(messages, key=lambda m: int(m["internalDate"]))
        recipients = reply_recipients(
            _with_named_recipients(latest, conversation_id),
            await self.own_address(),
            reply_all=reply_all,
        )
        reply = _build_reply(_headers(latest), body, recipients)
        raw = base64.urlsafe_b64encode(reply.as_bytes()).decode()
        payload = {"raw": raw, "threadId": conversation_id}
        await self._request(
            "POST", "/messages/send", MESSAGES_SEND_UNITS, backoff=(), json=payload
        )

    async def mark_read(self, conversation_id: str) -> None:
        await self._request(
            "POST",
            f"/threads/{conversation_id}/modify",
            THREADS_MODIFY_UNITS,
            json={"removeLabelIds": ["UNREAD"]},
        )

    async def own_address(self) -> str:
        if self._address is None:
            profile = await self._request("GET", "/profile", GET_PROFILE_UNITS)
            self._address = profile["emailAddress"].lower()
        return self._address

    async def _thread_messages(
        self, conversation_id: str, quota_units: int, params: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """The thread's messages without drafts; raises if none are left."""
        thread = await self._request(
            "GET", f"/threads/{conversation_id}", quota_units, params=params
        )
        messages = [
            message
            for message in thread.get("messages", [])
            if "DRAFT" not in message.get("labelIds", [])
        ]
        if not messages:
            raise ConversationNotFoundError(conversation_id)
        return messages

    async def _request(
        self,
        method: str,
        path: str,
        quota_units: int,
        *,
        backoff: tuple[float, ...] = BACKOFF_SECONDS,
        **kwargs: Any,
    ) -> Any:
        """Calls Gmail; `quota_units` is the method's cost on Gmail's quota page.

        Sending passes an empty `backoff`: a retry could send the reply twice.
        """
        request = (method, path, quota_units, kwargs)
        response = await self._send(*request)
        if response.status_code == 401:
            response = await self._send(*request, force_refresh=True)
        for delay in backoff:
            if not _is_retryable(response):
                break
            await self._sleep(delay)
            response = await self._send(*request)
        if response.is_success:
            return response.json() if response.content else {}
        raise await self._error(response)

    async def _send(
        self,
        method: str,
        path: str,
        quota_units: int,
        kwargs: dict[str, Any],
        force_refresh: bool = False,
    ) -> httpx.Response:
        try:
            token = await self._auth.access_token(force_refresh=force_refresh)
        except AuthRequiredError:
            raise MailboxAuthError(REAUTH_MESSAGE) from None
        except GoogleNotConfiguredError:
            raise MailboxError("Google sign-in is not configured") from None
        except OAuthError as error:
            message = f"Couldn't refresh the Google login ({error.code})"
            raise MailboxError(message) from error
        await self._quota.acquire(quota_units)
        try:
            return await self._http.request(
                method,
                GMAIL_BASE_URL + path,
                headers={"Authorization": f"Bearer {token}"},
                **kwargs,
            )
        except httpx.HTTPError as error:
            raise MailboxError("Couldn't reach Gmail") from error

    async def _error(self, response: httpx.Response) -> MailboxError:
        status = response.status_code
        reason, message = _error_details(response)
        if status == 401 or reason in AUTH_REASONS:
            await self._auth.reject_login()
            return MailboxAuthError(REAUTH_MESSAGE)
        if status == 404:
            return ConversationNotFoundError(message)
        if _is_retryable(response):
            if status == 429 or reason in RATE_LIMIT_REASONS:
                return MailboxError("Gmail rate limit exceeded; try again later")
            return MailboxError(f"Gmail is unavailable (HTTP {status})")
        return MailboxError(f"Gmail error (HTTP {status}): {message}")


class _QuotaWindow:
    """Spends Gmail quota units within a rolling minute, waiting when it's used up."""

    def __init__(
        self,
        units_per_minute: int,
        monotonic: Callable[[], float],
        sleep: Callable[[float], Awaitable[None]],
    ) -> None:
        self._budget = units_per_minute
        self._monotonic = monotonic
        self._sleep = sleep
        self._spent: deque[tuple[float, int]] = deque()

    async def acquire(self, units: int) -> None:
        while True:
            now = self._monotonic()
            while self._spent and self._spent[0][0] <= now - 60:
                self._spent.popleft()
            if sum(spent for _, spent in self._spent) + units <= self._budget:
                self._spent.append((now, units))
                return
            await self._sleep(self._spent[0][0] + 60 - now)


def _error_details(response: httpx.Response) -> tuple[str, str]:
    try:
        error = response.json()["error"]
        reasons = [e.get("reason", "") for e in error.get("errors", [])]
        return (reasons[0] if reasons else "", error.get("message", ""))
    except (ValueError, KeyError, TypeError, AttributeError):
        return ("", response.reason_phrase)


def _is_retryable(response: httpx.Response) -> bool:
    if response.status_code in (429, 500, 502, 503, 504):
        return True
    return (
        response.status_code == 403
        and _error_details(response)[0] in RATE_LIMIT_REASONS
    )


def _headers(message: dict[str, Any]) -> dict[str, str]:
    return {
        header["name"].lower(): str(
            default_policy.header_factory(header["name"], header["value"])
        )
        for header in message["payload"].get("headers", [])
    }


def _addresses(value: str) -> list[str]:
    return [address for _, address in getaddresses([value]) if address]


def _with_named_recipients(message: dict[str, Any], conversation_id: str) -> Email:
    """The Email with To and Cc kept as headers, so a reply keeps display names."""
    headers = _headers(message)
    return _to_email(message, conversation_id).model_copy(
        update={"to": [headers.get("to", "")], "cc": [headers.get("cc", "")]}
    )


def _build_reply(
    latest: dict[str, str], body: str, recipients: Recipients
) -> EmailMessage:
    to, cc = recipients.to, recipients.cc
    subject = latest.get("subject", "")
    if not subject.lower().startswith("re:"):
        subject = f"Re: {subject}"
    reply = EmailMessage()
    reply["To"] = ", ".join(to)
    if cc:
        reply["Cc"] = ", ".join(cc)
    reply["Subject"] = subject
    message_id = latest.get("message-id")
    if message_id:
        reply["In-Reply-To"] = message_id
        reply["References"] = f"{latest.get('references', '')} {message_id}".strip()
    reply.set_content(body)
    return reply


def _to_email(message: dict[str, Any], conversation_id: str) -> Email:
    headers = _headers(message)
    received_ms = int(message["internalDate"])
    labels = message.get("labelIds", [])
    return Email(
        id=message["id"],
        conversation_id=conversation_id,
        sender=headers.get("from", ""),
        reply_to=headers.get("reply-to"),
        to=_addresses(headers.get("to", "")),
        cc=_addresses(headers.get("cc", "")),
        subject=headers.get("subject", ""),
        body=_body(message["payload"]),
        snippet=html.unescape(message.get("snippet", "")),
        received_at=datetime.fromtimestamp(received_ms / 1000, UTC),
        trashed="TRASH" in labels,
        unread="UNREAD" in labels,
    )


def _body(payload: dict[str, Any]) -> str:
    plain = _find_part(payload, "text/plain")
    if plain is not None:
        return _decode(plain).strip()
    rich = _find_part(payload, "text/html")
    return _html_to_text(_decode(rich)) if rich is not None else ""


def _find_part(part: dict[str, Any], mime_type: str) -> dict[str, Any] | None:
    if part.get("filename") or part.get("body", {}).get("attachmentId"):
        return None
    if part.get("mimeType") == mime_type and part.get("body", {}).get("data"):
        return part
    for child in part.get("parts", []):
        found = _find_part(child, mime_type)
        if found is not None:
            return found
    return None


def _decode(part: dict[str, Any]) -> str:
    data = part["body"]["data"]
    raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    content_type = Message()
    for header in part.get("headers", []):
        if header["name"].lower() == "content-type":
            content_type["Content-Type"] = header["value"]
    charset = content_type.get_content_charset() or "utf-8"
    try:
        return raw.decode(charset, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


class _TextExtractor(HTMLParser):
    _SKIPPED = {"script", "style", "head"}
    _BREAKS = {"br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self) -> None:
        super().__init__()
        self.chunks: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in self._SKIPPED:
            self._skipping += 1
        elif tag in self._BREAKS:
            self.chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIPPED and self._skipping:
            self._skipping -= 1

    def handle_data(self, data: str) -> None:
        if not self._skipping:
            self.chunks.append(data)


def _html_to_text(markup: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(markup)
    lines = (" ".join(line.split()) for line in "".join(extractor.chunks).splitlines())
    return "\n".join(line for line in lines if line)
