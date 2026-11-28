from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import settings
from app.db.models import User
from app.db.repositories.users import ensure_first_admin


def test_register_login_me(client):
    r = client.post("/api/v1/auth/register",
                    json={"email": " Budi@Orbit.ID ", "full_name": "Budi", "password": "rahasia123"})
    assert r.status_code == 201 and r.json()["role"] == "analyst" and r.json()["email"] == "budi@orbit.id"
    assert client.post("/api/v1/auth/register",
                       json={"email": "budi@orbit.id", "full_name": "B", "password": "rahasia123"}).status_code == 409

    login = client.post("/api/v1/auth/login", json={"email": "BUDI@orbit.id", "password": "rahasia123"})
    assert login.status_code == 200
    body = login.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == settings.access_token_expire_minutes * 60
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.json()["email"] == "budi@orbit.id"


def test_register_rejects_weak_input(client):
    assert client.post("/api/v1/auth/register",
                       json={"email": "bukan-email", "full_name": "X", "password": "rahasia123"}).status_code == 422
    assert client.post("/api/v1/auth/register",
                       json={"email": "a@b.id", "full_name": "X", "password": "pendek"}).status_code == 422


def test_wrong_password_and_inactive_user(client, admin_headers, session_factory):
    assert client.post("/api/v1/auth/login",
                       json={"email": "admin@orbit.id", "password": "salah"}).status_code == 401
    user = client.post("/api/v1/users", headers=admin_headers,
                       json={"email": "x@orbit.id", "full_name": "X", "password": "rahasia123"}).json()
    client.patch(f"/api/v1/users/{user['id']}", headers=admin_headers, json={"is_active": False})
    assert client.post("/api/v1/auth/login",
                       json={"email": "x@orbit.id", "password": "rahasia123"}).status_code == 403


def test_analysis_routes_require_analyst(client, admin_headers, analyst_headers):
    assert client.get("/api/v1/analyses").status_code == 401                      # tanpa token
    assert client.get("/api/v1/analyses", headers={"Authorization": "Bearer palsu"}).status_code == 401
    assert client.get("/api/v1/analyses", headers=admin_headers).status_code == 403
    assert client.get("/api/v1/analyses", headers=analyst_headers).status_code == 200
    assert client.get("/api/v1/health").status_code == 200                         # tetap publik


def test_admin_manages_users(client, admin_headers, analyst_headers):
    assert client.get("/api/v1/users", headers=analyst_headers).status_code == 403
    created = client.post("/api/v1/users", headers=admin_headers,
                          json={"email": "baru@orbit.id", "full_name": "Baru", "password": "rahasia123",
                                "role": "admin"})
    assert created.status_code == 201 and created.json()["role"] == "admin"
    uid = created.json()["id"]
    assert client.patch(f"/api/v1/users/{uid}", headers=admin_headers,
                        json={"role": "analyst", "full_name": "Baru Sekali"}).json()["full_name"] == "Baru Sekali"
    assert len(client.get("/api/v1/users", headers=admin_headers).json()) == 3
    assert client.delete(f"/api/v1/users/{uid}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/v1/users/{uid}", headers=admin_headers).status_code == 404


def test_admin_cannot_lock_themselves_out(client, admin_headers):
    me = client.get("/api/v1/auth/me", headers=admin_headers).json()
    assert client.patch(f"/api/v1/users/{me['id']}", headers=admin_headers,
                        json={"role": "analyst"}).status_code == 400
    assert client.patch(f"/api/v1/users/{me['id']}", headers=admin_headers,
                        json={"is_active": False}).status_code == 400
    assert client.delete(f"/api/v1/users/{me['id']}", headers=admin_headers).status_code == 400


def test_logout_and_role_change_revoke_token(client, admin_headers, analyst_headers):
    assert client.post("/api/v1/auth/logout", headers=analyst_headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers=analyst_headers).status_code == 401

    other = client.post("/api/v1/users", headers=admin_headers,
                        json={"email": "c@orbit.id", "full_name": "C", "password": "rahasia123"}).json()
    token = client.post("/api/v1/auth/login", json={"email": "c@orbit.id", "password": "rahasia123"}).json()
    headers = {"Authorization": f"Bearer {token['access_token']}"}
    client.patch(f"/api/v1/users/{other['id']}", headers=admin_headers, json={"role": "admin"})
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_expired_token_rejected(client, analyst_headers):
    me = client.get("/api/v1/auth/me", headers=analyst_headers).json()
    expired = jwt.encode({"sub": str(me["id"]), "ver": 0,
                          "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                         settings.jwt_secret, algorithm=settings.jwt_algorithm)
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_swagger_token_endpoint(client, analyst_headers):
    r = client.post("/api/v1/auth/token", data={"username": "analis@orbit.id", "password": "analis12345"})
    assert r.status_code == 200 and r.json()["token_type"] == "bearer"


def test_first_admin_bootstrap(session_factory, monkeypatch):
    monkeypatch.setattr(settings, "first_admin_email", "boss@orbit.id")
    monkeypatch.setattr(settings, "first_admin_password", "boss12345")
    with session_factory() as db:
        assert ensure_first_admin(db).role == "admin"
        assert ensure_first_admin(db) is None                 # tidak dibuat dua kali
        assert db.query(User).count() == 1