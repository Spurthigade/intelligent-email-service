from typing import Literal

from pydantic import Field, create_model

from intelligent_email_service.models.classification import (
    ClassificationOutput,
)


def create_classification_output_model(
    topic_names: tuple[str, ...],
) -> type[ClassificationOutput]:

    if not topic_names:
        raise ValueError(
            "At least one topic is required"
        )

    allowed_topic_type = Literal[topic_names]

    return create_model(
        "ConfiguredClassificationOutput",
        __base__=ClassificationOutput,
        topic=(
            allowed_topic_type,
            Field(...),
        ),
    )