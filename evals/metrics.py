"""Pure metric functions over stored results; no verdicts, only numbers."""

import math
import re
from collections import Counter, defaultdict
from statistics import mean
from typing import Any

from evals.datasets import ClassificationCase, Dataset, DigestEmail
from evals.results import ResultRow
from intelligent_email_service.models.classification import OTHER_TOPIC, Priority
from intelligent_email_service.services.trash_digest import MAX_SUMMARY_LENGTH

FAILED = {"topic": OTHER_TOPIC, "priority": Priority.LOW.value}
LEVEL = {Priority.LOW.value: 0, Priority.MEDIUM.value: 1, Priority.HIGH.value: 2}
CONFIDENCE_THRESHOLDS = (0.5, 0.7, 0.9)


def predictions(rows: list[ResultRow]) -> dict[str, dict[str, Any]]:
    return {case_id: out for row in rows for case_id, out in row.outputs.items()}


def classification_scores(
    dataset: Dataset, preds: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """A failed Classification counts as the app records it: Other Topic, low."""
    cases = dataset.classification
    got = {c.id: preds.get(c.id, FAILED) for c in cases}
    topics = [t.name for t in dataset.topics]
    confusion = {t: Counter() for t in topics}
    for c in cases:
        confusion[c.topic][got[c.id]["topic"]] += 1

    per_topic = {}
    for t in topics:
        tp = confusion[t][t]
        predicted = sum(confusion[x][t] for x in topics)
        actual = sum(confusion[t].values())
        precision, recall = _ratio(tp, predicted), _ratio(tp, actual)
        per_topic[t] = {
            "precision": precision,
            "recall": recall,
            "f1": _f1(precision, recall),
            "support": actual,
        }

    gaps = Counter(
        abs(LEVEL[c.priority.value] - LEVEL[got[c.id]["priority"]]) for c in cases
    )
    high_true = [c for c in cases if c.priority == Priority.HIGH]
    high_pred = [c for c in cases if got[c.id]["priority"] == Priority.HIGH.value]

    scores: dict[str, Any] = {
        "emails": len(cases),
        "failed": sum(c.id not in preds for c in cases),
        "topic_accuracy": _ratio(
            sum(got[c.id]["topic"] == c.topic for c in cases), len(cases)
        ),
        "macro_f1": mean(m["f1"] for m in per_topic.values() if m["support"])
        if cases
        else 0,
        "priority_accuracy": _ratio(gaps[0], len(cases)),
        "priority_off_by_1": gaps[1],
        "priority_off_by_2": gaps[2],
        "high_precision": _ratio(
            sum(c.priority == Priority.HIGH for c in high_pred), len(high_pred)
        ),
        "high_recall": _ratio(
            sum(got[c.id]["priority"] == Priority.HIGH.value for c in high_true),
            len(high_true),
        ),
        **_trash_counts(dataset, cases, got, lambda _: True),
        "per_topic": per_topic,
        "confusion": {t: dict(row) for t, row in confusion.items()},
        "slices": _slices(cases, got),
    }
    return scores


def _trash_counts(
    dataset: Dataset,
    cases: list[ClassificationCase],
    got: dict[str, dict[str, Any]],
    allowed,
) -> dict[str, int]:
    auto_trash = {t.name for t in dataset.topics if t.auto_trash}

    def trashed(topic: str, priority: str) -> bool:
        return topic in auto_trash and priority != Priority.HIGH.value

    counts = Counter()
    for c in cases:
        should = trashed(c.topic, c.priority.value)
        did = trashed(got[c.id]["topic"], got[c.id]["priority"]) and allowed(c.id)
        if did and not should:
            if c.priority == Priority.HIGH:
                counts["wrongful_trash_high"] += 1
            elif c.topic == "security":
                counts["wrongful_trash_security"] += 1
            else:
                counts["wrongful_trash_other"] += 1
        elif should and not did:
            counts["missed_trash"] += 1
    keys = (
        "wrongful_trash_high",
        "wrongful_trash_security",
        "wrongful_trash_other",
        "missed_trash",
    )
    return {k: counts[k] for k in keys}


def _slices(
    cases: list[ClassificationCase], got: dict[str, dict[str, Any]]
) -> dict[str, dict[str, float]]:
    by_tag = defaultdict(list)
    for c in cases:
        for tag in c.tags:
            by_tag[tag].append(c)
    return {
        tag: {
            "emails": len(group),
            "topic_accuracy": _ratio(
                sum(got[c.id]["topic"] == c.topic for c in group), len(group)
            ),
            "priority_accuracy": _ratio(
                sum(got[c.id]["priority"] == c.priority.value for c in group),
                len(group),
            ),
        }
        for tag, group in sorted(by_tag.items())
    }


def calibration_scores(
    dataset: Dataset, preds: dict[str, dict[str, Any]], bins: int = 10
) -> dict[str, Any]:
    """ECE of the topic confidence, and what confidence-gated Auto-Trash would do."""
    cases = [c for c in dataset.classification if c.id in preds]
    scored = [
        (preds[c.id]["topic_confidence"], preds[c.id]["topic"] == c.topic)
        for c in cases
    ]
    ece = 0.0
    for b in range(bins):
        low, high = b / bins, (b + 1) / bins
        group = [(p, ok) for p, ok in scored if low < p <= high or (b == 0 and p == 0)]
        if group:
            gap = abs(mean(p for p, _ in group) - mean(ok for _, ok in group))
            ece += len(group) / len(scored) * gap

    got = {c.id: preds.get(c.id, FAILED) for c in dataset.classification}
    thresholds = {}
    for t in CONFIDENCE_THRESHOLDS:
        confident = {c.id for c in cases if preds[c.id]["topic_confidence"] >= t}
        thresholds[t] = {
            "coverage": _ratio(len(confident), len(dataset.classification)),
            "topic_accuracy_when_confident": _ratio(
                sum(got[c.id]["topic"] == c.topic for c in cases if c.id in confident),
                len(confident),
            ),
            **_trash_counts(
                dataset, dataset.classification, got, lambda i: i in confident
            ),
        }
    return {"ece": ece, "thresholds": thresholds}


def digest_scores(dataset: Dataset, preds: dict[str, dict[str, Any]]) -> dict[str, Any]:
    emails = [e for case in dataset.digest for e in case.emails]
    facts = deadlines = facts_kept = deadlines_kept = 0
    for e in emails:
        summary = preds.get(e.id, {}).get("summary", "")
        facts += len(e.key_facts)
        facts_kept += sum(fact_kept(f, summary) for f in e.key_facts)
        deadlines += len(e.deadline_facts)
        deadlines_kept += sum(fact_kept(f, summary) for f in e.deadline_facts)
    return {
        "emails": len(emails),
        "fallback": sum(e.id not in preds for e in emails),
        "key_fact_recall": _ratio(facts_kept, facts),
        "deadline_fact_recall": _ratio(deadlines_kept, deadlines),
        "over_length": sum(
            len(preds[e.id]["summary"]) > MAX_SUMMARY_LENGTH
            for e in emails
            if e.id in preds
        ),
        "missed_facts": _missed(emails, preds),
    }


def _missed(
    emails: list[DigestEmail], preds: dict[str, dict[str, Any]]
) -> dict[str, list[str]]:
    missed = {}
    for e in emails:
        summary = preds.get(e.id, {}).get("summary", "")
        lost = [f for f in e.key_facts if not fact_kept(f, summary)]
        if lost:
            missed[e.id] = lost
    return missed


def fact_kept(fact: str, summary: str) -> bool:
    text = _normalize(summary)
    return any(_normalize(alt) in text for alt in fact.split("|") if alt.strip())


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def runtime_scores(rows: list[ResultRow], cases: int) -> dict[str, float | None]:
    """Per-email cost of one repeat; a batched request's latency is shared out."""
    per_email = sorted(
        row.latency_ms / len(row.case_ids) for row in rows for _ in row.case_ids
    )
    generated = [r for r in rows if r.generation_ms]
    loads = [r.load_ms for r in rows if r.load_ms is not None]
    return {
        "completion_rate": _ratio(sum(len(r.outputs) for r in rows), cases),
        "requests_per_email": _ratio(len(rows), cases),
        "latency_p50_ms": _percentile(per_email, 50),
        "latency_p95_ms": _percentile(per_email, 95),
        "latency_max_ms": per_email[-1] if per_email else None,
        "tokens_per_second": _ratio(
            sum(r.output_tokens for r in generated),
            sum(r.generation_ms for r in generated) / 1000,
        )
        if generated
        else None,
        "input_tokens_per_email": _ratio(sum(r.input_tokens for r in rows), cases),
        "output_tokens_per_email": _ratio(sum(r.output_tokens for r in rows), cases),
        "retries": sum(r.retries for r in rows),
        "errors": sum(r.error is not None for r in rows),
        "max_load_ms": max(loads) if loads else None,
    }


def load_scores(rows: list[ResultRow], emails: int) -> dict[str, float | None]:
    """Throughput over wall-clock time from the first request sent to the last done."""
    timed = [r for r in rows if r.started_at is not None and r.finished_at is not None]
    wall = (
        max(r.finished_at for r in timed) - min(r.started_at for r in timed)
        if timed
        else 0
    )
    latencies = sorted(r.latency_ms for r in rows)
    return {
        "emails_per_minute": _ratio(emails, wall / 60),
        "wall_seconds": wall,
        "request_p50_ms": _percentile(latencies, 50),
        "request_p95_ms": _percentile(latencies, 95),
        "errors": sum(r.error is not None for r in rows),
        "timeouts": sum((r.error or "").startswith("LLMTimeoutError") for r in rows),
    }


def spread(values: list[float | None]) -> dict[str, float] | None:
    present = [v for v in values if v is not None]
    if not present:
        return None
    return {"mean": mean(present), "min": min(present), "max": max(present)}


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    rank = max(0, math.ceil(pct / 100 * len(values)) - 1)
    return values[rank]


def _ratio(part: float, whole: float) -> float:
    return part / whole if whole else 0.0


def _f1(precision: float, recall: float) -> float:
    total = precision + recall
    return 2 * precision * recall / total if total else 0.0
