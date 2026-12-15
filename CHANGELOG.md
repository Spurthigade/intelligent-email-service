# Model Architecture Changes

## 2026-12-14: Ollama calls run one at a time (PR #24)

**Problem:** Sync sent Ollama 4 calls at once. Ollama handles one at a time, and the 120s timeout counted the time spent waiting, so calls timed out. Sync Job 3 stopped with 3 of 9 Conversations classified.

**Change:** The app now waits its turn and sends Ollama one call at a time. The timeout counts only Ollama's own work.

| Metric | Before | After |
|---|---|---|
| Calls inside Ollama at once | 4 | 1 |
| Time per call (2,540-token email) | ~45s | ~45s |
| Time until each of 4 calls finished | 44s / 92s / 140s / 184s | ~45s each (wait not counted) |
| Calls over the 120s timeout | 2 of 4 | 0 |
| Sync of 9 Conversations | failed after 121s | ~5–7 min (estimated) |

**Why:** Ollama ran our 4 calls one after another, so sending 4 at once saved no time and only caused timeouts. A longer timeout would just hide the problem as Syncs grow.

**What we actually know:** the one-at-a-time behaviour comes from Ollama's default setting, not a hardware limit. Running calls in parallel hasn't been tested yet.

| Setting | Where | Value |
|---|---|---|
| Calls Ollama runs at once | Ollama server, `OLLAMA_NUM_PARALLEL` (outside the repo) | unset → `0` (auto) → Ollama picked 1 (`n_seq_max = 1` in `~/.ollama/logs`) |
| Calls the app sends at once | `llm/active.py`, `OLLAMA_MAX_IN_FLIGHT` | 1 |
| Conversations Sync works on at once | Sync Jobs | 4 |

**Next test (not run):** set `OLLAMA_NUM_PARALLEL=4`, restart Ollama, and rerun the 4-call benchmark. Memory looks fine (extra space for each parallel call is a few hundred MB), but reading the prompt (~35s of each ~45s call) may already use the whole GPU, so parallel calls might just each run slower. If it's faster, raise `OLLAMA_MAX_IN_FLIGHT` to match.
