"""Comprehensive automated tests for Milestone M2 (Auth, Profile, POST /api/eval/token)."""

from __future__ import annotations

import secrets
import sys
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy import func, select

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import create_db_engine, get_db, get_session_factory, init_db
from app.main import app
from app.models import User
from app.services.auth_service import (
    AuthenticationError,
    PLACEHOLDER_JWT_SECRET,
    create_access_token,
    resolve_user_from_token,
)
from seed import seed_database

DATASET_DIR = PROJECT_ROOT / "dataset" / "twiggy_genie_v1"
TEST_JWT_SECRET = secrets.token_urlsafe(32)


@pytest.fixture()
def test_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", TEST_JWT_SECRET)
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "60")
    monkeypatch.setenv("APP_ENV", "test")

    db_file = tmp_path / "test_twiggy_m2.sqlite"
    engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(engine)
    seed_database(engine=engine, dataset_dir=DATASET_DIR)
    session_factory = get_session_factory(engine)

    def _override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app), session_factory
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_eval_token_exact_contract_and_allergen_normalization(test_client):
    client, session_factory = test_client
    resp = client.post(
        "/api/eval/token",
        json={
            "diet": "veg",
            "allergens": ["peanuts", "Tree Nuts", "peanuts"],
            "city": "Bengaluru",
            "budget": 500,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert list(body.keys()) == ["token"]
    token = body["token"]
    assert isinstance(token, str) and len(token) > 20

    # Verify profile via Bearer token
    prof = client.get("/api/profile", headers={"Authorization": f"Bearer {token}"})
    assert prof.status_code == 200
    pdata = prof.json()
    assert pdata["diet"] == "veg"
    assert pdata["allergens"] == ["peanut", "tree_nut"]
    assert pdata["city"] == "Bengaluru"
    assert pdata["budget"] == 500
    assert pdata["is_eval_user"] is True
    assert pdata["lat"] is not None and pdata["lng"] is not None
    assert "password_hash" not in pdata

    # Verify MCP-reusable token resolver returns the same user
    with session_factory() as db:
        resolved = resolve_user_from_token(token, db)
        assert str(resolved.id) == pdata["id"]


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg", "VEG", " Jain "])
def test_eval_token_all_four_diet_types(test_client, diet: str):
    client, _ = test_client
    resp = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": [], "city": "Mumbai", "budget": 400},
    )
    assert resp.status_code == 200
    token = resp.json()["token"]
    prof = client.get("/api/profile", headers={"Authorization": f"Bearer {token}"})
    assert prof.status_code == 200
    assert prof.json()["diet"] == diet.strip().lower()


@pytest.mark.parametrize("bad_diet", ["vegan", "pescatarian", "", "   ", 123, None])
def test_eval_token_rejects_invalid_diet(test_client, bad_diet):
    client, _ = test_client
    resp = client.post(
        "/api/eval/token",
        json={"diet": bad_diet, "allergens": [], "city": "Delhi", "budget": 500},
    )
    assert resp.status_code == 422


@pytest.mark.parametrize("missing_field", ["diet", "allergens", "city", "budget"])
def test_eval_token_rejects_missing_required_fields(test_client, missing_field: str):
    client, _ = test_client
    payload = {"diet": "veg", "allergens": ["peanut"], "city": "Pune", "budget": 350}
    del payload[missing_field]
    resp = client.post("/api/eval/token", json=payload)
    assert resp.status_code == 422


@pytest.mark.parametrize("bad_budget", [-500, -1, 0, True, False, 499.5, "500", None])
def test_eval_token_rejects_invalid_budget(test_client, bad_budget):
    client, _ = test_client
    resp = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Chennai", "budget": bad_budget},
    )
    assert resp.status_code == 422


@pytest.mark.parametrize(
    "bad_allergens",
    ["peanut", 123, {"a": "b"}, [123], [""], ["   "], [None], [True], None],
)
def test_eval_token_rejects_malformed_allergens(test_client, bad_allergens):
    client, _ = test_client
    resp = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": bad_allergens, "city": "Hyderabad", "budget": 500},
    )
    assert resp.status_code == 422


def test_eval_token_rejects_client_supplied_user_id(test_client):
    client, _ = test_client
    resp = client.post(
        "/api/eval/token",
        json={
            "diet": "veg",
            "allergens": [],
            "city": "Bengaluru",
            "budget": 500,
            "user_id": str(uuid.uuid4()),
        },
    )
    assert resp.status_code == 422


