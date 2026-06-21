"""Database engine, session factory, and table definitions.

Uses plain JSON columns (work on both Postgres and SQLite).
On Postgres, JSON and JSONB are both supported; JSON is portable.
"""
import os
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, Column, DateTime, Integer, JSON, Text, create_engine
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://caseflow:caseflow@localhost:5432/caseflow",
)

_engine = None
_SessionLocal = None


def get_engine(url: str = DATABASE_URL, schema: str | None = None):
    global _engine
    if _engine is None:
        connect_args = {}
        if schema and "postgresql" in url:
            connect_args["options"] = f"-csearch_path={schema}"
        _engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True)
    return _engine


def new_session(url: str = DATABASE_URL, schema: str | None = None) -> Session:
    """Return a fresh session bound to a fresh engine (for per-scenario isolation)."""
    connect_args = {}
    if schema and "postgresql" in url:
        connect_args["options"] = f"-csearch_path={schema}"
    eng = create_engine(url, connect_args=connect_args, pool_pre_ping=True)
    SL = sessionmaker(bind=eng, expire_on_commit=False)
    return SL()


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class CheckpointModel(Base):
    __tablename__ = "checkpoints"

    thread_id = Column(Text, primary_key=True)
    checkpoint = Column(JSON, nullable=False)
    metadata_ = Column("metadata", JSON)
    pending_writes = Column(JSON)
    created_at = Column(DateTime(timezone=True), default=now_utc)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)


class CaseModel(Base):
    __tablename__ = "cases"

    case_id = Column(Text, primary_key=True)
    client_name = Column(Text)
    phone = Column(Text)
    email = Column(Text)
    incident_date = Column(Text)
    current_stage = Column(Text)
    simulated_day = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=now_utc)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)


class EscalationModel(Base):
    __tablename__ = "escalation_queue"

    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(Text, nullable=False)
    reason = Column(Text)
    stage_at_esc = Column(Text)
    simulated_day = Column(Integer)
    resolved = Column(Boolean, default=False)
    resolved_at = Column(DateTime(timezone=True))
    resolution = Column(Text)
    created_at = Column(DateTime(timezone=True), default=now_utc)


class StageEventModel(Base):
    __tablename__ = "stage_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(Text)
    stage = Column(Text)
    entered_day = Column(Integer)
    exited_day = Column(Integer)
    created_at = Column(DateTime(timezone=True), default=now_utc)


def create_all_tables(engine=None):
    if engine is None:
        engine = get_engine()
    Base.metadata.create_all(engine)
    # Add new columns to existing tables (idempotent — IF NOT EXISTS)
    _migrate_cases_columns(engine)


def _migrate_cases_columns(engine):
    new_cols = ["phone TEXT", "email TEXT", "incident_date TEXT"]
    with engine.connect() as conn:
        for col_def in new_cols:
            col_name = col_def.split()[0]
            try:
                conn.execute(
                    __import__("sqlalchemy").text(
                        f"ALTER TABLE cases ADD COLUMN IF NOT EXISTS {col_def}"
                    )
                )
                conn.commit()
            except Exception:
                conn.rollback()


def drop_all_tables(engine=None):
    if engine is None:
        engine = get_engine()
    Base.metadata.drop_all(engine)


def upsert_case(state: dict, engine=None) -> None:
    """Write case state to the cases table (best-effort — silently skipped on error)."""
    try:
        if engine is None:
            engine = get_engine()
        with engine.connect() as conn:
            conn.execute(
                __import__("sqlalchemy").text(
                    """
                    INSERT INTO cases
                      (case_id, client_name, phone, email, incident_date,
                       current_stage, simulated_day, created_at, updated_at)
                    VALUES
                      (:cid, :name, :phone, :email, :idate, :stage, :day, :now, :now)
                    ON CONFLICT (case_id) DO UPDATE SET
                      client_name   = COALESCE(EXCLUDED.client_name, cases.client_name),
                      phone         = COALESCE(EXCLUDED.phone, cases.phone),
                      email         = COALESCE(EXCLUDED.email, cases.email),
                      incident_date = COALESCE(EXCLUDED.incident_date, cases.incident_date),
                      current_stage = EXCLUDED.current_stage,
                      simulated_day = EXCLUDED.simulated_day,
                      updated_at    = EXCLUDED.updated_at
                    """
                ),
                {
                    "cid":   state.get("case_id"),
                    "name":  state.get("client_name") or None,
                    "phone": state.get("phone") or None,
                    "email": state.get("email") or None,
                    "idate": state.get("incident_date") or None,
                    "stage": state.get("current_stage"),
                    "day":   state.get("simulated_day", 0),
                    "now":   now_utc().isoformat(),
                },
            )
            conn.commit()
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("cases upsert skipped: %s", exc)
