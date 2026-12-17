from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def pool_options(url: str, settings=None) -> dict:
    """Engine pool options. MySQL/PostgreSQL get a sized QueuePool; SQLite keeps SQLAlchemy's defaults."""
    opts: dict = {"pool_pre_ping": True}
    if not url.startswith("sqlite"):
        s = settings or get_settings()
        opts.update(pool_size=s.db_pool_size, max_overflow=s.db_max_overflow, pool_timeout=s.db_pool_timeout,
                    pool_recycle=s.db_pool_recycle)
    return opts


def make_engine(url: str):
    kwargs: dict = pool_options(url)
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if url in ("sqlite://", "sqlite:///:memory:"):
            from sqlalchemy.pool import StaticPool
            kwargs["poolclass"] = StaticPool
    if url.startswith("mysql"):
        # READ COMMITTED, PostgreSQL's default: each statement sees data committed before it started. InnoDB's
        # REPEATABLE READ would keep showing a transaction its first snapshot (stale reads after waiting for a lock).
        kwargs["isolation_level"] = "READ COMMITTED"
    engine = create_engine(url, **kwargs)
    if url.startswith("mysql"):
        @event.listens_for(engine, "reset")
        def _release_named_locks(dbapi_conn, *_):  # GET_LOCK locks belong to the connection, not the transaction
            cur = dbapi_conn.cursor()
            cur.execute("DO RELEASE_ALL_LOCKS()")
            cur.close()
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):  # enforce FKs on SQLite like Postgres does
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()
    return engine


engine = make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
