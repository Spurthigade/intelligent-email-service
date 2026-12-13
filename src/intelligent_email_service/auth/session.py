import asyncio
import base64
import hashlib
import logging
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from intelligent_email_service.auth.google import (
    GMAIL_MODIFY_SCOPE,
    GoogleOAuthClient,
    InvalidGrantError,
    OAuthError,
    TokenResponse,
)
from intelligent_email_service.keychain import Keychain

REFRESH_TOKEN_KEY = "google_refresh_token"
EXPIRY_MARGIN = timedelta(seconds=60)

logger = logging.getLogger(__name__)


class AuthStatus(StrEnum):
    SIGNED_OUT = "signed_out"
    SIGNED_IN = "signed_in"
    NEEDS_REAUTH = "needs_reauth"


class GoogleNotConfiguredError(Exception):
    """No OAuth client credentials file was found."""


class AuthRequiredError(Exception):
    """Not signed in, or Google rejected the saved login."""


class SignInError(Exception):
    """The sign-in callback could not be completed; `code` says why."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class _AccessToken:
    value: str
    expires_at: datetime


class AuthSession:
    """Google sign-in state. Tokens never leave this object except to Gmail."""

    def __init__(
        self,
        keychain: Keychain,
        google: GoogleOAuthClient | None,
        redirect_uri: str,
        clock: Callable[[], datetime],
    ) -> None:
        self._keychain = keychain
        self._google = google
        self._redirect_uri = redirect_uri
        self._clock = clock
        self._pending: dict[str, str] = {}
        self._access: _AccessToken | None = None
        self._needs_reauth = False
        self._lock = asyncio.Lock()

    async def status(self) -> AuthStatus:
        if await self._keychain.get(REFRESH_TOKEN_KEY):
            return AuthStatus.SIGNED_IN
        if self._needs_reauth:
            return AuthStatus.NEEDS_REAUTH
        return AuthStatus.SIGNED_OUT

    def start_login(self) -> str:
        """Returns the Google consent URL for a new PKCE login."""
        google = self._require_google()
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        self._pending[state] = verifier
        return google.authorization_url(
            redirect_uri=self._redirect_uri,
            state=state,
            code_challenge=_code_challenge(verifier),
        )

    async def complete_login(self, *, code: str, state: str) -> None:
        verifier = self._pending.pop(state, None)
        if verifier is None:
            raise SignInError("invalid_state")
        try:
            tokens = await self._require_google().exchange_code(
                code=code, code_verifier=verifier, redirect_uri=self._redirect_uri
            )
        except OAuthError as error:
            raise SignInError(error.code) from error
        if GMAIL_MODIFY_SCOPE not in tokens.scopes:
            raise SignInError("scope_not_granted")
        if not tokens.refresh_token:
            raise SignInError("no_refresh_token")
        await self._keychain.set(REFRESH_TOKEN_KEY, tokens.refresh_token)
        self._remember(tokens)
        self._needs_reauth = False

    async def access_token(self, *, force_refresh: bool = False) -> str:
        """A valid access token, refreshed when expired or when forced.

        Raises AuthRequiredError when signed out or when Google rejects the
        saved login (status becomes needs_reauth). Other refresh failures
        raise OAuthError.
        """
        async with self._lock:
            access = self._access
            if (
                access
                and not force_refresh
                and self._clock() < access.expires_at - EXPIRY_MARGIN
            ):
                return access.value
            refresh_token = await self._keychain.get(REFRESH_TOKEN_KEY)
            if not refresh_token:
                raise AuthRequiredError
            try:
                tokens = await self._require_google().refresh(refresh_token)
            except InvalidGrantError as error:
                await self._forget()
                self._needs_reauth = True
                raise AuthRequiredError from error
            self._remember(tokens)
            return tokens.access_token

    async def reject_login(self) -> None:
        """Google refused a fresh access token; the user must sign in again."""
        async with self._lock:
            await self._forget()
            self._needs_reauth = True

    async def sign_out(self) -> None:
        """Revokes the app's access at Google and clears the keychain."""
        async with self._lock:
            refresh_token = await self._keychain.get(REFRESH_TOKEN_KEY)
            if refresh_token and self._google is not None:
                try:
                    await self._google.revoke(refresh_token)
                except OAuthError as error:
                    logger.warning("Google token revocation failed: %s", error.code)
            await self._forget()
            self._needs_reauth = False

    async def _forget(self) -> None:
        await self._keychain.delete(REFRESH_TOKEN_KEY)
        self._access = None

    def _remember(self, tokens: TokenResponse) -> None:
        expires_at = self._clock() + timedelta(seconds=tokens.expires_in)
        self._access = _AccessToken(tokens.access_token, expires_at)

    def _require_google(self) -> GoogleOAuthClient:
        if self._google is None:
            raise GoogleNotConfiguredError
        return self._google


def _code_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
