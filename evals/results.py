import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

Suite = Literal["classification", "digest", "assistant"]


class ResultRow(BaseModel):
    """One model request; a batched request covers several cases."""

    suite: Suite
    model: str
    variant: str
    repeat: int
    case_ids: list[str]
    outputs: dict[str, dict[str, Any]] = Field(default_factory=dict)
    error: str | None = None
    latency_ms: float = 0
    load_ms: float | None = None
    prompt_ms: float | None = None
    generation_ms: float | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    retries: int = 0
    started_at: float | None = None
    finished_at: float | None = None

    @property
    def key(self) -> str:
        return row_key(self.suite, self.model, self.variant, self.repeat, self.case_ids)


def row_key(
    suite: str, model: str, variant: str, repeat: int, case_ids: list[str]
) -> str:
    return "|".join([suite, model, variant, str(repeat), ",".join(case_ids)])


class ModelProbe(BaseModel):
    model: str
    swap_before_mb: float | None = None
    swap_after_mb: float | None = None
    peak_used_mb: float | None = None
    model_size_mb: float | None = None
    model_vram_mb: float | None = None


class ResultStore:
    """Append-only JSONL per run, so an interrupted run resumes where it stopped."""

    def __init__(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.directory = directory
        self._results = directory / "results.jsonl"
        self._probes = directory / "probes.jsonl"
        self._done = {row.key for row in self.rows()}

    def has(self, key: str) -> bool:
        return key in self._done

    def add(self, row: ResultRow) -> None:
        with self._results.open("a") as f:
            f.write(row.model_dump_json() + "\n")
        self._done.add(row.key)

    def add_probe(self, probe: ModelProbe) -> None:
        with self._probes.open("a") as f:
            f.write(probe.model_dump_json() + "\n")

    def rows(self) -> list[ResultRow]:
        return [ResultRow.model_validate(r) for r in _read(self._results)]

    def probes(self) -> list[ModelProbe]:
        return [ModelProbe.model_validate(r) for r in _read(self._probes)]


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line]
