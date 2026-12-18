import pytest


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "evil.example"},
        {"Origin": "https://evil.example"},
        {"Origin": "http://localhost:3000"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
    ],
)
def test_requests_from_other_websites_are_refused(client, headers):
    assert client.post("/sync", headers=headers).status_code == 403
    assert client.get("/sync/current").json() is None


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Origin": "http://localhost:5173", "Sec-Fetch-Site": "same-origin"},
        {"Host": "localhost:5173", "Origin": "http://localhost:5173"},
        {"Origin": "http://127.0.0.1:8000"},
    ],
)
def test_requests_from_the_app_are_allowed(client, headers):
    assert client.get("/topics", headers=headers).status_code == 200


def test_google_can_redirect_back_after_sign_in(client):
    response = client.get(
        "/auth/callback",
        headers={"Sec-Fetch-Site": "cross-site"},
        follow_redirects=False,
    )

    assert response.status_code == 307
