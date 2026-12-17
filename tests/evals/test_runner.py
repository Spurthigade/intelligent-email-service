import json
from pathlib import Path

import httpx
import pytest

from evals.datasets import load_dataset
from evals.metrics import (
    calibration_scores,
    classification_scores,
    digest_scores,
    predictions,
    runtime_scores,
)
from evals.report import JUDGE_PLACEHOLDER, build_report
from evals.results import ResultStore
from evals.runner import ModelClients, parse_model, run_model
from evals.systemone import SystemOneClient
from intelligent_email_service.llm.exceptions import LLMConnectionError

SAMPLE = Path(__file__).parents[2] / "evals" / "datasets" / "sample"
CLASSIFY = "email classification assistant"
DIGEST = "trash digest assistant"


@pytest.fixture
def dataset():
    return load_dataset(SAMPLE)


def label(topic: str, priority: str) -> str:
    return json.dumps({"topic": topic, "priority": priority})


async def run(llm_or_decisions, dataset, store, *, suites, variant, repeats=1):
    clients = (
        ModelClients(decisions=llm_or_decisions)
        if isinstance(llm_or_decisions, SystemOneClient)
        else ModelClients(llm=llm_or_decisions)
    )
    spec = parse_model("systemone:laya" if clients.decisions else "ollama:qwen3.5:4b")
    await run_model(
        spec,
        clients,
        dataset,
        store,
        suites=suites,
        repeats=repeats,
        variant_filter=lambda v: v == variant,
    )


async def test_one_email_per_request_scores_topic_priority_and_wrongful_trash(
    llm, dataset, tmp_path
):
    llm.script(
        CLASSIFY,
        label("promotions", "low"),
        label("promotions", "medium"),
        label("other", "medium"),
    )
    store = ResultStore(tmp_path)

    await run(llm, dataset, store, suites=["classification"], variant="batch1-global")

    rows = store.rows()
    scores = classification_scores(dataset, predictions(rows))
    assert len(rows) == 3
    assert scores["topic_accuracy"] == pytest.approx(2 / 3)
    assert scores["priority_off_by_1"] == 1
    assert scores["wrongful_trash_high"] == 1
    assert scores["high_recall"] == 0
    assert scores["confusion"]["security"] == {"promotions": 1}
    assert scores["slices"]["deadline"]["priority_accuracy"] == 1
    assert runtime_scores(rows, 3)["requests_per_email"] == 1


async def test_a_rerun_skips_requests_already_stored(llm, dataset, tmp_path):
    llm.script(CLASSIFY, label("other", "low"))
    await run(
        llm,
        dataset,
        ResultStore(tmp_path),
        suites=["classification"],
        variant="batch1-global",
    )
    calls = len(llm.calls)

    await run(
        llm,
        dataset,
        ResultStore(tmp_path),
        suites=["classification"],
        variant="batch1-global",
    )

    assert len(llm.calls) == calls == 3


async def test_a_batch_classifies_several_emails_in_one_request(llm, dataset, tmp_path):
    results = [
        {"id": "c1", "topic": "promotions", "priority": "low"},
        {"id": "c2", "topic": "security", "priority": "high"},
        {"id": "c3", "topic": "other", "priority": "medium"},
    ]
    llm.script(CLASSIFY, json.dumps({"results": results}))
    store = ResultStore(tmp_path)

    await run(
        llm, dataset, store, suites=["classification"], variant="batch5-per_topic"
    )

    rows = store.rows()
    assert len(rows) == 1 and rows[0].case_ids == ["c1", "c2", "c3"]
    assert classification_scores(dataset, predictions(rows))["topic_accuracy"] == 1
    assert "Priority for this topic - high:" in llm.calls[0][0].content
    assert runtime_scores(rows, 3)["requests_per_email"] == pytest.approx(1 / 3)


async def test_a_batch_that_never_validates_counts_its_emails_as_failed(
    llm, dataset, tmp_path
):
    llm.script(CLASSIFY, json.dumps({"results": []}))
    store = ResultStore(tmp_path)

    await run(llm, dataset, store, suites=["classification"], variant="batch10-global")

    rows = store.rows()
    scores = classification_scores(dataset, predictions(rows))
    assert rows[0].error is not None
    assert scores["failed"] == 3
    assert runtime_scores(rows, 3)["completion_rate"] == 0


