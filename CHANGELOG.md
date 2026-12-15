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

**Why:** Ollama on this Mac (M3, 16 GB, qwen2.5:7b) can't run calls in parallel, so sending 4 at once saved no time and only caused timeouts. A longer timeout would just hide the problem as Syncs grow.
