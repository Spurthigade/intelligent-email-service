import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

import httpx
from pydantic import BaseModel, ValidationError

GMAIL_MODIFY_SCOPE = "https://www.googleapis.com/auth/gmail.modify"
REVOKE_URI = "https://oauth2.googleapis.com/revoke"


@dataclass(frozen=True)
class ClientCredentials:
    client_id: str
    client_secret: str
    auth_uri: str
    token_uri: str


def load_client_credentials(path: Path) -> ClientCredentials | None:
    """Reads a downloaded Desktop OAuth client file; None if it doesn't exist."""
    if not path.exists():
        return None
    installed = json.loads(path.read_text()).get("installed")
    if not isinstance(installed, dict):
        raise ValueError(f"{path} is not a Desktop app OAuth client file")
    return ClientCredentials(
        client_id=installed["client_id"],
        client_secret=installed["client_secret"],
        auth_uri=installed["auth_uri"],
        token_uri=installed["token_uri"],
    )


class TokenResponse(BaseModel):
    access_token: str
    expires_in: int
    scope: str
    refresh_token: str | None = None

    @property
    def scopes(self) -> set[str]:
        return set(self.scope.split())


class OAuthError(Exception):
    """Google's OAuth endpoint failed; `code` is Google's error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class InvalidGrantError(OAuthError):
    """The code or refresh token was rejected (expired, revoked or reused)."""


class GoogleOAuthClient:
    def __init__(
        self, credentials: ClientCredentials, http_client: httpx.AsyncClient
    ) -> None:
        self._credentials = credentials
        self._http = http_client

    def authorization_url(
        self, *, redirect_uri: str, state: str, code_challenge: str
    ) -> str:
        params = {
            "client_id": self._credentials.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": GMAIL_MODIFY_SCOPE,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
        return f"{self._credentials.auth_uri}?{urlencode(params)}"

    async def exchange_code(
        self, *, code: str, code_verifier: str, redirect_uri: str
    ) -> TokenResponse:
        return await self._token_request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": code_verifier,
                "redirect_uri": redirect_uri,
            }
        )

    async def refresh(self, refresh_token: str) -> TokenResponse:
        return await self._token_request(
            {"grant_type": "refresh_token", "refresh_token": refresh_token}
        )

    async def revoke(self, token: str) -> None:
        try:
            response = await self._http.post(REVOKE_URI, data={"token": token})
        except httpx.HTTPError as error:
            raise OAuthError("unreachable") from error
        if response.is_error:
            raise _token_error(response)

    async def _token_request(self, form: dict[str, str]) -> TokenResponse:
        form = {
            "client_id": self._credentials.client_id,
            "client_secret": self._credentials.client_secret,
            **form,
        }
        try:
            response = await self._http.post(self._credentials.token_uri, data=form)
        except httpx.HTTPError as error:
            raise OAuthError("unreachable") from error
        if response.is_error:
            raise _token_error(response)
        try:
            return TokenResponse.model_validate_json(response.content)
        except ValidationError as error:
            raise OAuthError("invalid_response") from error


def _token_error(response: httpx.Response) -> OAuthError:
    try:
        code = str(response.json()["error"])
    except (ValueError, KeyError, TypeError):
        code = f"http_{response.status_code}"
    if code == "invalid_grant":
        return InvalidGrantError(code)
    return OAuthError(code)
