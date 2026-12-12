import base64
import hashlib
from collections.abc import Callable
from datetime import datetime
from urllib.parse import parse_qs, urlsplit

import httpx

from intelligent_email_service.auth.google import (
    GMAIL_MODIFY_SCOPE,
    ClientCredentials,
    GoogleOAuthClient,
)
from intelligent_email_service.auth.secrets import SecretStore
from intelligent_email_service.auth.session import AuthSession

CREDENTIALS = ClientCredentials(
    client_id="test-client.apps.googleusercontent.com",
    client_secret="test-secret",
    auth_uri="https://accounts.google.com/o/oauth2/v2/auth",
    token_uri="https://oauth2.googleapis.com/token",
)


class FakeGoogle:
    """Google's OAuth endpoints, as an httpx.MockTransport handler."""

    def __init__(self) -> None:
        self.granted_scope = GMAIL_MODIFY_SCOPE
        self.revoked: list[str] = []
        self.refreshes = 0
        self.revoke_status = 200
        self._pending: dict[str, tuple[str, str]] = {}
        self._refresh_tokens: set[str] = set()
        self._issued = 0

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    def consent(self, authorization_url: str) -> dict[str, str]:
        """The user approves the consent screen; returns the callback query."""
        query = urlsplit(authorization_url).query
        params = {k: v[0] for k, v in parse_qs(query).items()}
        self._issued += 1
        code = f"code-{self._issued}"
        self._pending[code] = (params["code_challenge"], params["redirect_uri"])
        return {"code": code, "state": params["state"]}

    def expire_refresh_tokens(self) -> None:
        self._refresh_tokens.clear()

    def _handle(self, request: httpx.Request) -> httpx.Response:
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        if request.url.path == "/revoke":
            if self.revoke_status != 200:
                return _error(self.revoke_status, "invalid_token")
            self.revoked.append(form["token"])
            self._refresh_tokens.discard(form["token"])
            return httpx.Response(200)
        if (
            form.get("client_id") != CREDENTIALS.client_id
            or form.get("client_secret") != CREDENTIALS.client_secret
        ):
            return _error(401, "invalid_client")
        if form["grant_type"] == "authorization_code":
            return self._exchange(form)
        if form["grant_type"] == "refresh_token":
            if form["refresh_token"] not in self._refresh_tokens:
                return _error(400, "invalid_grant")
            self.refreshes += 1
            return self._tokens(refresh_token=None)
        return _error(400, "unsupported_grant_type")

    def _exchange(self, form: dict[str, str]) -> httpx.Response:
        pending = self._pending.pop(form["code"], None)
        if pending is None:
            return _error(400, "invalid_grant")
        challenge, redirect_uri = pending
        digest = hashlib.sha256(form["code_verifier"].encode()).digest()
        expected = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        if expected != challenge or form["redirect_uri"] != redirect_uri:
            return _error(400, "invalid_grant")
        refresh_token = f"refresh-{self._issued}"
        self._refresh_tokens.add(refresh_token)
        return self._tokens(refresh_token=refresh_token)

    def _tokens(self, refresh_token: str | None) -> httpx.Response:
        self._issued += 1
        body = {
            "access_token": f"access-{self._issued}",
            "expires_in": 3599,
            "scope": self.granted_scope,
            "token_type": "Bearer",
        }
        if refresh_token:
            body["refresh_token"] = refresh_token
        return httpx.Response(200, json=body)


def make_auth(
    secrets: SecretStore, google: FakeGoogle, clock: Callable[[], datetime]
) -> AuthSession:
    http_client = httpx.AsyncClient(transport=google.transport())
    return AuthSession(
        secrets,
        GoogleOAuthClient(CREDENTIALS, http_client),
        redirect_uri="http://127.0.0.1:8000/auth/callback",
        clock=clock,
    )


def _error(status: int, code: str) -> httpx.Response:
    return httpx.Response(status, json={"error": code, "error_description": code})