def test_two_eval_requests_create_separate_users(test_client):
    client, session_factory = test_client
    r1 = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 300},
    )
    r2 = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": ["shellfish"], "city": "Chennai", "budget": 800},
    )
    assert r1.status_code == 200 and r2.status_code == 200
    t1, t2 = r1.json()["token"], r2.json()["token"]
    assert t1 != t2

    p1 = client.get("/api/profile", headers={"Authorization": f"Bearer {t1}"}).json()
    p2 = client.get("/api/profile", headers={"Authorization": f"Bearer {t2}"}).json()
    assert p1["id"] != p2["id"]
    assert p1["diet"] == "veg" and p2["diet"] == "nonveg"
    assert p1["allergens"] == ["peanut"] and p2["allergens"] == ["shellfish"]
    assert p1["city"] == "Bengaluru" and p2["city"] == "Chennai"

    with session_factory() as db:
        eval_count = db.scalar(select(func.count(User.id)).where(User.is_eval_user.is_(True)))
        assert eval_count == 2


def test_invalid_and_expired_jwts_rejected(test_client):
    client, session_factory = test_client

    # Missing header
    assert client.get("/api/profile").status_code == 401
    # Non-bearer / malformed
    assert client.get("/api/profile", headers={"Authorization": "Basic abc"}).status_code == 401
    assert client.get("/api/profile", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401

    # Valid eval user for token checks
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]
    uid = uuid.UUID(client.get("/api/profile", headers={"Authorization": f"Bearer {tok}"}).json()["id"])

    # Wrong secret
    wrong_secret_tok = jwt.encode(
        {"sub": str(uid), "exp": 9999999999},
        "completely-different-secret-key",
        algorithm="HS256",
    )
    assert (
        client.get("/api/profile", headers={"Authorization": f"Bearer {wrong_secret_tok}"}).status_code
        == 401
    )

    # Expired token
    expired_tok = create_access_token(uid, is_eval_user=True, expires_delta=timedelta(seconds=-5))
    exp_resp = client.get("/api/profile", headers={"Authorization": f"Bearer {expired_tok}"})
    assert exp_resp.status_code == 401
    assert "expired" in exp_resp.json()["detail"].lower()

    # Token pointing to non-existent user
    ghost_tok = create_access_token(uuid.uuid4(), is_eval_user=True)
    assert (
        client.get("/api/profile", headers={"Authorization": f"Bearer {ghost_tok}"}).status_code
        == 401
    )

    # Direct service check
    with session_factory() as db:
        with pytest.raises(AuthenticationError):
            resolve_user_from_token(expired_tok, db)


def test_signup_login_and_profile_persistence(test_client):
    client, session_factory = test_client

    signup_resp = client.post(
        "/api/auth/signup",
        json={
            "email": "Alice@Example.com",
            "password": "StrongPassword123!",
            "name": "Alice",
            "city": "Bengaluru",
            "address": "Indiranagar, Bengaluru",
            "diet": "jain",
            "allergens": ["peanuts", "dairy"],
            "budget": 600,
        },
    )
    assert signup_resp.status_code == 201
    signup_data = signup_resp.json()
    assert signup_data["token_type"] == "bearer"
    assert signup_data["token"] == signup_data["access_token"]
    assert signup_data["user"]["email"] == "alice@example.com"
    assert signup_data["user"]["diet"] == "jain"
    assert signup_data["user"]["allergens"] == ["peanut", "dairy"]
    assert signup_data["user"]["is_eval_user"] is False
    assert "password_hash" not in signup_data["user"]

    # Password is hashed with bcrypt (not plaintext)
    with session_factory() as db:
        stored = db.scalar(select(User).where(User.email == "alice@example.com"))
        assert stored is not None
        assert stored.password_hash is not None
        assert stored.password_hash != "StrongPassword123!"
        assert stored.password_hash.startswith("$2")

    # Duplicate email rejected
    dup_resp = client.post(
        "/api/auth/signup",
        json={"email": "alice@example.com", "password": "AnotherPassword1!"},
    )
    assert dup_resp.status_code == 409

    # Wrong password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Successful login
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Update profile and confirm persistence on subsequent GET
    patch_resp = client.patch(
        "/api/profile",
        headers=headers,
        json={"diet": "eggetarian", "allergens": ["soy"], "city": "Pune", "budget": 450},
    )
    assert patch_resp.status_code == 200
    get_resp = client.get("/api/profile", headers=headers)
    assert get_resp.status_code == 200
    prof = get_resp.json()
    assert prof["diet"] == "eggetarian"
    assert prof["allergens"] == ["soy"]
    assert prof["city"] == "Pune"
    assert prof["budget"] == 450
    assert prof["lat"] != signup_data["user"]["lat"]  # updated to Pune centroid

    # Cannot override immutable fields via PATCH
    assert (
        client.patch("/api/profile", headers=headers, json={"id": str(uuid.uuid4())}).status_code
        == 422
    )
    assert client.patch("/api/profile", headers=headers, json={"is_eval_user": True}).status_code == 422
    assert client.patch("/api/profile", headers=headers, json={"diet": None}).status_code == 422


def test_secret_configuration_guards(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "")
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        create_access_token(uuid.uuid4())

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", PLACEHOLDER_JWT_SECRET)
    with pytest.raises(RuntimeError, match="placeholder"):
        create_access_token(uuid.uuid4())
