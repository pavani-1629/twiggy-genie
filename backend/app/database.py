"""SQLAlchemy engine, session factory, Base, and database helpers."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings, normalize_database_url


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def _configure_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_db_engine(database_url: str | None = None, echo: bool | None = None) -> Engine:
    """Create a SQLAlchemy engine for PostgreSQL (Supabase) or SQLite (tests)."""
    cfg = get_settings()
    url = normalize_database_url(database_url if database_url is not None else cfg.database_url)
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Copy backend/.env.example to backend/.env "
            "and set DATABASE_URL to your Supabase PostgreSQL connection string."
        )

    sql_echo = cfg.sql_echo if echo is None else echo
    is_sqlite = url.startswith("sqlite")

    engine_kwargs: dict = {
        "echo": sql_echo,
        "pool_pre_ping": not is_sqlite,
    }
    if is_sqlite:
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    else:
        # Sensible defaults for hosted PostgreSQL (Supabase)
        engine_kwargs["pool_size"] = 5
        engine_kwargs["max_overflow"] = 10
        engine_kwargs["pool_recycle"] = 1800

    engine = create_engine(url, **engine_kwargs)
    if is_sqlite:
        event.listen(engine, "connect", _configure_sqlite_foreign_keys)
    return engine


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Lazily initialize and return the process-wide SQLAlchemy engine."""
    global _engine
    if _engine is None:
        _engine = create_db_engine()
    return _engine


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """Return a sessionmaker bound to the provided or default engine."""
    if engine is not None:
        return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _SessionLocal


def reset_engine_cache() -> None:
    """Reset cached engine/sessionmaker (useful in tests)."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


def init_db(engine: Engine | None = None) -> None:
    """Create all declared tables if they do not already exist."""
    # Import models so metadata is fully populated before create_all.
    import app.models  # noqa: F401

    target_engine = engine if engine is not None else get_engine()
    Base.metadata.create_all(bind=target_engine)


def check_db_connection(engine: Engine | None = None) -> bool:
    """Verify database connectivity with a lightweight SELECT 1 query."""
    target_engine = engine if engine is not None else get_engine()
    with target_engine.connect() as conn:
        result = conn.execute(text("SELECT 1"))
        return result.scalar_one() == 1
