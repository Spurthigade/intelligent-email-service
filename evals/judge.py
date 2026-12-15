"""Blind judging of Assistant outputs by Claude in a Claude Code session.

uv run python -m evals.judge prepare <run-id>
uv run python -m evals.judge pending <run-id> [--limit 10]
uv run python -m evals.judge record <run-id> [--owner] < verdicts.jsonl
uv run python -m evals.judge sample <run-id> [--n 20]
uv run python -m evals.judge agreement <run-id>
"""

import argparse
import json
import random
import re
import secrets
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from evals.datasets import Dataset, load_dataset
from evals.results import ResultStore

Kind = Literal["summary", "reply", "revision"]

CHECKS: dict[str, tuple[str, ...]] = {
    "summary": ("no_unsupported_claims", "covers_decisions_and_open_items"),
    "reply": ("answers_latest", "no_unsupported_claims", "appropriate_tone"),
    "revision": ("followed_instruction", "kept_rest", "no_unsupported_claims"),
}
PLACEHOLDER = re.compile(r"\[[A-Z][^\]\n]{0,40}\]|\{\{[^}]*\}\}|<(?:Name|Your Name)>")
SENTENCE_END = re.compile(r"[.!?](?:\s|$)")


class Item(BaseModel):
    """What the judge sees: no model name, variant or repeat."""

    item: str
    kind: Kind
    case_id: str
    emails: list[dict[str, Any]]
    open_items: list[str] = Field(default_factory=list)
    draft: str | None = None
    instruction: str | None = None
    earlier_instructions: list[dict[str, str]] = Field(default_factory=list)
    output: str


class Verdict(BaseModel):
    item: str
    checks: dict[str, bool]
    open_items_covered: list[int] = Field(default_factory=list)
    reasons: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _failed_checks_need_reasons(self) -> "Verdict":
        missing = [
            k for k, ok in self.checks.items() if not ok and k not in self.reasons
        ]
        if missing:
            raise ValueError(f"{self.item}: give a reason for {missing}")
        return self


class KeyEntry(BaseModel):
    model: str
    variant: str
    repeat: int


class JudgeFiles:
    def __init__(self, run_dir: Path) -> None:
        self.dir = run_dir / "judge"
        self.items = self.dir / "items.jsonl"
        self.key = self.dir / "key.json"
        self.judgments = self.dir / "judgments.jsonl"
        self.owner = self.dir / "owner.jsonl"

    def load_items(self) -> list[Item]:
        return [Item.model_validate(r) for r in _read(self.items)]

    def load_key(self) -> dict[str, KeyEntry]:
        if not self.key.exists():
            return {}
        raw = json.loads(self.key.read_text())
        return {k: KeyEntry.model_validate(v) for k, v in raw.items()}

    def verdicts(self, owner: bool = False) -> dict[str, Verdict]:
        path = self.owner if owner else self.judgments
        return {v.item: v for v in (Verdict.model_validate(r) for r in _read(path))}


def prepare(store: ResultStore, dataset: Dataset, seed: int | None = None) -> int:
    """Writes blinded items for the first repeat of every Assistant output."""
    files = JudgeFiles(store.directory)
    if files.items.exists():
        return len(files.load_items())
    cases = {c.id: c for c in dataset.assistant}
    items: list[Item] = []
    key: dict[str, KeyEntry] = {}
    for row in store.rows():
        if row.suite != "assistant" or row.repeat != 0:
            continue
        for case_id, output in row.outputs.items():
            case = cases[case_id]
            emails = [e.model_dump(mode="json", exclude={"id"}) for e in case.emails]
            outputs: list[tuple[Kind, str]] = (
                [("summary", output["summary"]), ("reply", output["suggested_reply"])]
                if row.variant == "conversation"
                else [("revision", output["draft"])]
            )
            for kind, text in outputs:
                item_id = secrets.token_hex(4)
                key[item_id] = KeyEntry(
                    model=row.model, variant=row.variant, repeat=row.repeat
                )
                revision = case.revision if kind == "revision" else None
                items.append(
                    Item(
                        item=item_id,
                        kind=kind,
                        case_id=case_id,
                        emails=emails,
                        open_items=case.open_items if kind == "summary" else [],
                        draft=revision.draft if revision else None,
                        instruction=revision.instruction if revision else None,
                        earlier_instructions=[m.model_dump() for m in revision.history]
                        if revision
                        else [],
                        output=text,
                    )
                )
    random.Random(seed).shuffle(items)
    files.dir.mkdir(parents=True, exist_ok=True)
    files.items.write_text("".join(i.model_dump_json() + "\n" for i in items))
    files.key.write_text(json.dumps({k: v.model_dump() for k, v in key.items()}))
    return len(items)


