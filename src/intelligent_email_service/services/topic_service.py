from pathlib import Path

from intelligent_email_service.models.classification import (
    Topic,
    TopicConfig,
)


class TopicService:
    def __init__(self, config: TopicConfig) -> None:
        self._topics = tuple(config.topics)

    @classmethod
    def from_file(cls, file_path: Path) -> "TopicService":
        raw_json = file_path.read_text(encoding="utf-8")

        config = TopicConfig.model_validate_json(raw_json)

        return cls(config)

    def get_topics(self) -> tuple[Topic, ...]:
        return self._topics

    def get_topic_names(self) -> set[str]:
        return {topic.name for topic in self._topics}

    def is_valid_topic(self, topic_name: str) -> bool:
        return topic_name in self.get_topic_names()
