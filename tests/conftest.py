"""Fixture bersama: aplikasi FastAPI dengan SQLite in-memory dan akun uji."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base, get_db
from app.db.repositories.users import create_user
from app.main import app


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture()
def client(session_factory):
    def override():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    yield TestClient(app)        # tanpa `with` → lifespan (PostgreSQL) tidak dijalankan
    app.dependency_overrides.clear()


def _login(client, email, password):
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def admin_headers(client, session_factory):
    with session_factory() as db:
        create_user(db, "admin@orbit.id", "Admin", "admin12345", role="admin")
    return _login(client, "admin@orbit.id", "admin12345")


@pytest.fixture()
def analyst_headers(client, session_factory):
    with session_factory() as db:
        create_user(db, "analis@orbit.id", "Analis", "analis12345", role="analyst")
    return _login(client, "analis@orbit.id", "analis12345")