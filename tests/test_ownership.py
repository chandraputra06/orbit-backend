import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.db.migrations import ensure_analysis_owner_column
from app.db.models import Analysis, User
from app.db.repositories.analyses import list_owned, require_analysis
from app.db.repositories.users import create_user

ANALYSES_URL = "/api/v1/analyses"
RFM_FILE = {
    "file": ("rfm.csv", b"customer_id,recency,frequency,monetary\nA,10,3,500\nB,5,2,300\n", "text/csv")
}


@pytest.fixture()
def other_analyst_headers(session_factory):
    with session_factory() as db:
        user = create_user(db, "analis2@orbit.id", "Analis Dua", "analis2pass")
        token, _ = create_access_token(user)
    return {"Authorization": f"Bearer {token}"}


def test_upload_and_import_are_listed_only_for_their_respective_owners(
    client, analyst_headers, other_analyst_headers, transactions_file
):
    uploaded = client.post(ANALYSES_URL, headers=analyst_headers, files=transactions_file)
    assert uploaded.status_code == 201, uploaded.text

    empty_history = client.get(ANALYSES_URL, headers=other_analyst_headers)
    assert empty_history.status_code == 200
    assert empty_history.json() == []

    imported = client.post(f"{ANALYSES_URL}/import-rfm", headers=other_analyst_headers, files=RFM_FILE)
    assert imported.status_code == 201, imported.text

    for headers, created in [(analyst_headers, uploaded), (other_analyst_headers, imported)]:
        analysis_id = created.json()["analysis_id"]
        history = client.get(ANALYSES_URL, headers=headers)
        assert history.status_code == 200
        assert [item["analysis_id"] for item in history.json()] == [analysis_id]
        assert client.get(f"{ANALYSES_URL}/{analysis_id}/overview", headers=headers).status_code == 200


def test_analysis_routes_return_404_for_non_owner(client, fitted_analysis, other_analyst_headers):
    routes = [
        ("GET", "/overview", {}),
        ("GET", "/eda", {}),
        ("GET", "/dashboard", {}),
        ("GET", "/rfm", {}),
        ("GET", "/customers/17000", {}),
        ("GET", "/segments", {}),
        ("GET", "/membership-functions", {}),
        ("GET", "/rules", {}),
        ("GET", "/evaluation", {}),
        ("GET", "/insights", {}),
        ("GET", "/export", {}),
        ("POST", "/run", {}),
        ("POST", "/predict", {"json": {"recency": 10, "frequency": 3, "monetary": 500}}),
        ("POST", "/predict-batch", {"files": RFM_FILE}),
    ]
    for method, path, kwargs in routes:
        response = client.request(method, f"{ANALYSES_URL}/{fitted_analysis}{path}",
                                  headers=other_analyst_headers, **kwargs)
        assert response.status_code == 404, (method, path, response.text)
        assert response.json() == {"detail": "Analisis tidak ditemukan"}


def test_migration_preserves_legacy_analyses_but_hides_them_from_users():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        User.__table__.create(conn)
        conn.exec_driver_sql("""
            CREATE TABLE analyses (
                id VARCHAR(36) PRIMARY KEY,
                filename VARCHAR(255) NOT NULL,
                created_at DATETIME NOT NULL,
                raw_rows INTEGER NOT NULL,
                clean_rows INTEGER NOT NULL,
                summary JSON NOT NULL
            )
        """)
        conn.exec_driver_sql("INSERT INTO analyses VALUES ('legacy', 'old.csv', CURRENT_TIMESTAMP, 1, 1, '{}')")

    ensure_analysis_owner_column(engine)
    ensure_analysis_owner_column(engine)
    assert any(index["column_names"] == ["owner_id"] for index in inspect(engine).get_indexes("analyses"))

    with Session(engine) as db:
        user = create_user(db, "analyst@orbit.id", "Analyst", "analyst12345")
        legacy = db.get(Analysis, "legacy")
        assert legacy.filename == "old.csv"
        assert legacy.owner_id is None
        assert list_owned(db, user) == []
        with pytest.raises(HTTPException) as error:
            require_analysis("legacy", db, user)
        assert error.value.status_code == 404
