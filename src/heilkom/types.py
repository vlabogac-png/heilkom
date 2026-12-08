"""Shared request and response types."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RequestContext:
    tenant_id: str
    actor_id: str
    role: str
    purpose: str
    session_id: str | None = None
    auth_method: str | None = None


@dataclass(frozen=True)
class RetentionState:
    retention_until: str | None
    legal_hold: bool


@dataclass(frozen=True)
class RecordEntry:
    source_message_id: str
    patient_id: str
    created_at: str
    retention_until: str
