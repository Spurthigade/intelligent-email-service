import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal

from evals.datasets import Dataset
from evals.results import ModelProbe, ResultStore, Suite, row_key
from evals.system import PeakMemory, swap_used_mb
from evals.systemone import SystemOneClient
from evals.tasks import (
    ASSISTANT_VARIANTS,
    DECISION_CLASSIFICATION_VARIANTS,
    DIGEST_VARIANTS,
    LLM_CLASSIFICATION_VARIANTS,
    Unit,
    decision_units,
    llm_units,
)
from intelligent_email_service.llm.base import LLMClient
from intelligent_email_service.llm.exceptions import LLMConnectionError

log = logging.getLogger("evals")

Kind = Literal["ollama", "systemone"]


@dataclass(frozen=True)
class ModelSpec:
    """`ollama:<tag>`, `systemone:<model>` or `systemone:<model>@<base url>`."""

    kind: Kind
    model: str
    base_url: str | None = None

    @property
    def name(self) -> str:
        suffix = f"@{self.base_url}" if self.base_url else ""
        return f"{self.kind}:{self.model}{suffix}"


def parse_model(spec: str) -> ModelSpec:
    kind, _, rest = spec.partition(":")
    if kind not in ("ollama", "systemone") or not rest:
        raise ValueError(f"Model must be ollama:<tag> or systemone:<model>: {spec!r}")
    model, _, base_url = rest.partition("@")
    if kind == "ollama" and base_url:
        raise ValueError(f"ollama models use the Ollama URL from settings: {spec!r}")
    return ModelSpec(kind, model, base_url or None)  # type: ignore[arg-type]


def variants_for(spec: ModelSpec, suite: Suite) -> tuple[str, ...]:
    if spec.kind == "systemone":
        return DECISION_CLASSIFICATION_VARIANTS if suite == "classification" else ()
    return {
        "classification": LLM_CLASSIFICATION_VARIANTS,
        "digest": DIGEST_VARIANTS,
        "assistant": ASSISTANT_VARIANTS,
    }[suite]


@dataclass(frozen=True)
class ModelClients:
    llm: LLMClient | None = None
    decisions: SystemOneClient | None = None


async def run_model(
    spec: ModelSpec,
    clients: ModelClients,
    dataset: Dataset,
    store: ResultStore,
    *,
    suites: list[Suite],
    repeats: int,
    variant_filter: Callable[[str], bool] = lambda _: True,
) -> ModelProbe:
    """Runs every pending request for one model; requests already stored are skipped.

    Decision models are deterministic, so they run one repeat whatever `repeats` is.
    """
    model_repeats = 1 if spec.kind == "systemone" else repeats
    probe = ModelProbe(model=spec.name, swap_before_mb=swap_used_mb())
    async with PeakMemory() as peak:
        for suite in suites:
            for variant in filter(variant_filter, variants_for(spec, suite)):
                for repeat in range(model_repeats):
                    await _run_units(
                        spec, _units(clients, dataset, suite, variant), store, repeat
                    )
    return probe.model_copy(
        update={"swap_after_mb": swap_used_mb(), "peak_used_mb": peak.peak_mb}
    )


LOAD_WORKLOADS: dict[tuple[Kind, Suite], str] = {
    ("ollama", "classification"): "batch1-global",
    ("systemone", "classification"): "decision-global",
    ("ollama", "digest"): "chunk5",
}


def load_variant(base: str, level: int) -> str:
    return f"{base}@c{level}"


def load_dataset_slice(dataset: Dataset, emails: int) -> Dataset:
    """The first `emails` classification cases, and digest cases up to `emails`."""
    digest, count = [], 0
    for case in dataset.digest:
        if count >= emails:
            break
        digest.append(case)
        count += len(case.emails)
    return dataset.model_copy(
        update={"classification": dataset.classification[:emails], "digest": digest}
    )


async def run_load(
    spec: ModelSpec,
    clients: ModelClients,
    dataset: Dataset,
    store: ResultStore,
    *,
    suites: list[Suite],
    levels: list[int],
    emails: int,
) -> list[ModelProbe]:
    """Sends up to N requests at once for each level; one probe per level.

    Ollama only runs them in parallel up to its own OLLAMA_NUM_PARALLEL.
    """
    data = load_dataset_slice(dataset, emails)
    workloads = [
        (suite, LOAD_WORKLOADS[(spec.kind, suite)])
        for suite in suites
        if (spec.kind, suite) in LOAD_WORKLOADS
    ]
    if workloads:
        suite, base = workloads[0]
        await _units(clients, data, suite, base)[0].run()
    probes = []
    for level in levels:
        probe = ModelProbe(
            model=load_variant(spec.name, level), swap_before_mb=swap_used_mb()
        )
        async with PeakMemory() as peak:
            for suite, base in workloads:
                units = [
                    replace(u, variant=load_variant(base, level))
                    for u in _units(clients, data, suite, base)
                ]
                await _run_units(spec, units, store, 0, concurrency=level)
        probes.append(
            probe.model_copy(
                update={"swap_after_mb": swap_used_mb(), "peak_used_mb": peak.peak_mb}
            )
        )
    return probes


def _units(
    clients: ModelClients, dataset: Dataset, suite: Suite, variant: str
) -> list[Unit]:
    if clients.decisions is not None:
        return decision_units(clients.decisions, dataset, variant)
    assert clients.llm is not None
    return llm_units(clients.llm, dataset, suite, variant)


async def _run_units(
    spec: ModelSpec,
    units: list[Unit],
    store: ResultStore,
    repeat: int,
    concurrency: int = 1,
) -> None:
    pending = [
        u
        for u in units
        if not store.has(row_key(u.suite, spec.name, u.variant, repeat, u.case_ids))
    ]
    if not pending:
        return
    first = pending[0]
    log.info(
        "%s %s %s repeat %d: %d requests",
        spec.name,
        first.suite,
        first.variant,
        repeat,
        len(pending),
    )
    turn = asyncio.Semaphore(concurrency)
    done = 0

    async def one(unit: Unit) -> None:
        nonlocal done
        async with turn:
            started = time.time()
            row = await unit.run()
            finished = time.time()
        if row.error and row.error.startswith(LLMConnectionError.__name__):
            raise RuntimeError(f"{spec.name} is unreachable: {row.error}")
        store.add(
            row.model_copy(
                update={
                    "model": spec.name,
                    "variant": unit.variant,
                    "repeat": repeat,
                    "started_at": started,
                    "finished_at": finished,
                }
            )
        )
        done += 1
        if done % 10 == 0 or done == len(pending):
            log.info("  %d/%d", done, len(pending))

    try:
        async with asyncio.TaskGroup() as group:
            for unit in pending:
                group.create_task(one(unit))
    except* RuntimeError as errors:
        raise errors.exceptions[0] from None
