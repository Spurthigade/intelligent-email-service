from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

TOPIC_NAME_PATTERN = r"^[a-z][a-z0-9_]*$"
OTHER_TOPIC = "other"


class Priority(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Topic(BaseModel):
    name: str = Field(min_length=1, max_length=50, pattern=TOPIC_NAME_PATTERN)
    description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ]
    auto_trash: bool = False


class Classification(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    topic: str = Field(min_length=1)
    priority: Priority
