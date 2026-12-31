# Intelligent Email Service

A local, private Gmail organizer. It sorts your mail into your own **Topics**,
moves disposable mail to Gmail Trash while keeping the key facts in a **Trash
Digest**, and summarizes Conversations and drafts replies for you. By default
everything runs on your machine with a free local model (Ollama).

Terms (Topic, Conversation, Sync Job, Auto-Trash…) are defined in
[`GLOSSARY.md`](GLOSSARY.md).

## What it does

- **Sync**: pulls new Email from your whole Mailbox (Spam and archive included,
  Trash excluded) as a background **Sync Job**. The UI updates live.
- **Classification**: each new Conversation gets a Topic and a Priority
  (`high` / `medium` / `low`), judged on its **First Email only**, once. It is
  never recomputed: not on replies, new Topics or a model change.
- **Auto-Trash**: Conversations in an Auto-Trash Topic go to Gmail Trash during
  the Sync, never if Priority is `high`, and never permanently deleted.
- **Trash Digest**: one per Sync that trashed anything, with 1–2 sentences of key
  facts (amounts, dates, codes) per trashed Email.
- **Conversation drawer**: live Emails from Gmail, a summary, a suggested reply,
  chat to revise it, then send in the same Gmail thread.
- **Models**: Ollama by default; Anthropic or OpenAI with your own API key.

## Architecture

```mermaid
flowchart LR
    UI["React UI<br/>(Vite, :5173)"] -- "JSON + SSE<br/>/api proxy" --> API

    subgraph Backend["FastAPI backend (127.0.0.1:8000)"]
        API["API routes<br/>local-only guard"]
        SYNC["Sync Jobs<br/>(asyncio task, 4 Conversations at once)"]
        CLS["Classification"]
        DIG["Trash Digest writer"]
        ASSIST["Conversation assistant<br/>(summary, reply, revision)<br/>in-memory cache"]
        LLM["Structured LLM client<br/>→ Retrying client<br/>→ Active model client"]
        API --> SYNC
        API --> ASSIST
        SYNC --> CLS --> LLM
        SYNC --> DIG --> LLM
        ASSIST --> LLM
    end

    SYNC --> DB[("SQLite<br/>metadata only")]
    API --> DB
    SYNC <--> GMAIL["Gmail API<br/>(gmail.modify)"]
    ASSIST <--> GMAIL
    API --> KC["OS keychain<br/>refresh token, API keys"]
    LLM --> OLLAMA["Ollama<br/>gemma4:12b (default)"]
    LLM -.-> CLOUD["Anthropic / OpenAI<br/>(optional)"]
```

Business logic (`services/`) is independent of Gmail, the model providers,
SQLite and HTTP. Those sit behind interfaces (`mailbox/`, `llm/`, `store/`) and
have in-memory fakes for tests.

## Things to be aware of

**Privacy**
- Email bodies are never stored ([ADR 0001](docs/adr/0001-no-email-bodies-at-rest.md)).
  The database holds metadata, Classifications and Digests only. Opening a
  Conversation needs Gmail to be reachable.
- Tokens and API keys live in the OS keychain, never in the browser or database.
- The backend refuses requests that other websites make through your browser.
- Summaries, suggested replies and your edited draft stay in backend memory
  until restart, so reopening a Conversation is instant.

**Sync**
- First Sync covers the last 3 days. Later Syncs cover everything since 5 minutes
  before the last *succeeded* Sync, with no cap (Gmail can list an Email late).
- Only one Sync Job runs at a time; pressing Sync again shows the running one.
  **Stop** ends it as `failed`, keeps what was done, and the next Sync picks up
  the rest.
- Sync is checked before it starts: Ollama not running or the model not pulled
  shows a message instead.
- Auto-Trash and Topic changes apply only to Conversations classified
  afterwards. A running Sync uses the settings from when it started.
- A new reply to an auto-trashed Conversation is trashed too, unless you turned
  Auto-Trash off for its Topic or restored the Conversation in Gmail.
- Changes made directly in Gmail (archive, delete, restore) are not mirrored,
  apart from the restore case above.

