# Project Overview

Intelligent email processing system that classifies emails,
assigns priorities, summarizes threads, extracts action items,
and generates suggested replies using LLMs.

<!-- ## Conventions

- For Python conventions, see docs/PYTHON.md.
- For TypeScript conventions, see docs/TYPESCRIPT.md.
- For React conventions, see docs/REACT.md.
- Read the relevant convention files before making changes. -->

## General Rules

- Keep solutions simple and maintainable.
- Avoid premature abstractions and unnecessary dependencies.
- Keep business logic separate from infrastructure.
- Do not modify unrelated code.
- Add tests for new functionality and bug fixes.
- Run relevant tests and checks before completing a task.
- Report any failed or skipped verification.
- Do not bloat the files with comments

## Plan Mode

- Make the plan extremely concise. Sacrifice grammar for
  the sake of concision.
- At the end of each plan, give me a list of unresolved
  questions to answer, if any.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues (`gh` CLI). See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-role vocabulary (needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: root `GLOSSARY.md` + `docs/adr/`. See `docs/agents/domain.md`.