async def test_an_unreachable_model_stops_the_run(llm, dataset, tmp_path):
    llm.script(CLASSIFY, LLMConnectionError("Ollama is down"))

    with pytest.raises(RuntimeError, match="unreachable"):
        await run(
            llm,
            dataset,
            ResultStore(tmp_path),
            suites=["classification"],
            variant="batch1-global",
        )


def decision_server(answers: dict[str, tuple[str, float, str]]):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        subject = body["state"]["email"]["subject"]
        topic, confidence, level = answers[subject]
        rest = (1 - confidence) / 2
        criteria = body["questions"]["topic"]["criteria"]
        return httpx.Response(
            200,
            json={
                "model": body["model"],
                "answers": {
                    "topic": {
                        "type": "choice",
                        "choice": topic,
                        "probabilities": {
                            t: confidence if t == topic else rest for t in criteria
                        },
                        "confidence": 0.5,
                    },
                    "priority": {
                        "type": "score",
                        "score": 1.6,
                        "probabilities": {k: 0.8 if k == level else 0.1 for k in "012"},
                        "legend": {},
                        "confidence": 0.3,
                    },
                },
                "usage": {"input_tokens": 120, "output_tokens": 2},
            },
        )

    return httpx.MockTransport(handler), requests


async def test_decision_models_run_once_and_report_calibration(dataset, tmp_path):
    transport, requests = decision_server(
        {
            "50% off this weekend": ("promotions", 0.95, "0"),
            "New sign-in from Lagos": ("promotions", 0.6, "0"),
            "Lunch?": ("other", 0.8, "1"),
        }
    )
    store = ResultStore(tmp_path)
    async with httpx.AsyncClient(base_url="http://o", transport=transport) as http:
        client = SystemOneClient(http, "laya")
        await run(
            client,
            dataset,
            store,
            suites=["classification"],
            variant="decision-per_topic",
            repeats=2,
        )

    rows = store.rows()
    preds = predictions(rows)
    cal = calibration_scores(dataset, preds)
    assert len(requests) == len(rows) == 3
    assert requests[0]["questions"]["priority"]["type"] == "score"
    assert requests[0]["state"]["reference_time"] == "2026-12-01T09:00:00+00:00"
    assert preds["c1"]["priority"] == "low"
    assert cal["ece"] > 0
    assert cal["thresholds"][0.9]["wrongful_trash_high"] == 0
    assert cal["thresholds"][0.5]["wrongful_trash_high"] == 1


async def test_digest_chunks_summarize_several_emails_in_one_request(
    llm, dataset, tmp_path
):
    entries = [
        {"id": "d1e1", "summary": "Code SAVE20 gives 20% off until December 24."},
        {"id": "d1e2", "summary": "Free shipping offer ended."},
    ]
    llm.script(DIGEST, json.dumps({"entries": entries}))
    store = ResultStore(tmp_path)

    await run(llm, dataset, store, suites=["digest"], variant="chunk5")

    scores = digest_scores(dataset, predictions(store.rows()))
    assert len(store.rows()) == 1
    assert scores["key_fact_recall"] == pytest.approx(2 / 3)
    assert scores["deadline_fact_recall"] == 1
    assert scores["missed_facts"] == {"d1e2": ["$50"]}


async def test_the_report_has_every_suite_and_a_place_for_the_judge(
    llm, dataset, tmp_path
):
    llm.script(CLASSIFY, label("other", "low"))
    llm.script(DIGEST, json.dumps({"summary": "SAVE20 for 20% off."}))
    llm.script(
        "email conversation assistant",
        json.dumps({"summary": "Venue.", "suggested_reply": "Hall B is fine."}),
    )
    store = ResultStore(tmp_path)
    for suite, variant in [
        ("classification", "batch1-global"),
        ("digest", "chunk1"),
        ("assistant", "conversation"),
    ]:
        await run(llm, dataset, store, suites=[suite], variant=variant)

    report = build_report("r1", dataset, store.rows(), store.probes())

    for heading in ["## Classification", "## Trash Digest", "## Assistant"]:
        assert heading in report
    assert JUDGE_PLACEHOLDER in report
    assert "| ollama:qwen3.5:4b | batch1-global | 33% |" in report


