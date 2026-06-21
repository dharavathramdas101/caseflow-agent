"""SQL checkpoint saver — works on Postgres (production) and SQLite (tests/eval).

Implements BaseCheckpointSaver from langgraph.checkpoint.base.
One row per thread_id; upserted after every node transition for crash safety.

Serialization: JsonPlusSerializer.dumps_typed() → (type_str, bytes).
Stored as JSON: {"t": type_str, "d": base64(bytes)}.
"""
from __future__ import annotations

import base64
import json
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    JsonPlusSerializer,
)
from langchain_core.runnables import RunnableConfig


class PostgresCheckpointer(BaseCheckpointSaver):
    """Sync SQL checkpointer using SQLAlchemy (Postgres or SQLite)."""

    def __init__(self, database_url: str):
        super().__init__(serde=JsonPlusSerializer())
        self._database_url = database_url
        self._engine = create_engine(database_url, pool_pre_ping=True)
        self._SessionLocal = sessionmaker(bind=self._engine, expire_on_commit=False)
        self._is_sqlite = database_url.startswith("sqlite")
        from caseflow.db import create_all_tables
        create_all_tables(self._engine)

    def _session(self) -> Session:
        return self._SessionLocal()

    @staticmethod
    def _thread_id(config: RunnableConfig) -> str:
        return config["configurable"]["thread_id"]

    def _encode(self, obj: Any) -> str:
        """Serialize to a JSON string using JsonPlusSerializer."""
        type_str, raw_bytes = self.serde.dumps_typed(obj)
        return json.dumps({"t": type_str, "d": base64.b64encode(raw_bytes).decode()})

    def _decode(self, stored: Any) -> Any:
        """Deserialize from the stored JSON string."""
        if stored is None:
            return {}
        if isinstance(stored, dict):
            # SQLAlchemy JSON column may return a dict directly
            payload = stored
        else:
            payload = json.loads(stored)
        type_str = payload["t"]
        raw_bytes = base64.b64decode(payload["d"])
        return self.serde.loads_typed((type_str, raw_bytes))

    # ------------------------------------------------------------------
    # BaseCheckpointSaver interface
    # ------------------------------------------------------------------

    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        thread_id = self._thread_id(config)
        with self._session() as session:
            row = session.execute(
                text(
                    "SELECT thread_id, checkpoint, metadata, pending_writes "
                    "FROM checkpoints WHERE thread_id = :tid"
                ),
                {"tid": thread_id},
            ).fetchone()
        if row is None:
            return None

        checkpoint = self._decode(row.checkpoint)
        metadata = self._decode(row.metadata) if row.metadata else {}
        pending_writes: list = []
        if row.pending_writes:
            pw_data = row.pending_writes
            if isinstance(pw_data, str):
                pw_data = json.loads(pw_data)
            for pw in pw_data:
                pending_writes.append(
                    (pw["task_id"], pw["channel"], self._decode(pw["value"]))
                )

        cp_id = None
        if isinstance(checkpoint, dict):
            cp_id = checkpoint.get("id")

        return CheckpointTuple(
            config={
                "configurable": {
                    "thread_id": thread_id,
                    "checkpoint_id": cp_id,
                }
            },
            checkpoint=checkpoint,
            metadata=metadata,
            parent_config=None,
            pending_writes=pending_writes,
        )

    def list(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> Iterator[CheckpointTuple]:
        thread_id = self._thread_id(config) if config else None
        query = "SELECT thread_id, checkpoint, metadata FROM checkpoints"
        params: dict = {}
        if thread_id:
            query += " WHERE thread_id = :tid"
            params["tid"] = thread_id
        query += " ORDER BY updated_at DESC"
        if limit:
            query += f" LIMIT {int(limit)}"

        with self._session() as session:
            rows = session.execute(text(query), params).fetchall()

        for row in rows:
            checkpoint = self._decode(row.checkpoint)
            metadata = self._decode(row.metadata) if row.metadata else {}
            yield CheckpointTuple(
                config={"configurable": {"thread_id": row.thread_id}},
                checkpoint=checkpoint,
                metadata=metadata,
            )

    def put(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        thread_id = self._thread_id(config)
        cp_str = self._encode(checkpoint)
        meta_str = self._encode(metadata)
        now = datetime.now(timezone.utc).isoformat()

        with self._session() as session:
            if self._is_sqlite:
                session.execute(
                    text(
                        """
                        INSERT OR REPLACE INTO checkpoints
                          (thread_id, checkpoint, metadata, pending_writes, created_at, updated_at)
                        VALUES (:tid, :cp, :meta, :pw, :now, :now)
                        """
                    ),
                    {"tid": thread_id, "cp": cp_str, "meta": meta_str, "pw": "[]", "now": now},
                )
            else:
                session.execute(
                    text(
                        """
                        INSERT INTO checkpoints
                          (thread_id, checkpoint, metadata, pending_writes, created_at, updated_at)
                        VALUES (:tid, :cp, :meta, '[]', :now, :now)
                        ON CONFLICT (thread_id) DO UPDATE
                          SET checkpoint     = EXCLUDED.checkpoint,
                              metadata       = EXCLUDED.metadata,
                              pending_writes = '[]',
                              updated_at     = EXCLUDED.updated_at
                        """
                    ),
                    {"tid": thread_id, "cp": cp_str, "meta": meta_str, "now": now},
                )
            session.commit()

        cp_id = checkpoint.get("id") if isinstance(checkpoint, dict) else None
        return {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_id": cp_id,
            }
        }

    def put_writes(
        self,
        config: RunnableConfig,
        writes: list[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        thread_id = self._thread_id(config)
        new_entries = [
            {"task_id": task_id, "channel": ch, "value": self._encode(val)}
            for ch, val in writes
        ]
        now = datetime.now(timezone.utc).isoformat()

        with self._session() as session:
            row = session.execute(
                text("SELECT pending_writes FROM checkpoints WHERE thread_id = :tid"),
                {"tid": thread_id},
            ).fetchone()
            existing: list = []
            if row and row.pending_writes:
                pw = row.pending_writes
                existing = json.loads(pw) if isinstance(pw, str) else pw
            merged = json.dumps(existing + new_entries)

            if self._is_sqlite:
                session.execute(
                    text(
                        """
                        INSERT OR REPLACE INTO checkpoints
                          (thread_id, checkpoint, metadata, pending_writes, created_at, updated_at)
                        VALUES (
                          :tid,
                          COALESCE((SELECT checkpoint FROM checkpoints WHERE thread_id=:tid), '{}'),
                          COALESCE((SELECT metadata   FROM checkpoints WHERE thread_id=:tid), '{}'),
                          :pw, :now, :now
                        )
                        """
                    ),
                    {"tid": thread_id, "pw": merged, "now": now},
                )
            else:
                session.execute(
                    text(
                        """
                        INSERT INTO checkpoints
                          (thread_id, checkpoint, metadata, pending_writes, created_at, updated_at)
                        VALUES (:tid, '{}', '{}', :pw, :now, :now)
                        ON CONFLICT (thread_id) DO UPDATE
                          SET pending_writes = :pw,
                              updated_at     = :now
                        """
                    ),
                    {"tid": thread_id, "pw": merged, "now": now},
                )
            session.commit()
