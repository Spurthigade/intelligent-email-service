from datetime import UTC, datetime

from fastapi.testclient import TestClient

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self, now: datetime = NOW) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


class LocalClient(TestClient):
    """Talks to the app under a local Host, as the browser does."""

    def __init__(self, app) -> None:
        super().__init__(app, base_url="http://127.0.0.1:8000")