def pending(store: ResultStore, limit: int) -> list[Item]:
    files = JudgeFiles(store.directory)
    done = files.verdicts()
    return [i for i in files.load_items() if i.item not in done][:limit]


def record(store: ResultStore, lines: list[str], owner: bool = False) -> int:
    files = JudgeFiles(store.directory)
    items = {i.item: i for i in files.load_items()}
    verdicts = [Verdict.model_validate_json(line) for line in lines if line.strip()]
    for v in verdicts:
        item = items.get(v.item)
        if item is None:
            raise ValueError(f"Unknown item {v.item}")
        if set(v.checks) != set(CHECKS[item.kind]):
            raise ValueError(f"{v.item}: checks must be {CHECKS[item.kind]}")
        if any(i >= len(item.open_items) for i in v.open_items_covered):
            raise ValueError(f"{v.item}: open_items_covered out of range")
    path = files.owner if owner else files.judgments
    with path.open("a") as f:
        f.writelines(v.model_dump_json() + "\n" for v in verdicts)
    return len(verdicts)


def sample(store: ResultStore, n: int, seed: int = 0) -> list[Item]:
    files = JudgeFiles(store.directory)
    judged = files.verdicts()
    items = [i for i in files.load_items() if i.item in judged]
    return random.Random(seed).sample(items, min(n, len(items)))


def agreement(store: ResultStore) -> dict[str, Any]:
    files = JudgeFiles(store.directory)
    judge, owner = files.verdicts(), files.verdicts(owner=True)
    pairs = [
        (judge[i].checks[c], ok)
        for i, v in owner.items()
        if i in judge
        for c, ok in v.checks.items()
    ]
    agreed = sum(a == b for a, b in pairs)
    return {
        "items": len([i for i in owner if i in judge]),
        "checks": len(pairs),
        "agreement": agreed / len(pairs) if pairs else None,
        "judge_stricter": sum(not a and b for a, b in pairs),
        "judge_looser": sum(a and not b for a, b in pairs),
    }


def code_checks(item: Item) -> dict[str, bool]:
    checks = {"no_placeholders": not PLACEHOLDER.search(item.output)}
    if item.kind == "summary":
        sentences = len(SENTENCE_END.findall(item.output.strip() + " "))
        checks["two_to_four_sentences"] = 2 <= sentences <= 4
    return checks


def judged_metrics(run_dir: Path) -> dict[tuple[str, str], dict[str, Any]]:
    """Per (model, variant): pass rate of every check, judge and code alike."""
    files = JudgeFiles(run_dir)
    key, verdicts = files.load_key(), files.verdicts()
    passes: dict[tuple[str, str], dict[str, list[bool]]] = defaultdict(
        lambda: defaultdict(list)
    )
    open_items: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    items = files.load_items() if files.items.exists() else []
    for item in items:
        group = (key[item.item].model, key[item.item].variant)
        for name, ok in code_checks(item).items():
            passes[group][f"{item.kind}.{name}"].append(ok)
        verdict = verdicts.get(item.item)
        if verdict is None:
            passes[group]["unjudged"].append(True)
            continue
        for name, ok in verdict.checks.items():
            passes[group][f"{item.kind}.{name}"].append(ok)
        passes[group]["hallucination"].append(
            not verdict.checks.get("no_unsupported_claims", True)
        )
        if item.kind == "summary":
            open_items[group][0] += len(set(verdict.open_items_covered))
            open_items[group][1] += len(item.open_items)
    return {
        group: {
            "rates": {k: sum(v) / len(v) for k, v in sorted(checks.items())},
            "counts": {k: len(v) for k, v in checks.items()},
            "open_item_recall": open_items[group][0] / open_items[group][1]
            if open_items[group][1]
            else None,
        }
        for group, checks in sorted(passes.items())
    }


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m evals.judge")
    parser.add_argument(
        "command", choices=["prepare", "pending", "record", "sample", "agreement"]
    )
    parser.add_argument("run_id")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--owner", action="store_true")
    parser.add_argument("--data", type=Path, default=Path(__file__).parent / "datasets")
    args = parser.parse_args()
    store = ResultStore(Path(__file__).parent / "results" / args.run_id)
    match args.command:
        case "prepare":
            print(f"{prepare(store, load_dataset(args.data))} items ready")
        case "pending":
            for item in pending(store, args.limit):
                print(item.model_dump_json())
        case "record":
            print(f"{record(store, sys.stdin.read().splitlines(), args.owner)} saved")
        case "sample":
            for item in sample(store, args.n):
                print(item.model_dump_json())
        case "agreement":
            print(json.dumps(agreement(store), indent=2))


if __name__ == "__main__":
    main()
