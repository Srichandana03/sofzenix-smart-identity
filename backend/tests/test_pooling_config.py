"""Connection-pool settings apply to PostgreSQL only; SQLite keeps SQLAlchemy's defaults."""
from app.core.config import Settings
from app.db.session import make_engine, pool_options


def test_postgres_gets_sized_pool_from_settings():
    s = Settings(db_pool_size=7, db_max_overflow=3, db_pool_timeout=12, db_pool_recycle=600)
    opts = pool_options("postgresql+psycopg://u:p@db:5432/x", s)
    assert opts == {"pool_pre_ping": True, "pool_size": 7, "max_overflow": 3, "pool_timeout": 12, "pool_recycle": 600}


def test_sqlite_ignores_pool_sizing_and_still_works():
    assert pool_options("sqlite:///./x.db") == {"pool_pre_ping": True}
    eng = make_engine("sqlite://")
    with eng.connect() as c:
        assert c.exec_driver_sql("select 1").scalar() == 1
