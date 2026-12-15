# Coding Standards

Judgement rules for review. Formatting, lint and types are enforced by `scripts/check.sh`.

## Privacy

- Logs carry ids, counts, Topic names, provider and model names, and timings. Email bodies, subjects, snippets, addresses, drafts, tokens and API keys stay out of every log line, backend and browser console.
- The database holds Email metadata, Classifications and Trash Digests only (ADR 0001). Anything new that stores model output or email content needs the ADR updated first.
- Email and model text is rendered as plain text; raw HTML from either is never inserted into the page.

## Backend

- Use the vocabulary in `GLOSSARY.md` for names: Conversation, Topic, Sync Job, Trash Digest.
- Data crossing a boundary (request bodies, provider responses, model output) is validated with Pydantic; model output goes through `StructuredLLMClient`.
- Clients and stores arrive through `AppDeps` / constructor arguments, never as module-level globals, so tests can swap in the fakes.
- Tests drive the highest seam available: the API with the fake Mailbox and fake LLM, not internal functions.

## Frontend

- Components render; API calls live in `src/api/` and stateful flows in `src/hooks/`.
- Server data is narrowed with type guards in the `src/api/` parsers; `as` casts on server data fail review.
- Every async view shows its loading, error and empty states.
