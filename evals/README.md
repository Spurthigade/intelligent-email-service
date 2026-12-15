# Model evals

Runs candidate models over synthetic data and writes metrics, with no verdicts, to `evals/results/<run-id>/report.md`. Results are appended as they arrive, so running the same command again with the same `--run-id` resumes the run.

Unattended: `scripts/eval-overnight.sh round1` runs every step below, one model at a time. Each step is retried (results resume). It keeps the Mac awake, starts and stops the OpenJev server, logs to `evals/results/round1/overnight.log`, and shows a notification at the end. `DRY_RUN=1` prints the plan only.

```sh
# Classifier candidates (decision models run one repeat)
uv run python -m evals.run --run-id round1 --suites classification --repeats 2 \
  --models ollama:qwen3.5:4b,ollama:granite4.2:3b,ollama:qwen2.5:7b,systemone:laya,systemone:tev1:0.8b,systemone:tev1,systemone:nimble,systemone:frontierinfra/jebadiah:4b,systemone:alanhuangya/OpenJev-1.7B@http://localhost:8009

# Assistant candidates: digest twice, conversation and revision once
uv run python -m evals.run --run-id round1 --suites digest --repeats 2 \
  --models ollama:qwen3.5:9b,ollama:gemma4:12b,ollama:granite4.2:8b,ollama:qwen2.5:7b
uv run python -m evals.run --run-id round1 --suites assistant \
  --models ollama:qwen3.5:9b,ollama:gemma4:12b,ollama:granite4.2:8b,ollama:qwen2.5:7b

# Concurrency load run (finalists only, its own run id)
launchctl setenv OLLAMA_NUM_PARALLEL 8   # then quit and reopen the Ollama app
uv run python -m evals.run --run-id load1 --suites classification,digest \
  --concurrency 1,2,4,8 --models ollama:<classifier>,ollama:<assistant>
launchctl unsetenv OLLAMA_NUM_PARALLEL   # afterwards; restart Ollama again

# Rebuild the report from stored results
uv run python -m evals.run --run-id round1 --report-only
```

- `ollama:<tag>` models chat with thinking off. `systemone:<model>` models answer `/v1/systemone` on Ollama, or on `@<url>` when served elsewhere. OpenJev-1.7B, for example, is served with `wev serve --model alanhuangya/OpenJev-1.7B --port 8009`, installed outside this project.
- `--variants` limits a run to some variants:
  - Classification: `batch{1,5,10}-{global,per_topic}`, or `decision-{global,per_topic}` for decision models.
  - Digest: `chunk{1,5,10}`.
  - Assistant: `conversation`, `revision`.
- Close other apps first: the run warns when swap is already in use.
- Optional settings go in `evals/.env` with the `EVAL_` prefix: `OLLAMA_BASE_URL`, `CONTEXT_WINDOW`, `MAX_OUTPUT_TOKENS`, `TIMEOUT_SECONDS`, `SWAP_WARNING_MB`.
- `--data` defaults to `evals/datasets/`; `evals/datasets/sample/` is the tiny set the tests use.
- Assistant quality: type `/judge-eval <run-id>` in Claude Code (skill in `.claude/skills/judge-eval/`). Claude judges the first repeat blind with `python -m evals.judge`, and `--report-only` then adds the judge metrics to the report.
