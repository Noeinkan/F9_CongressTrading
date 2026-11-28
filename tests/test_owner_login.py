"""Owner login for the production copy (src/api/owner_login.py)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.api import owner_login
from src.api.app import create_app

OWNER = "owner@example.com"
# The shared fixture password the secrets guard allows (tests/test_no_committed_secrets.py).
PASSWORD = "secret123"
# Werkzeug's generate_password_hash format (the one SearchForAlpha uses), hashing PASSWORD.
SCRYPT_HASH = (
    "scrypt:32768:8:1$MHpG9s181eWIN36p$7a15d9941510c8802a7986e14a2cdfc7a5d9b323641f379ab1b5f29d1cafe866"
    "80e0b0b614469743525a7b7294083e4c6fdc6a41589ca5272d0ed1f31b77972a"
)
PBKDF2_HASH = "pbkdf2:sha256:1000$CVLZCIuwHKRJX7OS$c62e0f900ce962c55a8caeeda73ba68c7ebad274aa4c0a26224a46dd21684502"


@pytest.fixture
def owner_env(monkeypatch):
    monkeypatch.delenv("DEMO_MODE", raising=False)
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    monkeypatch.delenv("APP_USERNAME", raising=False)
    monkeypatch.setenv("SITE_LOGIN_EMAIL", OWNER)
    monkeypatch.setenv("SITE_LOGIN_PASSWORD_HASH", PBKDF2_HASH)
    monkeypatch.setenv("APP_SESSION_SECRET", "s" * 40)


@pytest.fixture
def client(owner_env):
    return TestClient(create_app())


def _login(client, username=OWNER, password=PASSWORD):
    return client.post("/api/login", json={"username": username, "password": password})


@pytest.mark.parametrize("stored", [SCRYPT_HASH, PBKDF2_HASH])
def test_werkzeug_hashes_verify(stored):
    assert owner_login.check_password_hash(stored, PASSWORD)
    assert not owner_login.check_password_hash(stored, "wrong")


def test_signed_out_is_refused_and_owner_gets_in(client):
    assert client.get("/api/session").json()["authenticated"] is False
    assert client.get("/api/me").status_code == 401
    response = _login(client, username="Owner@Example.com")
    assert response.status_code == 200
    assert response.json()["user"] == OWNER
    assert client.get("/api/session").json() == {"authenticated": True, "auth_required": True, "user": OWNER}


def test_wrong_password_or_other_email_is_refused(client):
    assert _login(client, password="nope").status_code == 401
    assert _login(client, username="someone@example.com").status_code == 401
    assert client.get("/api/session").json()["authenticated"] is False


def test_five_failures_lock_the_login(client):
    for _ in range(owner_login.MAX_FAILURES):
        _login(client, password="nope")
    assert _login(client).status_code == 429


@pytest.mark.parametrize("unset", ["SITE_LOGIN_EMAIL", "APP_SESSION_SECRET"])
def test_half_configured_login_refuses_to_start(owner_env, monkeypatch, unset):
    monkeypatch.delenv(unset)
    with pytest.raises(owner_login.LoginConfigError):
        create_app()


def test_malformed_hash_refuses_to_start(owner_env, monkeypatch):
    monkeypatch.setenv("SITE_LOGIN_PASSWORD_HASH", "plain-text-password")
    with pytest.raises(owner_login.LoginConfigError):
        create_app()


def test_cannot_combine_with_demo_mode(owner_env, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    with pytest.raises(owner_login.LoginConfigError):
        create_app()
