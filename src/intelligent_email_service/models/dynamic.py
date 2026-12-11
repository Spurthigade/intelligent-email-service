from typing import Literal

from pydantic import Field, create_model

from intelligent_email_service.models.classification import Classification


def create_classification_model(
    topic_names: tuple[str, ...],
) -> type[Classification]:
    if not topic_names:
        raise ValueError("At least one topic is required")

    return create_model(
        "ConfiguredClassification",
        __base__=Classification,
        topic=(Literal[topic_names], Field(...)),
    )
