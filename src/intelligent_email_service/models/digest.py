from datetime import datetime

from pydantic import BaseModel


class DigestEntry(BaseModel):
    sender: str
    subject: str
    received_at: datetime
    summary: str
