from collections import defaultdict
from collections.abc import Callable
from typing import Any

from evals.datasets import Dataset
from evals.metrics import (
    calibration_scores,
    classification_scores,
    digest_scores,
    load_scores,
    predictions,
    runtime_scores,
    spread,
)
from evals.results import ModelProbe, ResultRow

JUDGE_PLACEHOLDER = "<!-- judge-eval -->"
LOAD_MARK = "@c"

CLASSIFICATION_COLUMNS = [
    ("topic acc", "topic_accuracy", "pct"),
    ("macro F1", "macro_f1", "num"),
    ("priority acc", "priority_accuracy", "pct"),
    ("off by 1", "priority_off_by_1", "int"),
    ("off by 2", "priority_off_by_2", "int"),
    ("High P", "high_precision", "pct"),
    ("High R", "high_recall", "pct"),
    ("wrong trash: High", "wrongful_trash_high", "int"),
    ("wrong trash: security", "wrongful_trash_security", "int"),
    ("wrong trash: other", "wrongful_trash_other", "int"),
    ("missed trash", "missed_trash", "int"),
    ("failed", "failed", "int"),
]
DIGEST_COLUMNS = [
    ("key facts kept", "key_fact_recall", "pct"),
    ("deadlines kept", "deadline_fact_recall", "pct"),
    ("over length", "over_length", "int"),
    ("fallback", "fallback", "int"),
]
RUNTIME_COLUMNS = [
    ("completed", "completion_rate", "pct"),
    ("req/email", "requests_per_email", "num"),
    ("p50 s", "latency_p50_ms", "sec"),
    ("p95 s", "latency_p95_ms", "sec"),
    ("max s", "latency_max_ms", "sec"),
    ("tok/s", "tokens_per_second", "num"),
    ("in tok/email", "input_tokens_per_email", "int"),
    ("out tok/email", "output_tokens_per_email", "int"),
    ("retries", "retries", "int"),
    ("errors", "errors", "int"),
    ("max load s", "max_load_ms", "sec"),
]

Groups = dict[tuple[str, str], dict[int, list[ResultRow]]]


def build_report(
    run_id: str,
    dataset: Dataset,
    rows: list[ResultRow],
    probes: list[ModelProbe],
    judged: dict[tuple[str, str], dict[str, Any]] | None = None,
) -> str:
    out = [
        f"# Eval report: {run_id}",
        "",
        "Metrics only, no verdicts. Repeats show as `mean (min–max)`.",
        "",
        f"Dataset: {len(dataset.classification)} classification emails, "
        f"{sum(len(c.emails) for c in dataset.digest)} digest emails, "
        f"{len(dataset.assistant)} assistant conversations.",
    ]
    out += _classification(dataset, _groups(rows, "classification"))
    out += _digest(dataset, _groups(rows, "digest"))
    out += _assistant(dataset, _groups(rows, "assistant"), judged or {})
    out += _memory([p for p in probes if LOAD_MARK not in p.model])
    out += _concurrency(dataset, rows, probes)
    return "\n".join(out) + "\n"


def _groups(rows: list[ResultRow], suite: str) -> Groups:
    groups: Groups = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row.suite == suite and LOAD_MARK not in row.variant:
            groups[(row.model, row.variant)][row.repeat].append(row)
    return groups


def _classification(dataset: Dataset, groups: Groups) -> list[str]:
    if not groups:
        return []
    n = len(dataset.classification)
    scores = _per_repeat(
        groups,
        lambda rows: (
            classification_scores(dataset, predictions(rows)) | runtime_scores(rows, n)
        ),
    )
    out = ["", "## Classification", ""]
    out += _table(scores, CLASSIFICATION_COLUMNS)
    out += ["", "### Runtime", ""] + _table(scores, RUNTIME_COLUMNS)

    first = {key: by_repeat[0] for key, by_repeat in scores.items()}
    topics = [t.name for t in dataset.topics]
    out += ["", "### F1 per Topic (first repeat)", ""]
    out += _matrix(
        "model / variant",
        topics,
        {
            _label(k): {t: s["per_topic"][t]["f1"] for t in topics}
            for k, s in first.items()
        },
        "num",
    )
    tags = sorted({tag for s in first.values() for tag in s["slices"]})
    if tags:
        out += ["", "### Slices: topic / priority accuracy (first repeat)", ""]
        out += _matrix(
            "model / variant",
            tags,
            {
                _label(k): {
                    t: f"{_fmt(s['slices'][t]['topic_accuracy'], 'pct')} / "
                    f"{_fmt(s['slices'][t]['priority_accuracy'], 'pct')}"
                    for t in tags
                    if t in s["slices"]
                }
                for k, s in first.items()
            },
            None,
        )

    calibrated = {
        k: calibration_scores(dataset, predictions(groups[k][0]))
        for k in groups
        if k[1].startswith("decision-")
    }
    if calibrated:
        out += ["", "### Decision models: calibration (first repeat)", ""]
        out += [
            "| model / variant | ECE | threshold | coverage | topic acc when "
            "confident | wrong trash High / security / other | missed trash |",
            "|---|---|---|---|---|---|---|",
        ]
        for key, cal in calibrated.items():
            for t, m in cal["thresholds"].items():
                out.append(
                    f"| {_label(key)} | {_fmt(cal['ece'], 'num')} | {t} | "
                    f"{_fmt(m['coverage'], 'pct')} | "
                    f"{_fmt(m['topic_accuracy_when_confident'], 'pct')} | "
                    f"{m['wrongful_trash_high']} / {m['wrongful_trash_security']} / "
                    f"{m['wrongful_trash_other']} | {m['missed_trash']} |"
                )

    out += ["", "### Confusion matrices (first repeat; rows = expected)", ""]
    for key, s in first.items():
        out += ["<details>", f"<summary>{_label(key)}</summary>", ""]
        out += _matrix("expected \\ got", topics, s["confusion"], "int")
        out += ["", "</details>", ""]
    return out


