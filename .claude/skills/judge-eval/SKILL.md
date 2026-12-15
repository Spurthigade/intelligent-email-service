---
name: judge-eval
description: Judge an eval run's Assistant outputs (conversation summaries, suggested replies, draft revisions) blind against their source emails, then rebuild the run's report. Use when the user types /judge-eval <run-id> or asks to judge or score an eval run's Assistant outputs.
---

# Judge an eval run

Argument: the run id, a folder under `evals/results/`. Run every command from the repo root.

## Rules

- **Never open `evals/results/<run-id>/judge/key.json`**, and never look at `results.jsonl` while judging: they reveal which model wrote what. Judge only what `pending` prints.
- Judge each output against **its own source emails only**. Your knowledge of the world doesn't count as support.
- A claim is **unsupported** when the emails don't state it: a name, date, amount, place, decision, promise or commitment. Paraphrase is fine; anything added is not. For revisions, the draft, the earlier instructions and the new instruction also count as sources.
- Each check is pass or fail. When unsure, fail it and say why. Give a one-line reason for every failed check.
- Judge every item the same way, whatever its writing style, and don't let the order of items influence you.

## Checks per item kind

| kind | check | passes when |
|---|---|---|
| summary | `no_unsupported_claims` | every statement is in the emails |
| summary | `covers_decisions_and_open_items` | it says who is involved, what was decided and what is still open |
| reply | `answers_latest` | it responds to what the latest email asks or needs |
| reply | `no_unsupported_claims` | it makes no facts, dates or commitments the emails don't support |
| reply | `appropriate_tone` | the tone fits the sender and the thread |
| revision | `followed_instruction` | the new instruction is carried out |
| revision | `kept_rest` | everything the instruction didn't ask to change is still there |
| revision | `no_unsupported_claims` | no new facts beyond the emails, draft and instructions |

For summaries, also list `open_items_covered`: the zero-based indexes of the labeled `open_items` that the summary mentions. Placeholders and summary length are checked by code, not by you.

## Steps

1. `uv run python -m evals.judge prepare <run-id>`. This blinds and shuffles the first repeat's outputs. Running it again keeps the existing items.
2. Repeat until `pending` prints nothing:
   1. `uv run python -m evals.judge pending <run-id> --limit 10`
   2. Judge those items, then record one verdict per line:
      ```sh
      uv run python -m evals.judge record <run-id> <<'EOF'
      {"item": "3fa2c1d0", "checks": {"no_unsupported_claims": false, "covers_decisions_and_open_items": true}, "open_items_covered": [0, 1], "reasons": {"no_unsupported_claims": "Says the meeting moved to Friday; no email says so."}}
      EOF
      ```
      `record` rejects wrong check names, missing reasons, and out-of-range `open_items_covered`. Fix the verdict and send it again.
   3. Tell the user progress every 50 items ("120/240 judged").
3. `uv run python -m evals.run --run-id <run-id> --report-only` rebuilds `report.md` with the Assistant metrics: hallucination rate, open-item recall, and the pass rate of every check.
4. **Owner spot-check.** Run `uv run python -m evals.judge sample <run-id> --n 20`. Show the user the items one at a time: source emails, the output, and the checks. **Don't show your own verdict.** Record the user's answers with `uv run python -m evals.judge record <run-id> --owner` (same format; take the reason from the user's words). Then run `uv run python -m evals.judge agreement <run-id>` and report the agreement rate, and where you were stricter or looser than the user.
5. Summarize for the user: items judged, the Assistant table from `report.md`, and the 3–5 most common failure reasons. Report numbers only; never say which model "passes".

A run interrupted at any step resumes: `pending` lists only items without a verdict.
