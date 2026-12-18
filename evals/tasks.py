"""Turns dataset cases into model requests, one ResultRow per request."""

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from evals.datasets import Dataset
from evals.prompts import (
    PRIORITY_ORDER,
    PromptVersion,
    batch_classification_model,
    batch_digest_model,
    build_batch_classification_messages,
    build_batch_digest_messages,
    build_conversation_v1_messages,
    build_conversation_v2_messages,
    build_trash_digest_v2_messages,
    decision_questions,
    load_examples,
    prompt_topics,
    split_shots,
    with_examples,
)
from evals.results import ResultRow, Suite
from evals.systemone import SystemOneClient
from intelligent_email_service.llm.base import LLMClient
from intelligent_email_service.llm.exceptions import LLMError
from intelligent_email_service.llm.structured import StructuredLLMClient
from intelligent_email_service.models.dynamic import create_classification_model
from intelligent_email_service.models.llm import StructuredLLMResponse
from intelligent_email_service.prompts.classification import (
    build_classification_messages,
)
from intelligent_email_service.prompts.conversation import (
    build_draft_revision_messages,
)
from intelligent_email_service.prompts.trash_digest import build_trash_digest_messages
from intelligent_email_service.services.conversations import Assistance, Revision
from intelligent_email_service.services.trash_digest import MAX_SUMMARY_LENGTH

BATCH_SIZES = (1, 5, 10)
VERSIONS: tuple[PromptVersion, ...] = ("global", "per_topic")
LLM_CLASSIFICATION_VARIANTS = tuple(
    f"batch{n}-{v}" for v in VERSIONS for n in BATCH_SIZES
)
DECISION_CLASSIFICATION_VARIANTS = tuple(f"decision-{v}" for v in VERSIONS)
SHOTS = (1, 3)
LLM_CLASSIFICATION_VARIANTS = (
    *LLM_CLASSIFICATION_VARIANTS,
    *(f"batch1-per_topic-{n}shot" for n in SHOTS),
)
DIGEST_VARIANTS = (
    *(f"chunk{n}" for n in BATCH_SIZES),
    "chunk1-v2",
    *(f"chunk1-v2-{n}shot" for n in SHOTS),
)
ASSISTANT_VARIANTS = (
    "conversation",
    "conversation-v2",
    *(f"conversation-v2-{n}shot" for n in SHOTS),
    "revision",
)


class _Summary(BaseModel):
    summary: str = Field(min_length=1, max_length=MAX_SUMMARY_LENGTH)


@dataclass(frozen=True)
class Unit:
    """One request to make: the cases it covers and how to run it."""

    suite: Suite
    variant: str
    case_ids: list[str]
    run: Callable[[], Awaitable[ResultRow]]


def llm_units(
    llm: LLMClient, dataset: Dataset, suite: Suite, variant: str
) -> list[Unit]:
    structured = StructuredLLMClient(llm)
    match suite:
        case "classification":
            return _classification_units(structured, dataset, variant)
        case "digest":
            return _digest_units(structured, dataset, variant)
        case "assistant":
            return _assistant_units(structured, dataset, variant)


def decision_units(
    client: SystemOneClient, dataset: Dataset, variant: str
) -> list[Unit]:
    version: PromptVersion = variant.removeprefix("decision-")  # type: ignore[assignment]
    questions = decision_questions(dataset.topics, version)

    def unit(case) -> Unit:
        async def run() -> ResultRow:
            state = {
                "reference_time": case.reference_time.isoformat(),
                "email": case.email.model_dump(
                    mode="json", exclude={"id"}, exclude_none=True
                ),
            }
            start = time.perf_counter()
            try:
                decision = await client.decide(state, questions)
            except LLMError as exc:
                return _failed("classification", variant, [case.id], exc, start)
            topic, priority = decision.answers["topic"], decision.answers["priority"]
            levels = priority.probabilities
            best = max(levels, key=lambda k: levels[k]) if levels else "0"
            return ResultRow(
                suite="classification",
                model="",
                variant=variant,
                repeat=0,
                case_ids=[case.id],
                outputs={
                    case.id: {
                        "topic": topic.choice,
                        "priority": PRIORITY_ORDER[int(best)].value,
                        "topic_confidence": topic.probabilities.get(topic.choice, 0),
                        "topic_probabilities": topic.probabilities,
                        "priority_probabilities": levels,
                    }
                },
                latency_ms=decision.latency_ms,
                input_tokens=decision.usage.input_tokens,
                output_tokens=decision.usage.output_tokens,
            )

        return Unit("classification", variant, [case.id], run)

    return [unit(case) for case in dataset.classification]


def _classification_units(
    structured: StructuredLLMClient, dataset: Dataset, variant: str
) -> list[Unit]:
    base, shots = split_shots(variant)
    size, version = _parse_batch_variant(base)
    if shots and size != 1:
        raise ValueError(f"Worked examples need one email per request: {variant!r}")
    topics = prompt_topics(dataset.topics, version)
    names = tuple(t.name for t in topics)
    examples = [
        (
            build_classification_messages(
                ex.email.to_email(ex.email.id), topics, ex.reference_time
            )[1],
            {"topic": ex.topic, "priority": ex.priority.value},
        )
        for ex in load_examples().classification[:shots]
    ]
    units = []
    for chunk in _chunks(dataset.classification, size):
        ids = [c.id for c in chunk]

        async def run(chunk=chunk, ids=ids) -> ResultRow:
            start = time.perf_counter()
            try:
                if len(chunk) == 1 and size == 1:
                    case = chunk[0]
                    messages = build_classification_messages(
                        case.email.to_email(case.id), topics, case.reference_time
                    )
                    result = await structured.generate(
                        with_examples(messages, examples),
                        create_classification_model(names),
                    )
                    outputs = {case.id: _classification(result.data)}
                else:
                    emails = [
                        c.email.model_copy(update={"id": c.id}).to_email(c.id)
                        for c in chunk
                    ]
                    result = await structured.generate(
                        build_batch_classification_messages(
                            emails, topics, chunk[0].reference_time
                        ),
                        batch_classification_model(names, tuple(ids)),
                    )
                    outputs = {r.id: _classification(r) for r in result.data.results}
            except LLMError as exc:
                return _failed("classification", variant, ids, exc, start)
            return _row("classification", variant, ids, outputs, result, start)

        units.append(Unit("classification", variant, ids, run))
    return units


