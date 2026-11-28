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


def transactions_csv(n_customers: int = 40) -> bytes:
    """Transaksi sintetis dengan empat pola pelanggan (aktif-besar … lama-kecil)."""
    profiles = [(3, 10, 40), (30, 4, 25), (45, 2, 12), (200, 1, 5)]   # hari terakhir, invoice, harga
    lines = ["InvoiceNo,InvoiceDate,CustomerID,Quantity,UnitPrice"]
    invoice = 1000
    for c in range(n_customers):
        days_ago, invoices, price = profiles[c % 4]
        for k in range(invoices + c % 3):
            invoice += 1
            day = 365 - days_ago - k * 7 - c % 5
            lines.append(f"{invoice},{_date(day)},{17000 + c},{2 + c % 4},{price + c % 7}")
    return "\n".join(lines).encode()


def _date(day_of_year: int) -> str:
    from datetime import date, timedelta
    return (date(2011, 1, 1) + timedelta(days=max(0, day_of_year))).isoformat()


@pytest.fixture()
def transactions_file():
    """Argumen `files=` untuk upload transaksi sintetis."""
    return {"file": ("retail.csv", transactions_csv(), "text/csv")}


@pytest.fixture()
def fitted_analysis(client, analyst_headers):
    """analysis_id yang sudah di-upload dan dijalankan model FCM + Mamdani-nya."""
    r = client.post("/api/v1/analyses", headers=analyst_headers,
                    files={"file": ("retail.csv", transactions_csv(), "text/csv")})
    assert r.status_code == 201, r.text
    analysis_id = r.json()["analysis_id"]
    assert client.post(f"/api/v1/analyses/{analysis_id}/run", headers=analyst_headers).status_code == 200
    return analysis_id