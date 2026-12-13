from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from intelligent_email_service.app import create_app
from intelligent_email_service.auth.google import GMAIL_MODIFY_SCOPE
from intelligent_email_service.auth.session import AuthRequiredError, AuthSession
from tests.fake_google import CREDENTIALS, make_auth

REDIRECT_URI = "http://127.0.0.1:8000/auth/callback"


def test_auth_status_is_signed_out_before_first_sign_in(client):
    response = client.get("/auth/status")

    assert response.status_code == 200
    assert response.json() == {"status": "signed_out"}


def test_login_redirects_to_google_with_pkce_and_only_gmail_modify(client):
    response = client.get("/auth/login", follow_redirects=False)

    assert response.status_code == 307
    location = urlsplit(response.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == (
        CREDENTIALS.auth_uri
    )
    params = {k: v[0] for k, v in parse_qs(location.query).items()}
    assert params["client_id"] == CREDENTIALS.client_id
    assert params["response_type"] == "code"
    assert params["scope"] == GMAIL_MODIFY_SCOPE
    assert params["redirect_uri"] == REDIRECT_URI
    assert params["code_challenge_method"] == "S256"
    assert len(params["code_challenge"]) == 43
    assert params["state"]


def sign_in(client, google):
    login = client.get("/auth/login", follow_redirects=False)
    callback = google.consent(login.headers["location"])
    return client.get("/auth/callback", params=callback, follow_redirects=False)


def test_consenting_signs_in_and_keeps_tokens_in_the_keychain_only(
    client, google, keychain
):
    response = sign_in(client, google)

    assert response.status_code == 307
    assert response.headers["location"] == "http://localhost:5173"
    assert client.get("/auth/status").json() == {"status": "signed_in"}
    assert keychain.entries == {"google_refresh_token": "refresh-1"}
    assert "refresh-1" not in response.text
    assert "access-" not in response.text
    assert "refresh-1" not in response.headers["location"]


def assert_sign_in_failed(client, keychain, response, reason):
    assert response.status_code == 307
    assert response.headers["location"] == (
        f"http://localhost:5173?auth_error={reason}"
    )
    assert client.get("/auth/status").json() == {"status": "signed_out"}
    assert keychain.entries == {}


def test_declining_consent_stays_signed_out(client, keychain):
    login = client.get("/auth/login", follow_redirects=False)
    state = parse_qs(urlsplit(login.headers["location"]).query)["state"][0]

    response = client.get(
        "/auth/callback",
        params={"error": "access_denied", "state": state},
        follow_redirects=False,
    )

    assert_sign_in_failed(client, keychain, response, "access_denied")


def test_callback_with_unknown_state_is_rejected(client, google, keychain):
    login = client.get("/auth/login", follow_redirects=False)
    callback = google.consent(login.headers["location"])

    response = client.get(
        "/auth/callback",
        params={"code": callback["code"], "state": "forged"},
        follow_redirects=False,
    )

    assert_sign_in_failed(client, keychain, response, "invalid_state")


def test_sign_in_fails_when_gmail_access_is_unticked(client, google, keychain):
    google.granted_scope = "openid"

    response = sign_in(client, google)

    assert_sign_in_failed(client, keychain, response, "scope_not_granted")


async def test_access_token_is_kept_in_memory_and_refreshed_when_expired(
    client, google, auth, clock
):
    sign_in(client, google)

    first = await auth.access_token()
    assert await auth.access_token() == first
    assert google.refreshes == 0

    clock.now += timedelta(hours=1)
    refreshed = await auth.access_token()

    assert refreshed != first
    assert google.refreshes == 1


async def test_gmail_rejecting_the_access_token_forces_a_refresh(
    client, google, auth
):
    sign_in(client, google)
    first = await auth.access_token()

    assert await auth.access_token(force_refresh=True) != first
    assert google.refreshes == 1


async def test_stays_signed_in_after_a_restart(deps, client, google, keychain, clock):
    sign_in(client, google)

    deps.auth = make_auth(keychain, google, clock)
    with TestClient(create_app(deps)) as restarted:
        assert restarted.get("/auth/status").json() == {"status": "signed_in"}
    assert await deps.auth.access_token()
    assert google.refreshes == 1


async def test_google_rejecting_the_saved_login_asks_to_sign_in_again(
    client, google, auth, keychain, clock
):
    sign_in(client, google)
    google.expire_refresh_tokens()
    clock.now += timedelta(hours=1)

    with pytest.raises(AuthRequiredError):
        await auth.access_token()

    assert client.get("/auth/status").json() == {"status": "needs_reauth"}
    assert keychain.entries == {}
    sign_in(client, google)
    assert client.get("/auth/status").json() == {"status": "signed_in"}


async def test_sign_out_revokes_the_token_clears_the_keychain_and_keeps_data(
    client, google, auth, keychain
):
    sign_in(client, google)
    topics_before = client.get("/topics").json()

    response = client.post("/auth/logout")

    assert response.status_code == 200
    assert response.json() == {"status": "signed_out"}
    assert google.revoked == ["refresh-1"]
    assert keychain.entries == {}
    with pytest.raises(AuthRequiredError):
        await auth.access_token()
    assert client.get("/topics").json() == topics_before


def test_sign_out_succeeds_when_google_already_forgot_the_token(
    client, google, keychain
):
    sign_in(client, google)
    google.revoke_status = 400

    response = client.post("/auth/logout")

    assert response.json() == {"status": "signed_out"}
    assert keychain.entries == {}


async def test_access_token_requires_sign_in(auth):
    with pytest.raises(AuthRequiredError):
        await auth.access_token()


def test_login_explains_when_the_google_client_file_is_missing(
    deps, keychain, clock
):
    deps.auth = AuthSession(keychain, None, redirect_uri=REDIRECT_URI, clock=clock)
    with TestClient(create_app(deps)) as client:
        response = client.get("/auth/login", follow_redirects=False)

    assert response.status_code == 503
    assert "README" in response.json()["detail"]
