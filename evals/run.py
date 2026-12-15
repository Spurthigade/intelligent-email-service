"""Usage:
uv run python -m evals.run --models ollama:qwen3.5:4b,systemone:laya \
    --suites classification --repeats 2 [--variants batch1-global] [--run-id X]
uv run python -m evals.run --report-only --run-id X
"""

import argparse
import asyncio
import logging
from datetime import datetime
from pathlib import Path

import httpx
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from evals.datasets import load_dataset
from evals.judge import judged_metrics
from evals.report import build_report
from evals.results import ResultStore
from evals.runner import ModelClients, ModelSpec, parse_model, run_load, run_model
from evals.system import loaded_model_mb, model_exists, swap_used_mb, unload
from evals.systemone import SystemOneClient
from intelligent_email_service.config import Settings
from intelligent_email_service.llm.ollama import OllamaClient

log = logging.getLogger("evals")

EVALS_DIR = Path(__file__).parent
SUITES = ("classification", "digest", "assistant")


class EvalSettings(BaseSettings):
    ollama_base_url: str = "http://localhost:11434"
    context_window: int = Field(default=16384, gt=0)
    max_output_tokens: int = Field(default=2048, gt=0)
    timeout_seconds: float = Field(default=600, gt=0)
    swap_warning_mb: float = Field(default=2048, ge=0)

    model_config = SettingsConfigDict(
        env_file=EVALS_DIR / ".env", env_prefix="EVAL_", extra="ignore"
    )


def main() -> None:
    args = _parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    dataset = load_dataset(args.data)
    run_id = args.run_id or datetime.now().strftime("%Y%m%d-%H%M%S")
    store = ResultStore(EVALS_DIR / "results" / run_id)
    if not args.report_only:
        specs = [parse_model(m) for m in args.models.split(",") if m]
        asyncio.run(_run(specs, dataset, store, args))
    report = build_report(
        run_id,
        dataset,
        store.rows(),
        store.probes(),
        judged_metrics(store.directory),
    )
    path = store.directory / "report.md"
    path.write_text(report)
    log.info("Report: %s", path)


async def _run(specs: list[ModelSpec], dataset, store: ResultStore, args) -> None:
    settings = EvalSettings()
    swap = swap_used_mb()
    if swap is not None and swap > settings.swap_warning_mb:
        log.warning(
            "Swap in use: %.0f MB. Close other apps; timings will be noisy.", swap
        )
    timeout = httpx.Timeout(settings.timeout_seconds)
    async with httpx.AsyncClient(
        base_url=settings.ollama_base_url, timeout=timeout
    ) as ollama:
        for spec in specs:
            if spec.base_url is None and not await model_exists(ollama, spec.model):
                raise SystemExit(f"Unknown model {spec.name}: ollama pull it first")
        for spec in specs:
            async with httpx.AsyncClient(
                base_url=spec.base_url or settings.ollama_base_url, timeout=timeout
            ) as http:
                clients = _clients(spec, http, settings)
                if args.concurrency:
                    probes = await run_load(
                        spec,
                        clients,
                        dataset,
                        store,
                        suites=args.suites,
                        levels=args.concurrency,
                        emails=args.load_emails,
                    )
                else:
                    probes = [
                        await run_model(
                            spec,
                            clients,
                            dataset,
                            store,
                            suites=args.suites,
                            repeats=args.repeats,
                            variant_filter=lambda v: (
                                not args.variants or v in args.variants
                            ),
                        )
                    ]
            if spec.base_url is None:
                size, vram = await loaded_model_mb(ollama, spec.model)
                probes = [
                    p.model_copy(update={"model_size_mb": size, "model_vram_mb": vram})
                    for p in probes
                ]
                await unload(ollama, spec.model)
            for probe in probes:
                store.add_probe(probe)


def _clients(
    spec: ModelSpec, http: httpx.AsyncClient, settings: EvalSettings
) -> ModelClients:
    if spec.kind == "systemone":
        return ModelClients(decisions=SystemOneClient(http, spec.model))
    app_settings = Settings(
        _env_file=None,
        ollama_base_url=settings.ollama_base_url,
        llm_context_window=settings.context_window,
        llm_max_output_tokens=settings.max_output_tokens,
    )
    return ModelClients(llm=OllamaClient(app_settings, http, spec.model, think=False))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m evals.run")
    parser.add_argument("--models", default="", help="comma-separated model specs")
    parser.add_argument(
        "--suites",
        type=lambda s: s.split(","),
        default=list(SUITES),
        help=f"comma-separated: {', '.join(SUITES)}",
    )
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument(
        "--variants",
        type=lambda s: set(s.split(",")),
        default=set(),
        help="only these variants, e.g. batch1-global,chunk5",
    )
    parser.add_argument(
        "--concurrency",
        type=lambda s: sorted({int(n) for n in s.split(",")}),
        default=[],
        help="load run: requests at once per level, e.g. 1,2,4,8",
    )
    parser.add_argument("--load-emails", type=int, default=40)
    parser.add_argument("--run-id")
    parser.add_argument("--data", type=Path, default=EVALS_DIR / "datasets")
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args()
    if unknown := set(args.suites) - set(SUITES):
        parser.error(f"unknown suites: {', '.join(sorted(unknown))}")
    if args.concurrency and (args.repeats != 1 or args.variants):
        parser.error("--concurrency picks its own workloads; drop --repeats/--variants")
    if args.concurrency:
        log.warning(
            "Start Ollama with OLLAMA_NUM_PARALLEL >= %d, or requests just queue.",
            max(args.concurrency),
        )
    if args.report_only and not args.run_id:
        parser.error("--report-only needs --run-id")
    if not args.report_only and not args.models:
        parser.error("--models is required")
    return args


if __name__ == "__main__":
    main()
