import base64
import json
from datetime import timedelta
from email import message_from_bytes
from email.message import EmailMessage
from email.policy import default as default_policy

import httpx
import pytest

from intelligent_email_service.auth.session import AuthStatus
from intelligent_email_service.mailbox.base import (
    ConversationNotFoundError,
    MailboxAuthError,
    MailboxError,
)
from intelligent_email_service.mailbox.gmail import GMAIL_BASE_URL, GmailMailbox
from tests.support import NOW

SINCE = NOW - timedelta(days=3)


class FakeGmail:
    """Canned Gmail API responses keyed by (method, path), recording requests."""

    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], list[httpx.Response]] = {}
        self.requests: list[httpx.Request] = []

    def on(self, method: str, path: str, *responses: httpx.Response) -> None:
        self.routes[(method, f"/gmail/v1/users/me{path}")] = list(responses)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        responses = self.routes.get((request.method, request.url.path))
        assert responses, f"unexpected {request.method} {request.url.path}"
        return responses.pop(0) if len(responses) > 1 else responses[0]


def b64(text: str, charset: str = "utf-8") -> str:
    return base64.urlsafe_b64encode(text.encode(charset)).decode().rstrip("=")


def part(mime_type: str, text: str, **extra) -> dict:
    return {"mimeType": mime_type, "body": {"data": b64(text)}, **extra}


def message(
    id: str,
    *,
    received,
    payload: dict,
    labels: tuple[str, ...] = ("INBOX",),
    snippet: str = "",
    **headers: str,
) -> dict:
    names = {"from_": "From", "message_id": "Message-ID", "reply_to": "Reply-To"}
    payload = {
        **payload,
        "headers": payload.get("headers", [])
        + [
            {"name": names.get(k, k.capitalize()), "value": v}
            for k, v in headers.items()
        ],
    }
    return {
        "id": id,
        "threadId": "t1",
        "labelIds": list(labels),
        "snippet": snippet,
        "internalDate": str(int(received.timestamp() * 1000)),
        "payload": payload,
    }


def thread(*messages: dict) -> httpx.Response:
    return httpx.Response(200, json={"id": "t1", "messages": list(messages)})


@pytest.fixture
def gmail() -> FakeGmail:
    return FakeGmail()


class FakeTime:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def time() -> FakeTime:
    return FakeTime()


@pytest.fixture
def make_mailbox(auth, gmail, time):
    def make(**options) -> GmailMailbox:
        http = httpx.AsyncClient(
            base_url=GMAIL_BASE_URL, transport=httpx.MockTransport(gmail.handle)
        )
        return GmailMailbox(auth, http, sleep=time.sleep, monotonic=time, **options)

    return make


@pytest.fixture
async def mailbox(auth, google, make_mailbox) -> GmailMailbox:
    await auth.complete_login(**google.consent(auth.start_login()))
    return make_mailbox()


def gmail_error(status: int, reason: str, message: str = "Gmail says no"):
    return httpx.Response(
        status,
        json={
            "error": {
                "code": status,
                "message": message,
                "errors": [{"reason": reason, "message": message}],
            }
        },
    )


async def test_lists_threads_received_since_across_spam_but_not_trash(mailbox, gmail):
    gmail.on(
        "GET",
        "/messages",
        httpx.Response(
            200,
            json={
                "messages": [
                    {"id": "m3", "threadId": "t2"},
                    {"id": "m2", "threadId": "t1"},
                    {"id": "m1", "threadId": "t2"},
                ],
                "nextPageToken": "page-2",
            },
        ),
        httpx.Response(200, json={"messages": [{"id": "m0", "threadId": "t3"}]}),
    )

    assert await mailbox.list_conversation_ids(since=SINCE) == ["t2", "t1", "t3"]

    first, second = gmail.requests
    assert first.headers["authorization"].startswith("Bearer access-")
    assert first.url.params["includeSpamTrash"] == "true"
    after = int(SINCE.timestamp()) - 1
    assert first.url.params["q"] == f"after:{after} -in:trash -in:drafts"
    assert "pageToken" not in first.url.params
    assert second.url.params["pageToken"] == "page-2"


