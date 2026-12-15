import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from evals.datasets import load_dataset
from evals.judge import (
    JudgeFiles,
    agreement,
    judged_metrics,
    pending,
    prepare,
    record,
)
from evals.report import JUDGE_PLACEHOLDER, build_report
from evals.results import ResultRow, ResultStore

SAMPLE = Path(__file__).parents[2] / "evals" / "datasets" / "sample"


@pytest.fixture
def dataset():
    return load_dataset(SAMPLE)


@pytest.fixture
def store(tmp_path):
    store = ResultStore(tmp_path)
    for model, summary, reply in [
        ("ollama:a", "Priya asks to confirm Hall B. The venue is open.", "Hi [Name]"),
        ("ollama:b", "Priya wants the venue confirmed by Thursday.", "Sure, Hall B."),
    ]:
        store.add(
            ResultRow(
                suite="assistant",
                model=model,
                variant="conversation",
                repeat=0,
                case_ids=["a1"],
                outputs={"a1": {"summary": summary, "suggested_reply": reply}},
            )
        )
    store.add(
        ResultRow(
            suite="assistant",
            model="ollama:a",
            variant="revision",
            repeat=0,
            case_ids=["a1"],
            outputs={"a1": {"draft": "Hall B works; we are 35."}},
        )
    )
    return store


def verdict(item, **checks):
    reasons = {k: "because" for k, ok in checks.items() if not ok}
    covered = [0] if item.kind == "summary" else []
    return json.dumps(
        {
            "item": item.item,
            "checks": checks,
            "open_items_covered": covered,
            "reasons": reasons,
        }
    )


def all_pass(item):
    from evals.judge import CHECKS

    return verdict(item, **{c: True for c in CHECKS[item.kind]})


def test_items_hide_the_model_and_carry_their_sources(store, dataset):
    assert prepare(store, dataset, seed=1) == 5

    items = JudgeFiles(store.directory).load_items()
    text = JudgeFiles(store.directory).items.read_text()
    assert "ollama:" not in text and "conversation" not in text
    assert {i.kind for i in items} == {"summary", "reply", "revision"}
    summary = next(i for i in items if i.kind == "summary")
    assert summary.open_items == ["Confirm the venue by Thursday"]
    revision = next(i for i in items if i.kind == "revision")
    assert revision.instruction.startswith("Make it warmer")


def test_prepare_twice_keeps_the_same_items(store, dataset):
    prepare(store, dataset)
    first = JudgeFiles(store.directory).items.read_text()

    prepare(store, dataset)

    assert JudgeFiles(store.directory).items.read_text() == first


def test_pending_lists_only_unjudged_items(store, dataset):
    prepare(store, dataset)
    first = pending(store, 2)

    record(store, [all_pass(i) for i in first])

    remaining = pending(store, 10)
    assert len(remaining) == 3
    assert not {i.item for i in first} & {i.item for i in remaining}


def test_record_refuses_wrong_checks_and_failures_without_reasons(store, dataset):
    prepare(store, dataset)
    item = pending(store, 1)[0]

    with pytest.raises(ValueError, match="checks must be"):
        record(store, [verdict(item, made_up=True)])
    bad = json.loads(all_pass(item))
    first_check = next(iter(bad["checks"]))
    bad["checks"][first_check] = False
    with pytest.raises(ValidationError, match="give a reason"):
        record(store, [json.dumps(bad)])


def test_metrics_unblind_per_model_and_add_code_checks(store, dataset):
    prepare(store, dataset)
    items = pending(store, 10)
    verdicts = []
    key = JudgeFiles(store.directory).load_key()
    for item in items:
        line = json.loads(all_pass(item))
        if key[item.item].model == "ollama:a" and item.kind == "summary":
            line["checks"]["no_unsupported_claims"] = False
            line["reasons"] = {"no_unsupported_claims": "Hall B not in emails"}
        verdicts.append(json.dumps(line))
    record(store, verdicts)

    metrics = judged_metrics(store.directory)

    a = metrics[("ollama:a", "conversation")]
    b = metrics[("ollama:b", "conversation")]
    assert a["rates"]["hallucination"] == 0.5
    assert b["rates"]["hallucination"] == 0
    assert a["rates"]["reply.no_placeholders"] == 0
    assert b["rates"]["summary.two_to_four_sentences"] == 0
    assert a["rates"]["summary.two_to_four_sentences"] == 1
    assert a["open_item_recall"] == 1
    assert metrics[("ollama:a", "revision")]["rates"]["revision.kept_rest"] == 1


def test_owner_agreement_counts_where_the_judge_is_stricter(store, dataset):
    prepare(store, dataset)
    item = next(i for i in pending(store, 10) if i.kind == "reply")
    record(
        store,
        [
            verdict(
                item,
                answers_latest=False,
                no_unsupported_claims=True,
                appropriate_tone=True,
            )
        ],
    )
    record(store, [all_pass(item)], owner=True)

    result = agreement(store)

    assert result["checks"] == 3
    assert result["agreement"] == pytest.approx(2 / 3)
    assert result["judge_stricter"] == 1


def test_the_report_shows_judge_metrics_once_judged(store, dataset):
    prepare(store, dataset)
    record(store, [all_pass(i) for i in pending(store, 10)])

    report = build_report(
        "r1", dataset, store.rows(), [], judged_metrics(store.directory)
    )
    unjudged = build_report("r1", dataset, store.rows(), [])

    assert JUDGE_PLACEHOLDER not in report
    assert "| ollama:b | conversation | 2/2 | 0% | 100% |" in report
    assert JUDGE_PLACEHOLDER in unjudged
