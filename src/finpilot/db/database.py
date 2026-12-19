"""Database engine and session management (Cloud SQL PostgreSQL & local SQLite)."""

from __future__ import annotations

from collections.abc import Generator
from typing import Optional

from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from finpilot.config import get_settings


class Base(DeclarativeBase):
    """Base ORM class for FinPilot AI tables."""


def create_db_engine(database_url: Optional[str] = None) -> Engine:
    url = database_url or get_settings().database_url
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, echo=False, future=True, connect_args=connect_args)


_engine: Optional[Engine] = None
_SessionLocal: Optional[sessionmaker[Session]] = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_db_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _SessionLocal


def init_db(engine: Optional[Engine] = None) -> None:
    """Create all tables if they do not exist and ensure additive columns."""
    import finpilot.db.models  # noqa: F401

    target_engine = engine or get_engine()
    Base.metadata.create_all(bind=target_engine)
    inspector = inspect(target_engine)
    if "ai_conversations" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("ai_conversations")}
        if "messages_json" not in cols:
            with target_engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE ai_conversations ADD COLUMN messages_json TEXT DEFAULT '[]'")
                )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a managed database session."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()