@pytest.mark.parametrize(
    "spec", ["openai:gpt", "ollama:", "ollama:qwen@http://elsewhere"]
)
def test_unsupported_model_specs_are_refused(spec):
    with pytest.raises(ValueError):
        parse_model(spec)


def test_a_systemone_model_can_name_its_own_server():
    spec = parse_model("systemone:alanhuangya/OpenJev-1.7B@http://localhost:8009")

    assert spec.model == "alanhuangya/OpenJev-1.7B"
    assert spec.base_url == "http://localhost:8009"


def test_the_eval_dataset_loads_and_has_the_agreed_shape():
    data = load_dataset(SAMPLE.parent)

    assert len(data.classification) == 150
    assert {c.reference_time for c in data.classification} == {
        data.classification[0].reference_time
    }
    assert {t.name for t in data.topics if t.auto_trash} == {"promotions", "social"}
    assert sum(a.revision is not None for a in data.assistant) == 20
    assert not [
        c.id
        for c in data.classification
        if c.topic in ("newsletters", "promotions") and c.priority == "high"
    ]


async def test_conversation_v2_names_the_owner_and_keeps_open_items_open(
    llm, dataset, tmp_path
):
    reply = {"summary": "Priya asks to confirm Hall B.", "suggested_reply": "Hi Priya"}
    llm.script("email conversation assistant", json.dumps(reply))
    store = ResultStore(tmp_path)

    await run(llm, dataset, store, suites=["assistant"], variant="conversation-v2")

    system, user = llm.calls[0][0].content, llm.calls[0][1].content
    assert "Count something as decided only when" in system
    assert "who still owes it" in system
    assert user.startswith("Mailbox owner: Alex Morgan <me@example.com>\n")
    assert store.rows()[0].outputs["a1"] == reply


async def test_digest_v2_leads_with_the_owners_actions(llm, dataset, tmp_path):
    llm.script(DIGEST, json.dumps({"summary": "Use code SAVE20 by December 24."}))
    store = ResultStore(tmp_path)

    await run(llm, dataset, store, suites=["digest"], variant="chunk1-v2")

    assert "action the owner needs to take" in llm.calls[0][0].content
    rows = store.rows()
    assert {len(r.case_ids) for r in rows} == {1}
    assert len(rows) == sum(len(c.emails) for c in dataset.digest)


LOW = label("other", "low")


@pytest.mark.parametrize(
    ("suite", "variant", "key", "reply", "shots"),
    [
        (
            "classification",
            "batch1-per_topic-3shot",
            CLASSIFY,
            label("other", "low"),
            3,
        ),
        (
            "digest",
            "chunk1-v2-1shot",
            DIGEST,
            json.dumps({"summary": "Use SAVE20."}),
            1,
        ),
        (
            "assistant",
            "conversation-v2-3shot",
            "email conversation assistant",
            json.dumps({"summary": "Priya asks.", "suggested_reply": "Hi Priya"}),
            3,
        ),
    ],
)
async def test_worked_examples_come_before_the_real_request(
    llm, dataset, tmp_path, suite, variant, key, reply, shots
):
    llm.script(key, reply)
    store = ResultStore(tmp_path)

    await run(llm, dataset, store, suites=[suite], variant=variant)

    messages = llm.calls[0]
    roles = [m.role for m in messages]
    assert roles == ["system", *["user", "assistant"] * shots, "user"]
    assert all(json.loads(m.content) for m in messages if m.role == "assistant")
    assert messages[1].content.split(":")[0] == messages[-1].content.split(":")[0]
    assert {r.variant for r in store.rows()} == {variant}


def test_worked_examples_never_reuse_the_test_data():
    examples = json.loads((Path(SAMPLE).parents[1] / "examples.json").read_text())
    data = "".join(p.read_text() for p in Path(SAMPLE).parent.rglob("*.jsonl"))
    emails = [e["email"] for e in examples["classification"] + examples["digest"]]
    emails += [e for c in examples["conversation"] for e in c["emails"]]
    assert len(emails) == 15
    for email in emails:
        assert email["subject"] not in data
        assert email["body"] not in data
