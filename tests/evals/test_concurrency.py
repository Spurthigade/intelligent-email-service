import asyncio
import json
from pathlib import Path

import pytest

from evals.datasets import load_dataset
from evals.metrics import load_scores
from evals.report import build_report
from evals.results import ResultRow, ResultStore
from evals.runner import ModelClients, parse_model, run_load
from intelligent_email_service.models.llm import LLMResponse, TokenUsage

SAMPLE = Path(__file__).parents[2] / "evals" / "datasets" / "sample"


class SlowLLM:
    """Answers every classification after a pause, tracking requests in flight."""

    def __init__(self) -> None:
        self.in_flight = 0
        self.peak = 0
        self.calls = 0

    async def chat(self, messages, *, temperature=0.2, response_schema=None):
        self.calls += 1
        self.in_flight += 1
        self.peak = max(self.peak, self.in_flight)
        await asyncio.sleep(0.01)
        self.in_flight -= 1
        return LLMResponse(
            model="slow",
            content=json.dumps({"topic": "other", "priority": "low"}),
            usage=TokenUsage(input_tokens=10, output_tokens=2),
            latency_ms=10,
            finish_reason="stop",
        )


@pytest.fixture
def dataset():
    data = load_dataset(SAMPLE)
    base = data.classification[0]
    cases = [base.model_copy(update={"id": f"c{i:02}"}) for i in range(12)]
    return data.model_copy(update={"classification": cases})


@pytest.mark.parametrize("level", [1, 4])
async def test_never_more_than_n_requests_are_in_flight(dataset, tmp_path, level):
    llm = SlowLLM()

    await run_load(
        parse_model("ollama:qwen3.5:4b"),
        ModelClients(llm=llm),
        dataset,
        ResultStore(tmp_path),
        suites=["classification"],
        levels=[level],
        emails=10,
    )

    assert llm.peak == level
    assert llm.calls == 11


async def test_load_rows_stay_out_of_the_quality_tables(dataset, tmp_path):
    store = ResultStore(tmp_path)
    probes = await run_load(
        parse_model("ollama:qwen3.5:4b"),
        ModelClients(llm=SlowLLM()),
        dataset,
        store,
        suites=["classification", "digest"],
        levels=[1, 2],
        emails=10,
    )
    for probe in probes:
        store.add_probe(probe)

    report = build_report("load", dataset, store.rows(), store.probes())

    variants = {r.variant for r in store.rows()}
    assert variants == {
        "batch1-global@c1",
        "batch1-global@c2",
        "chunk5@c1",
        "chunk5@c2",
    }
    assert "## Classification" not in report
    assert "## Concurrency" in report
    assert "| ollama:qwen3.5:4b | batch1-global | 2 |" in report
    assert "topic 0%, priority 100%" in report


def test_throughput_is_emails_over_wall_clock_time():
    rows = [
        ResultRow(
            suite="classification",
            model="m",
            variant="batch1-global@c2",
            repeat=0,
            case_ids=[f"c{i}"],
            latency_ms=latency,
            started_at=start,
            finished_at=start + latency / 1000,
        )
        for i, (start, latency) in enumerate([(0, 2000), (0, 3000), (2, 2000)])
    ]

    scores = load_scores(rows, 3)

    assert scores["wall_seconds"] == 4
    assert scores["emails_per_minute"] == 45
    assert scores["request_p50_ms"] == 2000
    assert scores["request_p95_ms"] == 3000
