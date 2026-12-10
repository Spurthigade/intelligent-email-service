from enum import StrEnum

from pydantic import BaseModel, Field, model_validator, ConfigDict


class Priority(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Topic(BaseModel):
    name: str = Field(min_length=1, max_length=50, pattern=r"^[a-z][a-z0-9_]*$")

    description: str = Field(
        min_length=1,
        max_length=500,
    )


class TopicConfig(BaseModel):
    topics: list[Topic] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_topics(self) -> "TopicConfig":
        names = [topic.name for topic in self.topics]

        if len(names) != len(set(names)):
            raise ValueError("Topic names must be unique")

        if "other" not in names:
            raise ValueError("A fallback topic named 'other' is required")

        return self


class ClassificationOutput(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    topic: str = Field(min_length=1)
    priority: Priority
    explanation: str = Field(
        min_length=1,
        max_length=1000,
    )


class EmailClassification(ClassificationOutput):
    email_id: str