async def test_fetches_a_conversation_with_plain_text_bodies_oldest_first(
    mailbox, gmail
):
    gmail.on(
        "GET",
        "/threads/t1",
        thread(
            message(
                "m2",
                received=NOW,
                payload=part("text/html", "<p>Sure, <b>5pm</b></p><style>p{}</style>"),
                from_="me@example.com",
                to="Alice <alice@example.com>",
                subject="Re: Dinner",
                snippet="Sure, 5pm",
            ),
            message(
                "m1",
                received=NOW - timedelta(hours=1),
                payload={
                    "mimeType": "multipart/mixed",
                    "parts": [
                        {
                            "mimeType": "multipart/alternative",
                            "parts": [
                                part("text/plain", "Dinner at 5?"),
                                part("text/html", "<p>Dinner at 5?</p>"),
                            ],
                        },
                        part("text/plain", "not a body", filename="notes.txt"),
                    ],
                },
                from_="=?utf-8?q?Al=C3=AFce?= <alice@example.com>",
                to="me@example.com",
                cc="Bob <bob@example.com>, carol@example.com",
                subject="Dinner",
                snippet="Dinner at 5&#39;?",
            ),
            message(
                "draft",
                received=NOW,
                labels=("DRAFT",),
                payload=part("text/plain", "unsent"),
                subject="Re: Dinner",
            ),
        ),
    )

    conversation = await mailbox.get_conversation("t1")

    assert gmail.requests[0].url.params["format"] == "full"
    first, latest = conversation.emails
    assert conversation.id == "t1"
    assert first.id == "m1"
    assert first.conversation_id == "t1"
    assert first.sender == "Alïce <alice@example.com>"
    assert first.to == ["me@example.com"]
    assert first.cc == ["bob@example.com", "carol@example.com"]
    assert first.subject == "Dinner"
    assert first.body == "Dinner at 5?"
    assert first.snippet == "Dinner at 5'?"
    assert first.received_at == NOW - timedelta(hours=1)
    assert latest.id == "m2"
    assert latest.body == "Sure, 5pm"


async def test_decodes_bodies_in_the_charset_the_part_declares(mailbox, gmail):
    latin1 = {
        "mimeType": "text/plain",
        "headers": [{"name": "Content-Type", "value": "text/plain; charset=latin-1"}],
        "body": {"data": b64("Café at 5", "latin-1")},
    }
    gmail.on("GET", "/threads/t1", thread(message("m1", received=NOW, payload=latin1)))

    conversation = await mailbox.get_conversation("t1")

    assert conversation.first_email.body == "Café at 5"


async def test_trashes_and_marks_read_the_whole_thread(mailbox, gmail):
    gmail.on("POST", "/threads/t1/trash", httpx.Response(200, json={"id": "t1"}))
    gmail.on("POST", "/threads/t1/modify", httpx.Response(200, json={"id": "t1"}))

    await mailbox.trash_conversation("t1")
    await mailbox.mark_read("t1")

    trash, modify = gmail.requests
    assert trash.url.path.endswith("/threads/t1/trash")
    assert json.loads(modify.content) == {"removeLabelIds": ["UNREAD"]}


def sent_message(request: httpx.Request) -> tuple[dict, EmailMessage]:
    payload = json.loads(request.content)
    raw = base64.urlsafe_b64decode(payload["raw"] + "=" * (-len(payload["raw"]) % 4))
    return payload, message_from_bytes(raw, policy=default_policy)


