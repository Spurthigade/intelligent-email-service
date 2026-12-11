# Intelligent Email Processing Service

A locally hosted AI-powered backend service for intelligent
email classification, summarization, action-item extraction
and suggested reply generation.

## Goals

- Classify emails using user-defined topics.
- Assign priority levels with explanations.
- Summarize email threads.
- Extract deadlines and action items.
- Generate suggested replies.
- Validate structured LLM outputs.
- Process emails concurrently.
- Track model performance and reliability.
- Compare multiple local LLMs.

## Technology Stack

Python, Pydantic, Ollama, HTTPX, asyncio, FastAPI,
SQLite, Pytest and Ruff.

## Getting Started

## Prerequisites

- Git
- uv
- Ollama

## Local model setup

Start Ollama and download the primary model:

    ollama pull qwen2.5:7b

## Run the application

Backend (http://127.0.0.1:8000, SQLite database in `data/app.sqlite3`):

    cp .env.example .env
    uv sync
    uv run intelligent-email-service

Frontend (http://localhost:5173, proxies `/api` to the backend):

    cd frontend
    npm install
    npm run dev

## Testing

```bash
uv run pytest
uv run ruff check .
cd frontend && npm run typecheck && npm test
```

## Implementation Progress

- [x] Project setup
- [x] Email data models
- [x] Mock email ingestion
- [x] Local LLM integration
- [x] Email classification and priority
- [ ] Structured LLM outputs
- [ ] Thread summarization
- [ ] Action-item extraction
- [ ] Suggested replies
- [ ] Concurrent processing
- [ ] Observability
- [ ] Model evaluation
- [ ] REST API and persistence
- [ ] Gmail integration

## Privacy

The repository contains synthetic email data only.
Real email contents, credentials and access tokens must
never be committed to the repository.

## License

MIT
