from datetime import datetime

from pydantic import BaseModel, Field


class Email(BaseModel):
    id: str
    thread_id: str
    sender: str
    recipients: list[str] = Field(min_length=1)
    subject: str
    body: str
    received_at: datetime
    is_read: bool = False
