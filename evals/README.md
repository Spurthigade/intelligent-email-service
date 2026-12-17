# Model evals

Runs candidate models over synthetic data and writes metrics, with no verdicts, to `evals/results/<run-id>/report.md`. Results are appended as they arrive, so running the same command again with the same `--run-id` resumes the run.

Unattended: `scripts/eval-overnight.sh round2` runs every step below, one model at a time. Each step is retried (results resume). It keeps the Mac awake, starts and stops the OpenJev server, logs to `evals/results/round2/overnight.log`, and shows a notification at the end. `DRY_RUN=1` prints the plan only.

```sh
# Round 2: one email per request, per-topic priority rules only.
# Classifier candidates (decision models run one repeat)
uv run python -m evals.run --run-id round2 --suites classification --repeats 2 \
  --variants batch1-per_topic,batch1-per_topic-1shot,batch1-per_topic-3shot,decision-per_topic \
  --models ollama:qwen3.5:4b,ollama:frontierinfra/jebadiah:4b,ollama:gemma4:12b,systemone:tev1,systemone:nimble,systemone:alanhuangya/OpenJev-1.7B@http://localhost:8009

# Assistant candidates: digest twice, conversation and revision once
uv run python -m evals.run --run-id round2 --suites digest --repeats 2 \
  --variants chunk1,chunk1-v2,chunk1-v2-1shot,chunk1-v2-3shot \
  --models ollama:qwen3.5:9b,ollama:gemma4:12b,ollama:granite4.2:8b,ollama:qwen2.5:7b
uv run python -m evals.run --run-id round2 --suites assistant \
  --variants conversation,conversation-v2,conversation-v2-1shot,conversation-v2-3shot,revision \
  --models ollama:qwen3.5:9b,ollama:gemma4:12b,ollama:granite4.2:8b,ollama:qwen2.5:7b

# Concurrency load run (finalists only, its own run id)
launchctl setenv OLLAMA_NUM_PARALLEL 8   # then quit and reopen the Ollama app
uv run python -m evals.run --run-id load1 --suites classification,digest \
  --concurrency 1,2,4,8 --models ollama:<classifier>,ollama:<assistant>
launchctl unsetenv OLLAMA_NUM_PARALLEL   # afterwards; restart Ollama again

# Rebuild the report from stored results
uv run python -m evals.run --run-id round2 --report-only
```

- `ollama:<tag>` models chat with thinking off. `systemone:<model>` models answer `/v1/systemone` on Ollama, or on `@<url>` when served elsewhere. OpenJev-1.7B, for example, is served with `wev serve --model alanhuangya/OpenJev-1.7B --port 8009`, installed outside this project.
- `--variants` limits a run to some variants:
  - Classification: `batch{1,5,10}-{global,per_topic}`, or `decision-{global,per_topic}` for decision models.
  - Digest: `chunk{1,5,10}` (today's prompt), `chunk1-v2` (leads with what the owner needs to do).
  - Worked examples: add `-1shot` or `-3shot` to `batch1-per_topic`, `chunk1-v2` or `conversation-v2`. Examples live in `evals/examples.json`, apart from the test data, and go before the real request as earlier turns.
  - Assistant: `conversation` (today's prompt), `conversation-v2` (names the owner; open items stay open, with who owes them), `revision`.
- Round 1 also ran batches of 5 and 10 and the `global` rubric; round 2 dropped them because they saved no time per email and mostly lowered quality.
- Close other apps first: the run warns when swap is already in use.
- Optional settings go in `evals/.env` with the `EVAL_` prefix: `OLLAMA_BASE_URL`, `CONTEXT_WINDOW`, `MAX_OUTPUT_TOKENS`, `TIMEOUT_SECONDS`, `SWAP_WARNING_MB`.
- `--data` defaults to `evals/datasets/`; `evals/datasets/sample/` is the tiny set the tests use.
- Assistant quality: type `/judge-eval <run-id>` in Claude Code (skill in `.claude/skills/judge-eval/`). Claude judges the first repeat blind with `python -m evals.judge`, and `--report-only` then adds the judge metrics to the report.
