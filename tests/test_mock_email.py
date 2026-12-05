import json

import pytest

from intelligent_email_service.providers.mock_email import (
    MockEmailProvider,
)


@pytest.fixture
def email_provider(tmp_path):
    emails = [
        {
            "id": "email-001",
            "thread_id": "thread-001",
            "sender": "manager@example.com",
            "recipients": ["employee@example.com"],
            "subject": "Unread email",
            "body": "Please review the document.",
            "received_at": "2026-12-03T09:00:00Z",
            "is_read": False,
        },
        {
            "id": "email-002",
            "thread_id": "thread-002",
            "sender": "hr@example.com",
            "recipients": ["employee@example.com"],
            "subject": "Read email",
            "body": "No action required.",
            "received_at": "2026-12-03T10:00:00Z",
            "is_read": True,
        },
    ]

    file_path = tmp_path / "emails.json"

    file_path.write_text(
        json.dumps(emails),
        encoding="utf-8",
    )

    return MockEmailProvider(file_path)


def test_fetch_all_emails(email_provider):
    emails = email_provider.fetch_emails()

    assert len(emails) == 2


def test_fetch_unread_emails(email_provider):
    emails = email_provider.fetch_unread_emails()

    assert len(emails) == 1
    assert emails[0].id == "email-001"
    assert all(not email.is_read for email in emails)
