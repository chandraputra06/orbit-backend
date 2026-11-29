import pytest

from app.core.config import Settings


@pytest.mark.parametrize("url", ["postgres://u:p@host:5432/db", "postgresql://u:p@host:5432/db",
                                 "postgresql+psycopg://u:p@host:5432/db"])
def test_database_url_uses_psycopg3(url):
    assert Settings(database_url=url).database_url == "postgresql+psycopg://u:p@host:5432/db"


def test_sqlite_url_untouched():
    assert Settings(database_url="sqlite://").database_url == "sqlite://"