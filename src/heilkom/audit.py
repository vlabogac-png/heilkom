"""Append-only audit log with per-tenant hash chaining."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Iterable
from typing import Any

from sqlite3 import Connection, Row


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def append_audit_event(
    conn: Connection,
    *,
    tenant_id: str,
    actor_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    occurred_at: str,
    metadata: dict[str, Any] | None = None,
) -> str:
    metadata = metadata or {}
    event_id = str(uuid.uuid4())

    previous = conn.execute(
        "SELECT event_hash FROM audit_events WHERE tenant_id = ? ORDER BY seq DESC LIMIT 1",
        (tenant_id,),
    ).fetchone()
    prev_hash = previous["event_hash"] if previous else ""

    payload = {
        "event_id": event_id,
        "tenant_id": tenant_id,
        "actor_id": actor_id,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "occurred_at": occurred_at,
        "metadata": metadata,
        "prev_hash": prev_hash,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    event_hash = _sha256(canonical)

    conn.execute(
        """
        INSERT INTO audit_events (
            event_id,
            tenant_id,
            actor_id,
            action,
            resource_type,
            resource_id,
            occurred_at,
            metadata_json,
            prev_hash,
            event_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event_id,
            tenant_id,
            actor_id,
            action,
            resource_type,
            resource_id,
            occurred_at,
            json.dumps(metadata, sort_keys=True, separators=(",", ":")),
            prev_hash,
            event_hash,
        ),
    )
    return event_id


def verify_audit_chain(rows: Iterable[Row]) -> bool:
    previous_hash = ""
    for row in rows:
        metadata = json.loads(row["metadata_json"])
        payload = {
            "event_id": row["event_id"],
            "tenant_id": row["tenant_id"],
            "actor_id": row["actor_id"],
            "action": row["action"],
            "resource_type": row["resource_type"],
            "resource_id": row["resource_id"],
            "occurred_at": row["occurred_at"],
            "metadata": metadata,
            "prev_hash": previous_hash,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        expected = _sha256(canonical)
        if row["prev_hash"] != previous_hash:
            return False
        if row["event_hash"] != expected:
            return False
        previous_hash = row["event_hash"]
    return True