def _digest(dataset: Dataset, groups: Groups) -> list[str]:
    if not groups:
        return []
    n = sum(len(c.emails) for c in dataset.digest)
    scores = _per_repeat(
        groups,
        lambda rows: (
            digest_scores(dataset, predictions(rows)) | runtime_scores(rows, n)
        ),
    )
    out = ["", "## Trash Digest", ""]
    out += _table(scores, DIGEST_COLUMNS)
    out += ["", "### Runtime", ""] + _table(scores, RUNTIME_COLUMNS)
    out += ["", "### Missed key facts (first repeat)", ""]
    for key, by_repeat in scores.items():
        missed = by_repeat[0]["missed_facts"]
        out += ["<details>", f"<summary>{_label(key)}: {len(missed)} emails</summary>"]
        out += [""] + [f"- `{i}`: {', '.join(f)}" for i, f in missed.items()]
        out += ["", "</details>", ""]
    return out


def _assistant(
    dataset: Dataset, groups: Groups, judged: dict[tuple[str, str], dict[str, Any]]
) -> list[str]:
    if not groups:
        return []
    revisions = sum(c.revision is not None for c in dataset.assistant)

    def size(variant: str) -> int:
        return revisions if variant == "revision" else len(dataset.assistant)

    scores = {
        key: {r: runtime_scores(rows, size(key[1])) for r, rows in by.items()}
        for key, by in groups.items()
    }
    return [
        "",
        "## Assistant",
        "",
        *(_judged(judged) if judged else [JUDGE_PLACEHOLDER]),
        "",
        "### Runtime",
        "",
        *_table(scores, RUNTIME_COLUMNS),
    ]


def _judged(judged: dict[tuple[str, str], dict[str, Any]]) -> list[str]:
    """Judge and code checks as pass rates; `hallucination` is a failure rate."""
    checks = sorted(
        {k for m in judged.values() for k in m["rates"]} - {"unjudged", "hallucination"}
    )
    out = [
        "Judged blind by Claude on the first repeat; checks are pass rates.",
        "",
        "| model | variant | judged | hallucination | open items recall | "
        + " | ".join(checks)
        + " |",
        "|---|---|---|---|---|" + "---|" * len(checks),
    ]
    for (model, variant), m in judged.items():
        rates, counts = m["rates"], m["counts"]
        judged_count = counts.get("hallucination", 0)
        total = judged_count + counts.get("unjudged", 0)
        cells = [
            f"{judged_count}/{total}",
            _fmt(rates.get("hallucination"), "pct"),
            _fmt(m["open_item_recall"], "pct"),
            *(_fmt(rates.get(c), "pct") for c in checks),
        ]
        out.append(f"| {model} | {variant} | " + " | ".join(cells) + " |")
    return out


