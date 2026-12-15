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

## Google sign-in setup (one time)

The app connects to your own Gmail through your own Google Cloud
OAuth client. Nothing is shared with anyone else.

1. In the [Google Cloud console](https://console.cloud.google.com/),
   create a project (or pick an existing one).
2. APIs & Services > Library: enable the **Gmail API**.
3. Google Auth Platform (OAuth consent screen): choose **External**,
   fill in the app name and your email, and add your own Gmail
   address as a **test user**.
4. Data access: add the scope
   `https://www.googleapis.com/auth/gmail.modify` (read, trash, send
   and mark as read; it cannot permanently delete mail).
5. Clients (Credentials): **Create OAuth client** of type
   **Desktop app**, then download the JSON file.
6. Save it as `client_secret.json` in the repository root, or set
   `GOOGLE_CLIENT_FILE` in `.env` to its path. `client_secret*.json`
   is git-ignored; never commit it.
7. Start the backend and frontend, open the app and click
   **Sign in with Google**. Google warns that the app is unverified;
   continue, since it is your own app.

Notes:

- The refresh token is stored in your OS keychain (service
  `intelligent-email-service`). It never reaches the browser or the
  database. **Sign out** revokes it at Google and removes it from the
  keychain; your local database is kept.
- While the OAuth app is in **Testing** status, Google expires refresh
  tokens after 7 days. The app then shows "Your Google sign-in
  expired" and you sign in again.
- The backend must run on `127.0.0.1:8000` (the defaults), since
  Google redirects back to `http://127.0.0.1:8000/auth/callback`.

## Run the application

Backend (http://127.0.0.1:8000, SQLite database in `data/app.sqlite3`):

    cp .env.example .env
    uv sync
    mkdir -p data && uv run intelligent-email-service 2>&1 | tee data/backend.log

`tee` keeps a copy of the log in `data/backend.log` (git-ignored), so a coding
agent can read it instead of you pasting it.

Frontend (http://localhost:5173, proxies `/api` to the backend):

    cd frontend
    npm install
    npm run dev

## Testing

Run every check (the same ones CI runs on pull requests):

```bash
scripts/check.sh
```

To run ruff before each commit, enable the hook once per clone:

```bash
git config core.hooksPath scripts/hooks
```

## Implementation Progress

- [x] Project setup
- [x] Email data models
- [x] Mock email ingestion
- [x] Local LLM integration
- [x] Email classification and priority
- [x] Structured LLM outputs
- [x] Thread summarization
- [ ] Action-item extraction
- [x] Suggested replies (chat refinement, send in thread)
- [x] Concurrent processing
- [ ] Observability
- [ ] Model evaluation
- [x] REST API and persistence
- [x] Google sign-in (OAuth with PKCE, keychain token storage)
- [x] Gmail integration
- [x] Topics, Sync Jobs, Auto-Trash and Trash Digests
- [x] Web UI
- [x] Model settings (Ollama, Anthropic, OpenAI)

## Privacy

The repository contains synthetic email data only.
Real email contents, credentials and access tokens must
never be committed to the repository.

## License

MIT