def _classification(data: Any) -> dict[str, str]:
    return {"topic": data.topic, "priority": data.priority.value}


def _digest_units(
    structured: StructuredLLMClient, dataset: Dataset, variant: str
) -> list[Unit]:
    base, shots = split_shots(variant)
    chunk, _, version = base.partition("-")
    size = int(chunk.removeprefix("chunk"))
    digest_messages = (
        build_trash_digest_v2_messages
        if version == "v2"
        else build_trash_digest_messages
    )
    examples = [
        (digest_messages(ex.email.to_email(ex.email.id))[1], {"summary": ex.summary})
        for ex in load_examples().digest[:shots]
    ]
    emails = [(case.id, e) for case in dataset.digest for e in case.emails]
    units = []
    for chunk in _chunks(emails, size):
        ids = [e.id for _, e in chunk]

        async def run(chunk=chunk, ids=ids) -> ResultRow:
            start = time.perf_counter()
            mails = [e.to_email(conversation_id) for conversation_id, e in chunk]
            try:
                if size == 1:
                    result = await structured.generate(
                        with_examples(digest_messages(mails[0]), examples), _Summary
                    )
                    outputs = {ids[0]: {"summary": result.data.summary}}
                else:
                    result = await structured.generate(
                        build_batch_digest_messages(mails),
                        batch_digest_model(tuple(ids)),
                    )
                    outputs = {
                        e.id: {"summary": e.summary} for e in result.data.entries
                    }
            except LLMError as exc:
                return _failed("digest", variant, ids, exc, start)
            return _row("digest", variant, ids, outputs, result, start)

        units.append(Unit("digest", variant, ids, run))
    return units


def _assistant_units(
    structured: StructuredLLMClient, dataset: Dataset, variant: str
) -> list[Unit]:
    base, shots = split_shots(variant)
    build = (
        build_conversation_v2_messages
        if base == "conversation-v2"
        else build_conversation_v1_messages
    )
    examples = [
        (
            build(ex.conversation())[1],
            {"summary": ex.summary, "suggested_reply": ex.suggested_reply},
        )
        for ex in load_examples().conversation[:shots]
    ]
    units = []
    for case in dataset.assistant:
        if variant == "revision" and case.revision is None:
            continue

        async def run(case=case) -> ResultRow:
            start = time.perf_counter()
            conversation = case.conversation()
            try:
                if variant.startswith("conversation"):
                    result = await structured.generate(
                        with_examples(build(conversation), examples), Assistance
                    )
                else:
                    revision = case.revision
                    result = await structured.generate(
                        build_draft_revision_messages(
                            conversation,
                            revision.history,
                            revision.draft,
                            revision.instruction,
                        ),
                        Revision,
                    )
            except LLMError as exc:
                return _failed("assistant", variant, [case.id], exc, start)
            outputs = {case.id: result.data.model_dump()}
            return _row("assistant", variant, [case.id], outputs, result, start)

        units.append(Unit("assistant", variant, [case.id], run))
    return units


def _row(
    suite: Suite,
    variant: str,
    ids: list[str],
    outputs: dict[str, dict[str, Any]],
    result: StructuredLLMResponse,
    start: float,
) -> ResultRow:
    responses = [*result.previous_responses, result.response]
    return ResultRow(
        suite=suite,
        model="",
        variant=variant,
        repeat=0,
        case_ids=ids,
        outputs={k: v for k, v in outputs.items() if k in ids},
        latency_ms=(time.perf_counter() - start) * 1000,
        load_ms=_sum(r.load_duration_ms for r in responses),
        prompt_ms=_sum(r.prompt_duration_ms for r in responses),
        generation_ms=_sum(r.generation_duration_ms for r in responses),
        input_tokens=sum(r.usage.input_tokens for r in responses),
        output_tokens=sum(r.usage.output_tokens for r in responses),
        retries=len(result.previous_responses),
    )


def _failed(
    suite: Suite, variant: str, ids: list[str], exc: Exception, start: float
) -> ResultRow:
    return ResultRow(
        suite=suite,
        model="",
        variant=variant,
        repeat=0,
        case_ids=ids,
        error=f"{type(exc).__name__}: {exc}",
        latency_ms=(time.perf_counter() - start) * 1000,
    )


def _sum(values) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) if present else None


def _parse_batch_variant(variant: str) -> tuple[int, PromptVersion]:
    size, version = variant.removeprefix("batch").split("-", 1)
    if version not in VERSIONS:
        raise ValueError(f"Unknown variant {variant!r}")
    return int(size), version  # type: ignore[return-value]


def _chunks[T](items: list[T], size: int) -> list[list[T]]:
    return [items[i : i + size] for i in range(0, len(items), size)]