def reply_thread(latest_from: str = "Alice <alice@example.com>", **headers):
    return thread(
        message(
            "m1",
            received=NOW - timedelta(hours=1),
            payload=part("text/plain", "Dinner at 5?"),
            from_="Alice <alice@example.com>",
            to="me@example.com",
            subject="Dinner",
            message_id="<m1@example.com>",
        ),
        message(
            "m2",
            received=NOW,
            payload=part("text/plain", "Or 6?"),
            from_=latest_from,
            to="Me <ME@example.com>, Bob <bob@example.com>",
            cc="carol@example.com, me@example.com",
            subject="Re: Dinner",
            message_id="<m2@example.com>",
            references="<m1@example.com>",
            **headers,
        ),
    )


@pytest.fixture
def replying(gmail):
    profile = httpx.Response(200, json={"emailAddress": "me@example.com"})
    gmail.on("GET", "/profile", profile)
    gmail.on("POST", "/messages/send", httpx.Response(200, json={"id": "m3"}))


async def test_replies_to_the_sender_in_the_same_thread(mailbox, gmail, replying):
    gmail.on("GET", "/threads/t1", reply_thread(reply_to="Alice <alice@home.example>"))

    await mailbox.send_reply("t1", "6 works.", reply_all=False)

    assert gmail.requests[0].url.params["format"] == "metadata"
    payload, sent = sent_message(gmail.requests[-1])
    assert payload["threadId"] == "t1"
    assert sent["To"] == "Alice <alice@home.example>"
    assert sent["Cc"] is None
    assert sent["Subject"] == "Re: Dinner"
    assert sent["In-Reply-To"] == "<m2@example.com>"
    assert sent["References"] == "<m1@example.com> <m2@example.com>"
    assert sent.get_content().strip() == "6 works."


async def test_reply_all_includes_every_participant_except_me(mailbox, gmail, replying):
    gmail.on("GET", "/threads/t1", reply_thread())

    await mailbox.send_reply("t1", "6 works.", reply_all=True)

    _, sent = sent_message(gmail.requests[-1])
    assert sent["To"] == "Alice <alice@example.com>, Bob <bob@example.com>"
    assert sent["Cc"] == "carol@example.com"


async def test_replying_after_my_own_email_goes_to_its_recipients(
    mailbox, gmail, replying
):
    gmail.on("GET", "/threads/t1", reply_thread(latest_from="Me <me@example.com>"))

    await mailbox.send_reply("t1", "Following up.", reply_all=False)

    _, sent = sent_message(gmail.requests[-1])
    assert sent["To"] == "Bob <bob@example.com>"


async def test_the_drawer_sees_what_a_reply_will_use(mailbox, gmail, replying):
    gmail.on("GET", "/threads/t1", reply_thread(reply_to="Alice <alice@home.example>"))

    latest = (await mailbox.get_conversation("t1")).latest_email

    assert latest.reply_to == "Alice <alice@home.example>"
    assert await mailbox.own_address() == "me@example.com"


TRASHED = httpx.Response(200, json={"id": "t1"})


async def test_an_expired_access_token_is_refreshed_once_and_retried(
    mailbox, gmail, google
):
    gmail.on("POST", "/threads/t1/trash", gmail_error(401, "authError"), TRASHED)

    await mailbox.trash_conversation("t1")

    first, retry = gmail.requests
    assert google.refreshes == 1
    assert first.headers["authorization"] != retry.headers["authorization"]


async def test_a_rejected_saved_login_needs_reauth(mailbox, gmail, google, auth):
    google.expire_refresh_tokens()
    gmail.on("POST", "/threads/t1/trash", gmail_error(401, "authError"))

    with pytest.raises(MailboxAuthError, match="sign in again"):
        await mailbox.trash_conversation("t1")

    assert await auth.status() == AuthStatus.NEEDS_REAUTH


@pytest.mark.parametrize(
    "responses",
    [
        [gmail_error(401, "authError")],
        [gmail_error(403, "insufficientPermissions")],
    ],
)
async def test_gmail_refusing_a_fresh_login_needs_reauth(
    mailbox, gmail, auth, responses
):
    gmail.on("POST", "/threads/t1/trash", *responses)

    with pytest.raises(MailboxAuthError, match="sign in again"):
        await mailbox.trash_conversation("t1")

    assert await auth.status() == AuthStatus.NEEDS_REAUTH


