from datetime import datetime

import pytest
from pydantic import ValidationError

from intelligent_email_service.models.email import Email


def test_valid_email():
    email = Email(
        id="email-001",
        thread_id="thread-001",
        sender="manager@example.com",
        recipients=["employee@example.com"],
        subject="Test email",
        body="Please review the document.",
        received_at="2026-12-03T09:00:00Z",
    )

    assert email.id == "email-001"
    assert email.is_read is False
    assert isinstance(email.received_at, datetime)


def test_invalid_email():
    with pytest.raises(ValidationError):
        Email.model_validate(
            {
                "id": "email-001",
                "subject": "Missing required fields",
            }
        )


def test_empty_recipients():
    with pytest.raises(ValidationError):
        Email(
            id="email-001",
            thread_id="thread-001",
            sender="manager@example.com",
            recipients=[],
            subject="Test email",
            body="Test body",
            received_at="2026-12-03T09:00:00Z",
        )
