import json
from pathlib import Path

from intelligent_email_service.models.email import Email


class MockEmailProvider:
    def __init__(self, file_path: Path):
        self.file_path = file_path

    def fetch_emails(self) -> list[Email]:
        with self.file_path.open("r", encoding="utf-8") as file:
            raw_emails = json.load(file)

        emails = [Email.model_validate(raw_email) for raw_email in raw_emails]

        return emails

    def fetch_unread_emails(self) -> list[Email]:
        emails = self.fetch_emails()

        return [email for email in emails if not email.is_read]
