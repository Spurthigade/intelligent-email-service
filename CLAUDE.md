## General Rules

- Avoid premature abstractions and unnecessary dependencies.
- Keep business logic separate from infrastructure.
- Add tests for new functionality and bug fixes.
- Before finishing, run `scripts/check.sh` and report anything that failed or was skipped.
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