**Replies**
- Replies are **drafts for you to edit**. The models still invent details in
  replies (see [Evaluation](#model-evaluation)), so read before sending.
- Sending uses exactly the To and Cc shown, asks once to confirm, and is never
  retried automatically.

**Google sign-in**
- While your OAuth app is in Testing status, Google expires the login after
  7 days. The app shows "Your Google sign-in expired"; sign in again.

## Reliability: errors, partial failure and retry

Each layer handles a different kind of failure:

| Failure | What happens |
|---|---|
| Rate limit (429), server error (5xx), dropped connection | Retried up to 2 times in the same call, exponential backoff from 1 s (max 30 s), honouring `Retry-After` |
| Timeout | Retried once |
| Invalid JSON / schema from the model | Retried once with the validation errors fed back |
| Rejected API key, other 4xx, refusal, truncated output | Never retried |
| Model output still invalid | Classification → Other Topic, marked failed. Digest entry → plain fallback entry |
| Error on one Conversation (e.g. a Gmail error) | Other Conversations carry on. The job ends `failed` with an `errors` count, the Sync Window does not advance, and the next Sync retries it |
| Same Conversation fails on 3 Syncs | Given up: Failed Classification in Other. A Conversation that couldn't be **trashed** is retried on every Sync |
| Gmail login rejected, model key rejected, model unreachable or missing | Affects everything, so the Sync stops at once |
| App stops or crashes mid-Sync | On a clean stop, and again on startup, unfinished jobs are marked `failed` ("Interrupted…"). The next Sync covers the window again |
| Crash between saving and trashing | The Conversation row and its Digest entries are saved in one transaction **before** Gmail is asked to trash. A pending trash is retried on the next Sync, and the Digest marks the entry as not trashed yet |

Ollama calls are sent **one at a time** (`OLLAMA_MAX_IN_FLIGHT = 1` in
`llm/active.py`), and the timeout counts only Ollama's own work, not queue time.
Sending 4 at once caused timeouts because Ollama ran them one after another
anyway ([CHANGELOG](CHANGELOG.md)).

## Model evaluation

Two rounds ran overnight on an Apple M3 with 16 GB RAM, local only, $0. The
datasets are synthetic (`evals/datasets/`): 150 classification emails, 52 digest
emails, 40 conversations, 20 revisions, some with hidden prompt-injection
lines. Classification and digests were scored by code against labels; 1,360
Assistant outputs were judged blind by Claude with pass/fail checks
(`/judge-eval`). Tooling: [`evals/README.md`](evals/README.md). Result
write-ups live in `evals/results/` (git-ignored).

### Models tried

| Role | Candidates |
|---|---|
| **Classifier Model** (Topic + Priority) | gemma4:12b, qwen3.5:4b, jebadiah:4b, granite4.2:3b, qwen2.5:7b; decision models tev1, tev1:0.8b, nimble, OpenJev-1.7B, laya |
| **Assistant Model** (Digest, summary, reply, revision) | gemma4:12b, qwen3.5:9b, granite4.2:8b, qwen2.5:7b |

### What was decided

| Parameter | Decision | Why |
|---|---|---|
| Model | **gemma4:12b for every role** | Best topic accuracy (84%) and priority (89%) of any classifier; lowest Assistant hallucination (21%) |
| Thinking | Off (`think: false`) | As evaluated |
| Batch size | **One email per request** | Batching 5–10 saved no time per email and mostly hurt quality |
| Priority rules | **Per-topic rules** on top of a global rubric | +10 points priority accuracy for most models |
| Few-shot | **3 examples** for classification, digest and conversation; revision zero-shot | 3-shot raised priority accuracy 4–7 points for every chat model. 1-shot can pull answers toward the example's topic |
| Conversation prompt | v2: mailbox owner line, "decided only when confirmed", "who still owes it", reply written as the owner | Replies answer the email 95% → 100%. v2 alone raised summary hallucination (it made models guess owners); 3 examples fixed it |
| Digest prompt | Original prompt (not v2) + fuller examples | The "action first" rule and short examples both lost key facts |
| Context window | 16384 | Matches the eval |
| Temperature / max output | 0.2 / 512 tokens (cloud: 4096) | `.env.example` |
| Seeded Topics | newsletters, promotions, receipts, social, other, work, bills, security, travel, personal | Each with per-topic priority rules; Auto-Trash off |

### gemma4:12b results (round 2, shipped configuration)

| Task | Quality | Mean latency | p50 | p95 |
|---|---|---|---|---|
| Classification (3-shot) | 84% topic, 89% priority, 95% High recall, 1 High email wrongly trashed of 150 | **3.0 s** / email | 2.4 s | 7.8 s |
| Trash Digest entry | 91% key facts, 97% deadlines kept | **4.0 s** / email | 3.8 s | 5.1 s |
| Summary + suggested reply (v2, 3-shot) | 21% hallucination, 93% open items recalled, 98% summaries clean, 60% replies clean | **13.7 s** / conversation | 12.3 s | 25.7 s |
| Draft revision | 100% instruction followed, 95% kept the rest, 0% hallucination | **8.7 s** | 8.3 s | 13.2 s |

A Sync costs roughly 3 s per new Conversation, plus 4 s per trashed Email.
These were measured one request at a time with other apps closed; expect
slower with a busy machine. gemma4:12b peaks near 14.8 GB of 16 GB RAM.

**Known limits.** Replies are the weak spot for every model: they decide for
you ("Yes, happy to host"), invent details (phone digits, attachments) or
occasionally follow hidden instructions. Hence replies are always drafts.

**Other strong options.** tev1 (decision model) never wrongly trashed a High
email and has an honest confidence score (at ≥90% confidence it handles 60–65%
of emails at 87–93% accuracy). qwen3.5:4b and jebadiah:4b with 3 examples reach
77% topic / 86% priority at about 1.5 s per email.

## Next steps

1. **A dedicated Classifier decision model.** Fine-tune an LLM into a decision
   model (pick from a list with a confidence score), or find an existing one
   that beats tev1 on topic accuracy. Confidence gating would let it act alone
   when sure and hand the rest to gemma4.
2. **Test Ollama parallelism.** The concurrency load run (#30) was built but not
   run. Start Ollama with `OLLAMA_NUM_PARALLEL=4` or 8, measure throughput and
   quality at 1/2/4/8 requests at once, and raise `OLLAMA_MAX_IN_FLIGHT` if it
   helps. Prompt reading may already saturate the GPU, so it may not.
3. Reword the "who still owes it" rule so models write "Alex still needs to…",
   never "Alex will…".
4. Action-item extraction and per-call production metrics are not built yet.

## Getting started

### Prerequisites

- Git, [uv](https://docs.astral.sh/uv/), Node.js, [Ollama](https://ollama.com)

### Local model

    ollama pull gemma4:12b

### Google sign-in (one time)

The app connects to your own Gmail through your own Google Cloud OAuth client.

1. In the [Google Cloud console](https://console.cloud.google.com/), create or
   pick a project.
2. APIs & Services > Library: enable the **Gmail API**.
3. Google Auth Platform (OAuth consent screen): choose **External**, fill in the
   app name and your email, and add your Gmail address as a **test user**.
4. Data access: add the scope `https://www.googleapis.com/auth/gmail.modify`
   (read, trash, send and mark as read; it cannot permanently delete mail).
5. Clients: **Create OAuth client** of type **Desktop app** and download the JSON.
6. Save it as `client_secret.json` in the repository root, or set
   `GOOGLE_CLIENT_FILE` in `.env`. `client_secret*.json` is git-ignored.
7. Start the app and click **Sign in with Google**. Google warns the app is
   unverified; continue, since it is your own.

Sign out revokes the token at Google and removes it from the keychain (service
`intelligent-email-service`); your local database is kept. The backend must run
on `127.0.0.1:8000`, because Google redirects to
`http://127.0.0.1:8000/auth/callback`.

### Run

Backend (SQLite in `data/app.sqlite3`):

    cp .env.example .env
    uv sync
    mkdir -p data && uv run intelligent-email-service 2>&1 | tee data/backend.log

`tee` keeps the log in `data/backend.log` (git-ignored) so a coding agent can
read it.

Frontend (http://localhost:5173, proxies `/api` to the backend):

    cd frontend
    npm install
    npm run dev

### Checks

    scripts/check.sh

Runs ruff, pytest, the frontend typecheck, tests and build (same as CI). To run
ruff before each commit:

    git config core.hooksPath scripts/hooks

### Evals

    scripts/eval-overnight.sh

See [`evals/README.md`](evals/README.md).

## Privacy

The repository contains synthetic email data only. Real email contents,
credentials and tokens must never be committed.