def _concurrency(
    dataset: Dataset, rows: list[ResultRow], probes: list[ModelProbe]
) -> list[str]:
    load = [r for r in rows if LOAD_MARK in r.variant]
    if not load:
        return []
    groups: dict[tuple[str, str, str, int], list[ResultRow]] = defaultdict(list)
    for row in load:
        base, level = row.variant.split(LOAD_MARK)
        groups[(row.model, row.suite, base, int(level))].append(row)
    probe = {p.model: p for p in probes}
    out = [
        "",
        "## Concurrency",
        "",
        "Requests sent at once per level; Ollama runs them in parallel only up "
        "to its OLLAMA_NUM_PARALLEL. Quality is on the same emails at each level.",
        "",
        "| model | workload | at once | emails/min | speedup | request p50 s | "
        "request p95 s | errors | timeouts | quality | peak used MB | "
        "swap before → after MB |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for (model, suite, base, level), group in sorted(groups.items()):
        ids = {i for r in group for i in r.case_ids}
        emails = len(ids)
        scores = load_scores(group, emails)
        single = groups.get((model, suite, base, 1))
        baseline = load_scores(single, emails)["emails_per_minute"] if single else 0
        speedup = scores["emails_per_minute"] / baseline if baseline else None
        sliced = dataset.model_copy(
            update={
                "classification": [c for c in dataset.classification if c.id in ids],
                "digest": [
                    c for c in dataset.digest if any(e.id in ids for e in c.emails)
                ],
            }
        )
        preds = predictions(group)
        if suite == "classification":
            q = classification_scores(sliced, preds)
            quality = (
                f"topic {_fmt(q['topic_accuracy'], 'pct')}, "
                f"priority {_fmt(q['priority_accuracy'], 'pct')}"
            )
        else:
            quality = (
                f"facts {_fmt(digest_scores(sliced, preds)['key_fact_recall'], 'pct')}"
            )
        p = probe.get(f"{model}{LOAD_MARK}{level}")
        memory = (
            [
                _fmt(p.peak_used_mb, "int"),
                f"{_fmt(p.swap_before_mb, 'int')} → {_fmt(p.swap_after_mb, 'int')}",
            ]
            if p
            else ["–", "–"]
        )
        cells = [
            model,
            base,
            str(level),
            _fmt(scores["emails_per_minute"], "num"),
            f"{speedup:.2f}x" if speedup else "–",
            _fmt(scores["request_p50_ms"], "sec"),
            _fmt(scores["request_p95_ms"], "sec"),
            str(scores["errors"]),
            str(scores["timeouts"]),
            quality,
            *memory,
        ]
        out.append("| " + " | ".join(cells) + " |")
    return out


def _memory(probes: list[ModelProbe]) -> list[str]:
    if not probes:
        return []
    out = [
        "",
        "## Memory",
        "",
        "| model | model size MB | in GPU MB | peak used MB | swap before MB "
        "| swap after MB |",
        "|---|---|---|---|---|---|",
    ]
    for p in probes:
        values = [
            p.model_size_mb,
            p.model_vram_mb,
            p.peak_used_mb,
            p.swap_before_mb,
            p.swap_after_mb,
        ]
        out.append(
            f"| {p.model} | " + " | ".join(_fmt(v, "int") for v in values) + " |"
        )
    return out


def _per_repeat(
    groups: Groups, score: Callable[[list[ResultRow]], dict[str, Any]]
) -> dict[tuple[str, str], dict[int, dict[str, Any]]]:
    return {
        key: {repeat: score(rows) for repeat, rows in sorted(by.items())}
        for key, by in sorted(groups.items())
    }


def _table(
    scores: dict[tuple[str, str], dict[int, dict[str, Any]]],
    columns: list[tuple[str, str, str]],
) -> list[str]:
    out = [
        "| model | variant | " + " | ".join(c[0] for c in columns) + " |",
        "|---|---|" + "---|" * len(columns),
    ]
    for (model, variant), by_repeat in scores.items():
        cells = [
            _spread_cell([s[field] for s in by_repeat.values()], kind)
            for _, field, kind in columns
        ]
        out.append(f"| {model} | {variant} | " + " | ".join(cells) + " |")
    return out


def _matrix(
    corner: str, columns: list[str], rows: dict[str, dict[str, Any]], kind: str | None
) -> list[str]:
    out = [
        f"| {corner} | " + " | ".join(columns) + " |",
        "|---|" + "---|" * len(columns),
    ]
    for name, values in rows.items():
        cells = [
            str(values.get(c, "")) if kind is None else _fmt(values.get(c, 0), kind)
            for c in columns
        ]
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    return out


def _spread_cell(values: list[float | None], kind: str) -> str:
    s = spread(values)
    if s is None:
        return "–"
    if len(values) == 1 or s["min"] == s["max"]:
        return _fmt(s["mean"], kind)
    return f"{_fmt(s['mean'], kind)} ({_fmt(s['min'], kind)}–{_fmt(s['max'], kind)})"


def _fmt(value: float | None, kind: str) -> str:
    if value is None:
        return "–"
    match kind:
        case "pct":
            return f"{value:.0%}"
        case "sec":
            return f"{value / 1000:.1f}"
        case "int":
            return f"{value:.0f}"
        case _:
            return f"{value:.2f}"


def _label(key: tuple[str, str]) -> str:
    return f"{key[0]} / {key[1]}"
