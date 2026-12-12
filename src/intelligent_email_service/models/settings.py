from typing import Literal

from pydantic import BaseModel, Field

Provider = Literal["ollama", "anthropic", "openai"]
KeyedProvider = Literal["anthropic", "openai"]
KEYED_PROVIDERS: tuple[KeyedProvider, ...] = ("anthropic", "openai")


class ModelSettings(BaseModel):
    provider: Provider
    model: str = Field(min_length=1, max_length=100, pattern=r"^\S+$")
