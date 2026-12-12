import json
from urllib.parse import parse_qs

import httpx
import pytest

from intelligent_email_service.auth.google import (
    GoogleOAuthClient,
    InvalidGrantError,
    OAuthError,
    load_client_credentials,
)
from tests.fake_google import CREDENTIALS


def client_for(handler) -> GoogleOAuthClient:
    return GoogleOAuthClient(
        CREDENTIALS, httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )


def test_loads_desktop_client_file(tmp_path):
    path = tmp_path / "client_secret.json"
    path.write_text(
        json.dumps(
            {
                "installed": {
                    "client_id": "abc.apps.googleusercontent.com",
                    "client_secret": "shh",
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": ["http://localhost"],
                }
            }
        )
    )

    credentials = load_client_credentials(path)

    assert credentials is not None
    assert credentials.client_id == "abc.apps.googleusercontent.com"
    assert credentials.client_secret == "shh"
    assert credentials.token_uri == "https://oauth2.googleapis.com/token"


def test_missing_client_file_means_not_configured(tmp_path):
    assert load_client_credentials(tmp_path / "absent.json") is None


def test_web_client_file_is_rejected(tmp_path):
    path = tmp_path / "client_secret.json"
    path.write_text(json.dumps({"web": {"client_id": "x"}}))

    with pytest.raises(ValueError, match="Desktop app"):
        load_client_credentials(path)


async def test_refresh_posts_form_encoded_credentials():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["content_type"] = request.headers["content-type"]
        seen["form"] = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        return httpx.Response(
            200,
            json={
                "access_token": "a",
                "expires_in": 3599,
                "scope": "s",
                "token_type": "Bearer",
                "unknown": 1,
            },
        )

    tokens = await client_for(handler).refresh("r")

    assert tokens.access_token == "a"
    assert tokens.refresh_token is None
    assert seen["url"] == CREDENTIALS.token_uri
    assert seen["content_type"] == "application/x-www-form-urlencoded"
    assert seen["form"] == {
        "client_id": CREDENTIALS.client_id,
        "client_secret": CREDENTIALS.client_secret,
        "grant_type": "refresh_token",
        "refresh_token": "r",
    }


async def test_invalid_grant_is_mapped():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400, json={"error": "invalid_grant", "error_description": "Bad"}
        )

    with pytest.raises(InvalidGrantError):
        await client_for(handler).refresh("r")


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (httpx.Response(401, json={"error": "invalid_client"}), "invalid_client"),
        (httpx.Response(500, text="oops"), "http_500"),
        (httpx.Response(200, json={"nope": 1}), "invalid_response"),
    ],
)
async def test_other_token_failures_are_oauth_errors(response, code):
    with pytest.raises(OAuthError) as raised:
        await client_for(lambda request: response).refresh("r")

    assert raised.value.code == code
    assert not isinstance(raised.value, InvalidGrantError)


async def test_unreachable_google_is_an_oauth_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(OAuthError) as raised:
        await client_for(handler).revoke("r")

    assert raised.value.code == "unreachable"
