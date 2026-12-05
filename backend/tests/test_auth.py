from fastapi.testclient import TestClient

from app.main import app
from app.core import security


client = TestClient(app)


def test_auth_requires_bearer_token():

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_auth_rejects_malformed_token(monkeypatch):

    monkeypatch.setattr(
        security.settings,
        "supabase_url",
        "https://example.supabase.co",
    )

    monkeypatch.setattr(
        security.settings,
        "supabase_publishable_key",
        "sb_publishable_test",
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": "Bearer not-a-valid-jwt"
        },
    )

    assert response.status_code == 401