import logging
from collections.abc import Callable
from dataclasses import dataclass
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


def _units(
    clients: ModelClients, dataset: Dataset, suite: Suite, variant: str
) -> list[Unit]:
    if clients.decisions is not None:
        return decision_units(clients.decisions, dataset, variant)
    assert clients.llm is not None
    return llm_units(clients.llm, dataset, suite, variant)


async def _run_units(
    spec: ModelSpec, units: list[Unit], store: ResultStore, repeat: int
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
    for index, unit in enumerate(pending, 1):
        row = await unit.run()
        if row.error and row.error.startswith(LLMConnectionError.__name__):
            raise RuntimeError(f"{spec.name} is unreachable: {row.error}")
        store.add(row.model_copy(update={"model": spec.name, "repeat": repeat}))
        if index % 10 == 0 or index == len(pending):
            log.info("  %d/%d", index, len(pending))
