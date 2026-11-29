from sqlalchemy import inspect
from sqlalchemy.engine import Engine


def ensure_analysis_owner_column(engine: Engine) -> None:
    """Add ownership to existing analyses tables without assigning legacy rows."""
    with engine.begin() as conn:
        dialect = conn.dialect.name
        if dialect == "sqlite":
            # Serialize schema changes and make SQLite DDL transactional.
            conn.exec_driver_sql("BEGIN IMMEDIATE")

        columns = inspect(conn).get_columns("analyses")
        if any(column["name"] == "owner_id" for column in columns):
            return

        # PostgreSQL workers can both see the old schema before either acquires the DDL lock.
        if_not_exists = "IF NOT EXISTS " if dialect == "postgresql" else ""
        conn.exec_driver_sql(
            f"ALTER TABLE analyses ADD COLUMN {if_not_exists}owner_id "
            "INTEGER REFERENCES users(id) ON DELETE CASCADE"
        )
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_analyses_owner_id ON analyses (owner_id)")
