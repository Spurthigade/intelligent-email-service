from pathlib import Path

from intelligent_email_service.providers.mock_email import (
    MockEmailProvider,
)


def main() -> None:
    provider = MockEmailProvider(Path("data/emails.json"))

    emails = provider.fetch_unread_emails()

    print(f"Fetched {len(emails)} unread emails")

    for email in emails:
        print("-" * 50)
        print(f"ID: {email.id}")
        print(f"From: {email.sender}")
        print(f"Subject: {email.subject}")
        print(f"Received: {email.received_at}")
        print(f"Body: {email.body}")


if __name__ == "__main__":
    main()