async def test_signed_out_is_an_auth_error(make_mailbox, gmail):
    with pytest.raises(MailboxAuthError):
        await make_mailbox().trash_conversation("t1")

    assert gmail.requests == []


async def test_a_missing_thread_is_not_found(mailbox, gmail):
    gmail.on("GET", "/threads/gone", gmail_error(404, "notFound"))

    with pytest.raises(ConversationNotFoundError):
        await mailbox.get_conversation("gone")


@pytest.mark.parametrize(
    "error",
    [
        gmail_error(429, "rateLimitExceeded"),
        gmail_error(403, "userRateLimitExceeded"),
        gmail_error(503, "backendError"),
    ],
)
async def test_rate_limits_and_server_errors_are_retried_with_backoff(
    mailbox, gmail, time, error
):
    gmail.on("POST", "/threads/t1/trash", error, error, TRASHED)

    await mailbox.trash_conversation("t1")

    assert len(gmail.requests) == 3
    assert time.sleeps == [1, 2]


async def test_persistent_rate_limiting_gives_up_with_a_clear_error(
    mailbox, gmail, time
):
    gmail.on("POST", "/threads/t1/trash", gmail_error(429, "rateLimitExceeded"))

    with pytest.raises(MailboxError, match="rate"):
        await mailbox.trash_conversation("t1")

    assert time.sleeps == [1, 2, 4]


async def test_other_gmail_errors_carry_gmails_message(mailbox, gmail):
    gmail.on("POST", "/threads/t1/trash", gmail_error(400, "badRequest", "Invalid id"))

    with pytest.raises(MailboxError, match="Invalid id") as raised:
        await mailbox.trash_conversation("t1")

    assert not isinstance(raised.value, MailboxAuthError)


async def test_unreachable_gmail_is_a_mailbox_error(auth, google, make_mailbox, gmail):
    await auth.complete_login(**google.consent(auth.start_login()))

    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    gmail.handle = unreachable

    with pytest.raises(MailboxError, match="reach Gmail"):
        await make_mailbox().trash_conversation("t1")


async def test_waits_when_the_per_minute_quota_would_be_exceeded(
    auth, google, make_mailbox, gmail, time
):
    await auth.complete_login(**google.consent(auth.start_login()))
    mailbox = make_mailbox(quota_units_per_minute=250)
    gmail.on("GET", "/threads/t1", thread(message("m1", received=NOW, payload={})))

    await mailbox.get_conversation("t1")
    time.now += 10
    await mailbox.get_conversation("t1")
    assert time.sleeps == []

    await mailbox.get_conversation("t1")

    assert time.sleeps == [50]
    assert len(gmail.requests) == 3


async def test_sending_is_never_retried(mailbox, gmail, time, replying):
    gmail.on("GET", "/threads/t1", reply_thread())
    gmail.on("POST", "/messages/send", gmail_error(503, "backendError"))

    with pytest.raises(MailboxError):
        await mailbox.send_reply("t1", "6 works.", reply_all=False)

    assert [r.method for r in gmail.requests].count("POST") == 1
    assert time.sleeps == []


async def test_labels_say_whether_an_email_is_trashed_or_unread(mailbox, gmail):
    body = part("text/plain", "Hi")
    gmail.on(
        "GET",
        "/threads/t1",
        httpx.Response(
            200,
            json={
                "messages": [
                    message("m1", received=NOW, payload=body, labels=("TRASH",)),
                    message("m2", received=NOW, payload=body, labels=("UNREAD",)),
                ]
            },
        ),
    )

    first, second = (await mailbox.get_conversation("t1")).emails

    assert (first.trashed, first.unread) == (True, False)
    assert (second.trashed, second.unread) == (False, True)
