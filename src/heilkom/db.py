"""Persistence layer with SQLite and optional PostgreSQL backends."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    patient_id TEXT NOT NULL,
    classification TEXT NOT NULL,
    classification_reason TEXT,
    classified_at TEXT,
    classified_by TEXT,
    retention_until TEXT,
    legal_hold INTEGER NOT NULL DEFAULT 0,
    legal_hold_reason TEXT,
    legal_hold_set_by TEXT,
    created_at TEXT NOT NULL,
    last_message_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_conversations_tenant
ON conversations (tenant_id);

CREATE INDEX IF NOT EXISTS idx_conversations_retention
ON conversations (tenant_id, classification, retention_until, legal_hold);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    sender_id TEXT NOT NULL,
    body TEXT NOT NULL,
    promoted_to_record INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation
ON messages (tenant_id, conversation_id);

CREATE TABLE IF NOT EXISTS message_reads (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    reader_id TEXT NOT NULL,
    read_at TEXT NOT NULL,
    UNIQUE (tenant_id, message_id, reader_id),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
    FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_message_reads_message
ON message_reads (tenant_id, message_id);

CREATE TABLE IF NOT EXISTS attachments (
    id TEXT PRIMARY KEY,
    message_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    storage_key TEXT NOT NULL,
    filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    encrypted INTEGER NOT NULL DEFAULT 0,
    encrypted_metadata TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE CASCADE,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_attachments_conversation
ON attachments (tenant_id, conversation_id);

CREATE INDEX IF NOT EXISTS idx_attachments_message
ON attachments (tenant_id, message_id);

CREATE TABLE IF NOT EXISTS record_entries (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    patient_id TEXT NOT NULL,
    source_message_id TEXT NOT NULL,
    source_conversation_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    retention_until TEXT NOT NULL,
    content_snapshot TEXT NOT NULL,
    UNIQUE (tenant_id, source_message_id),
    FOREIGN KEY (source_message_id) REFERENCES messages(id)
);

CREATE INDEX IF NOT EXISTS idx_records_tenant_patient
ON record_entries (tenant_id, patient_id);

CREATE TABLE IF NOT EXISTS invitations (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    patient_id TEXT,
    patient_email TEXT NOT NULL,
    first_name TEXT,
    last_name TEXT,
    birth_date TEXT,
    patient_display_name TEXT,
    token_hash TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    accepted_at TEXT,
    accepted_user_id TEXT,
    consumed_at TEXT,
    delivery_status TEXT NOT NULL DEFAULT 'PENDING',
    delivery_error_code TEXT
);

CREATE INDEX IF NOT EXISTS idx_invitations_tenant_status
ON invitations (tenant_id, status, created_at);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    display_name TEXT,
    first_name TEXT,
    last_name TEXT,
    email TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    purpose TEXT NOT NULL,
    auth_method TEXT NOT NULL DEFAULT 'local',
    avatar_storage_key TEXT,
    consent_given_at TEXT,
    deletion_status TEXT,
    deletion_requested_at TEXT,
    deletion_scheduled_at TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email
ON users (email);

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_tenant_actor
ON users (tenant_id, actor_id);

CREATE TABLE IF NOT EXISTS conversation_notification_states (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    recipient_actor_id TEXT NOT NULL,
    last_seen_at TEXT,
    first_unseen_at TEXT,
    notification_sent_at TEXT,
    reminder_stage INTEGER NOT NULL DEFAULT 0,
    last_reminder_at TEXT,
    updated_at TEXT NOT NULL,
    UNIQUE (tenant_id, conversation_id, recipient_actor_id),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_conversation_notification_due
ON conversation_notification_states (tenant_id, reminder_stage, notification_sent_at, last_reminder_at);

CREATE TABLE IF NOT EXISTS auth_otp_codes (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    email TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 5,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    consumed_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_auth_otp_email
ON auth_otp_codes (email, created_at);

CREATE INDEX IF NOT EXISTS idx_auth_otp_expiry
ON auth_otp_codes (expires_at);

CREATE TABLE IF NOT EXISTS auth_refresh_tokens (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    session_label TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_auth_refresh_user
ON auth_refresh_tokens (user_id, created_at);

CREATE INDEX IF NOT EXISTS idx_auth_refresh_expiry
ON auth_refresh_tokens (expires_at);

CREATE TABLE IF NOT EXISTS registration_challenges (
    id TEXT PRIMARY KEY,
    invitation_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    target_email TEXT NOT NULL,
    pending_password_hash TEXT NOT NULL,
    otp_code_hash TEXT NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 5,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    consumed_at TEXT,
    FOREIGN KEY (invitation_id) REFERENCES invitations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_registration_challenges_invitation
ON registration_challenges (invitation_id, created_at);

CREATE INDEX IF NOT EXISTS idx_registration_challenges_expiry
ON registration_challenges (expires_at);

CREATE TABLE IF NOT EXISTS email_suppressions (
    id TEXT PRIMARY KEY,
    email_hash TEXT NOT NULL UNIQUE,
    reason TEXT NOT NULL,
    provider_message_id TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_email_suppressions_created
ON email_suppressions (created_at);

CREATE TABLE IF NOT EXISTS tenant_branding (
    tenant_id TEXT PRIMARY KEY,
    primary_color TEXT NOT NULL DEFAULT '162 61% 26%',
    accent_color TEXT NOT NULL DEFAULT '217 82% 57%',
    logo_storage_key TEXT,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ws_tickets (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    role TEXT NOT NULL,
    purpose TEXT NOT NULL,
    ticket_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_ws_tickets_expiry
ON ws_tickets (expires_at);

CREATE TABLE IF NOT EXISTS retention_tasks (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    task_type TEXT NOT NULL,
    due_at TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (tenant_id, conversation_id, task_type),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_retention_tasks_tenant_status
ON retention_tasks (tenant_id, status);

CREATE TABLE IF NOT EXISTS audit_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    prev_hash TEXT,
    event_hash TEXT NOT NULL
);

CREATE INDEX IF NOT exists idx_audit_tenant_seq
ON audit_events (tenant_id, seq);

CREATE TABLE IF NOT EXISTS security_events (
    id TEXT PRIMARY KEY,
    tenant_id TEXT,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'LOW',
    actor_id TEXT,
    ip_address TEXT,
    user_agent TEXT,
    resource_type TEXT,
    resource_id TEXT,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT exists idx_security_events_tenant
ON security_events (tenant_id, created_at);

CREATE INDEX IF NOT exists idx_security_events_type
ON security_events (event_type);

CREATE TABLE IF NOT EXISTS breach_incidents (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    severity TEXT NOT NULL DEFAULT 'medium',
    status TEXT NOT NULL DEFAULT 'DETECTED',
    affected_data_categories_json TEXT NOT NULL DEFAULT '[]',
    affected_patients_count INTEGER NOT NULL DEFAULT 0,
    detected_at TEXT NOT NULL,
    notification_due_at TEXT,
    notified_at TEXT,
    resolved_at TEXT,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT exists idx_breach_incidents_tenant
ON breach_incidents (tenant_id);

CREATE INDEX IF NOT exists idx_breach_incidents_status
ON breach_incidents (status);

CREATE TABLE IF NOT EXISTS user_encryption_keys (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    public_key_pem TEXT NOT NULL,
    encrypted_private_key TEXT,
    salt TEXT,
    key_id TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (tenant_id, actor_id, key_id)
);

CREATE INDEX IF NOT EXISTS idx_user_encryption_keys_tenant_actor
ON user_encryption_keys (tenant_id, actor_id);

CREATE TABLE IF NOT EXISTS conversation_channel_keys (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    key_id TEXT NOT NULL,
    encrypted_key TEXT NOT NULL,
    recipient_type TEXT NOT NULL,
    recipient_id TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    UNIQUE (tenant_id, conversation_id, recipient_type, recipient_id, version)
);

CREATE INDEX IF NOT EXISTS idx_channel_keys_conversation
ON conversation_channel_keys (tenant_id, conversation_id);

CREATE INDEX IF NOT EXISTS idx_channel_keys_recipient
ON conversation_channel_keys (tenant_id, recipient_type, recipient_id);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_tenant_seq
ON audit_events (tenant_id, seq);
"""

_POSTGRES_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    patient_id TEXT NOT NULL,
    classification TEXT NOT NULL,
    classification_reason TEXT,
    classified_at TEXT,
    classified_by TEXT,
    retention_until TEXT,
    legal_hold INTEGER NOT NULL DEFAULT 0,
    legal_hold_reason TEXT,
    legal_hold_set_by TEXT,
    created_at TEXT NOT NULL,
    last_message_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_conversations_tenant
ON conversations (tenant_id);

CREATE INDEX IF NOT EXISTS idx_conversations_retention
ON conversations (tenant_id, classification, retention_until, legal_hold);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    sender_id TEXT NOT NULL,
    body TEXT NOT NULL,
    promoted_to_record INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation
ON messages (tenant_id, conversation_id);

CREATE TABLE IF NOT EXISTS message_reads (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    reader_id TEXT NOT NULL,
    read_at TEXT NOT NULL,
    UNIQUE (tenant_id, message_id, reader_id),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
    FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_message_reads_message
ON message_reads (tenant_id, message_id);

CREATE TABLE IF NOT EXISTS attachments (
    id TEXT PRIMARY KEY,
    message_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    storage_key TEXT NOT NULL,
    filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE CASCADE,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_attachments_conversation
ON attachments (tenant_id, conversation_id);

CREATE INDEX IF NOT EXISTS idx_attachments_message
ON attachments (tenant_id, message_id);

CREATE TABLE IF NOT EXISTS record_entries (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    patient_id TEXT NOT NULL,
    source_message_id TEXT NOT NULL,
    source_conversation_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    retention_until TEXT NOT NULL,
    content_snapshot TEXT NOT NULL,
    UNIQUE (tenant_id, source_message_id),
    FOREIGN KEY (source_message_id) REFERENCES messages(id)
);

CREATE INDEX IF NOT EXISTS idx_records_tenant_patient
ON record_entries (tenant_id, patient_id);

CREATE TABLE IF NOT EXISTS invitations (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    patient_id TEXT,
    patient_email TEXT NOT NULL,
    first_name TEXT,
    last_name TEXT,
    birth_date TEXT,
    patient_display_name TEXT,
    token_hash TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    accepted_at TEXT,
    accepted_user_id TEXT,
    consumed_at TEXT,
    delivery_status TEXT NOT NULL DEFAULT 'PENDING',
    delivery_error_code TEXT
);

CREATE INDEX IF NOT EXISTS idx_invitations_tenant_status
ON invitations (tenant_id, status, created_at);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    display_name TEXT,
    first_name TEXT,
    last_name TEXT,
    email TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    purpose TEXT NOT NULL,
    auth_method TEXT NOT NULL DEFAULT 'local',
    avatar_storage_key TEXT,
    consent_given_at TEXT,
    deletion_status TEXT,
    deletion_requested_at TEXT,
    deletion_scheduled_at TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email
ON users (email);

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_tenant_actor
ON users (tenant_id, actor_id);

CREATE TABLE IF NOT EXISTS conversation_notification_states (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    recipient_actor_id TEXT NOT NULL,
    last_seen_at TEXT,
    first_unseen_at TEXT,
    notification_sent_at TEXT,
    reminder_stage INTEGER NOT NULL DEFAULT 0,
    last_reminder_at TEXT,
    updated_at TEXT NOT NULL,
    UNIQUE (tenant_id, conversation_id, recipient_actor_id),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_conversation_notification_due
ON conversation_notification_states (tenant_id, reminder_stage, notification_sent_at, last_reminder_at);

CREATE TABLE IF NOT EXISTS auth_otp_codes (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    email TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 5,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    consumed_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_auth_otp_email
ON auth_otp_codes (email, created_at);

CREATE INDEX IF NOT EXISTS idx_auth_otp_expiry
ON auth_otp_codes (expires_at);

CREATE TABLE IF NOT EXISTS auth_refresh_tokens (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    session_label TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_auth_refresh_user
ON auth_refresh_tokens (user_id, created_at);

CREATE INDEX IF NOT EXISTS idx_auth_refresh_expiry
ON auth_refresh_tokens (expires_at);

CREATE TABLE IF NOT EXISTS registration_challenges (
    id TEXT PRIMARY KEY,
    invitation_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    target_email TEXT NOT NULL,
    pending_password_hash TEXT NOT NULL,
    otp_code_hash TEXT NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 5,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    consumed_at TEXT,
    FOREIGN KEY (invitation_id) REFERENCES invitations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_registration_challenges_invitation
ON registration_challenges (invitation_id, created_at);

CREATE INDEX IF NOT EXISTS idx_registration_challenges_expiry
ON registration_challenges (expires_at);

CREATE TABLE IF NOT EXISTS email_suppressions (
    id TEXT PRIMARY KEY,
    email_hash TEXT NOT NULL UNIQUE,
    reason TEXT NOT NULL,
    provider_message_id TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_email_suppressions_created
ON email_suppressions (created_at);

CREATE TABLE IF NOT EXISTS tenant_branding (
    tenant_id TEXT PRIMARY KEY,
    primary_color TEXT NOT NULL DEFAULT '162 61% 26%',
    accent_color TEXT NOT NULL DEFAULT '217 82% 57%',
    logo_storage_key TEXT,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ws_tickets (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    role TEXT NOT NULL,
    purpose TEXT NOT NULL,
    ticket_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_ws_tickets_expiry
ON ws_tickets (expires_at);

CREATE TABLE IF NOT EXISTS retention_tasks (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    task_type TEXT NOT NULL,
    due_at TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (tenant_id, conversation_id, task_type),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_retention_tasks_tenant_status
ON retention_tasks (tenant_id, status);

CREATE TABLE IF NOT EXISTS audit_events (
    seq BIGSERIAL PRIMARY KEY,
    event_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    prev_hash TEXT,
    event_hash TEXT NOT NULL
);

CREATE INDEX IF NOT exists idx_audit_tenant_seq
ON audit_events (tenant_id, seq);

CREATE TABLE IF NOT EXISTS security_events (
    id TEXT PRIMARY KEY,
    tenant_id TEXT,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'LOW',
    actor_id TEXT,
    ip_address TEXT,
    user_agent TEXT,
    resource_type TEXT,
    resource_id TEXT,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT exists idx_security_events_tenant
ON security_events (tenant_id, created_at);

CREATE INDEX IF NOT exists idx_security_events_type
ON security_events (event_type);

CREATE TABLE IF NOT EXISTS breach_incidents (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    severity TEXT NOT NULL DEFAULT 'medium',
    status TEXT NOT NULL DEFAULT 'DETECTED',
    affected_data_categories_json TEXT NOT NULL DEFAULT '[]',
    affected_patients_count INTEGER NOT NULL DEFAULT 0,
    detected_at TEXT NOT NULL,
    notification_due_at TEXT,
    notified_at TEXT,
    resolved_at TEXT,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT exists idx_breach_incidents_tenant
ON breach_incidents (tenant_id);

CREATE INDEX IF NOT exists idx_breach_incidents_status
ON breach_incidents (status);

CREATE TABLE IF NOT EXISTS user_encryption_keys (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    public_key_pem TEXT NOT NULL,
    encrypted_private_key TEXT,
    salt TEXT,
    key_id TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (tenant_id, actor_id, key_id)
);

CREATE INDEX IF NOT EXISTS idx_user_encryption_keys_tenant_actor
ON user_encryption_keys (tenant_id, actor_id);

CREATE TABLE IF NOT EXISTS conversation_channel_keys (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    key_id TEXT NOT NULL,
    encrypted_key TEXT NOT NULL,
    recipient_type TEXT NOT NULL,
    recipient_id TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    UNIQUE (tenant_id, conversation_id, recipient_type, recipient_id, version)
);

CREATE INDEX IF NOT EXISTS idx_channel_keys_conversation
ON conversation_channel_keys (tenant_id, conversation_id);

CREATE INDEX IF NOT EXISTS idx_channel_keys_recipient
ON conversation_channel_keys (tenant_id, recipient_type, recipient_id);

CREATE INDEX IF NOT EXISTS idx_audit_tenant_seq
ON audit_events (tenant_id, seq);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);
"""

_INSERT_OR_IGNORE_RE = re.compile(r"INSERT\s+OR\s+IGNORE\s+INTO", re.IGNORECASE)


def _translate_sqlite_to_postgres_query(query: str) -> str:
    translated = query

    if _INSERT_OR_IGNORE_RE.search(translated):
        translated = _INSERT_OR_IGNORE_RE.sub("INSERT INTO", translated, count=1)
        if "ON CONFLICT" not in translated.upper():
            translated = translated.rstrip()
            translated = f"{translated} ON CONFLICT DO NOTHING"

    translated = translated.replace("?", "%s")
    return translated


class _PostgresResult:
    def __init__(self, rows: list[dict[str, Any]], rowcount: int):
        self._rows = rows
        self._index = 0
        self.rowcount = rowcount

    def fetchone(self) -> dict[str, Any] | None:
        if self._index >= len(self._rows):
            return None
        value = self._rows[self._index]
        self._index += 1
        return value

    def fetchall(self) -> list[dict[str, Any]]:
        if self._index == 0:
            return list(self._rows)
        remaining = self._rows[self._index :]
        self._index = len(self._rows)
        return list(remaining)


class _PostgresConnection:
    def __init__(self, connection: Any):
        self._connection = connection

    def __enter__(self) -> "_PostgresConnection":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        try:
            if exc_type is None:
                self._connection.commit()
            else:
                self._connection.rollback()
        finally:
            self._connection.close()

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> _PostgresResult:
        translated = _translate_sqlite_to_postgres_query(query)
        with self._connection.cursor() as cursor:
            # psycopg treats '%' as placeholder markers when params are supplied.
            # Execute statements without params as plain SQL so literals like
            # "61%" in defaults remain valid.
            if params:
                cursor.execute(translated, params)
            else:
                cursor.execute(translated)
            rowcount = cursor.rowcount
            rows: list[dict[str, Any]] = []
            if cursor.description is not None:
                columns = [item.name for item in cursor.description]
                for row in cursor.fetchall():
                    rows.append(dict(zip(columns, row, strict=True)))
        return _PostgresResult(rows, rowcount)

    def executescript(self, script: str) -> None:
        statements = [segment.strip() for segment in script.split(";") if segment.strip()]
        with self._connection.cursor() as cursor:
            for statement in statements:
                cursor.execute(statement)

    def commit(self) -> None:
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()


class Database:
    def __init__(self, dsn: str):
        self.dsn = dsn
        self.backend = self._detect_backend(dsn)
        if self.backend == "sqlite":
            self.path = str(Path(dsn))
        self._initialize()

    @staticmethod
    def _detect_backend(dsn: str) -> str:
        lowered = dsn.lower()
        if lowered.startswith("postgresql://") or lowered.startswith("postgres://"):
            return "postgres"
        return "sqlite"

    def connect(self) -> Any:
        if self.backend == "sqlite":
            # Use WAL for better concurrent read/write behavior (API + worker).
            connection = sqlite3.connect(self.path, timeout=30)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA busy_timeout = 3000")
            return connection

        try:
            import psycopg
        except ImportError as exc:  # pragma: no cover - exercised only with postgres runtime
            raise RuntimeError(
                "PostgreSQL backend requires psycopg. Install with: pip install psycopg[binary]"
            ) from exc

        connection = psycopg.connect(self.dsn)
        return _PostgresConnection(connection)

    def _initialize(self) -> None:
        schema = _SQLITE_SCHEMA if self.backend == "sqlite" else _POSTGRES_SCHEMA
        with self.connect() as conn:
            conn.executescript(schema)
            self._migrate(conn)
            conn.commit()

    def _migrate(self, conn: Any) -> None:
        applied_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

        # Best-effort lock to avoid concurrent migration runners in Postgres.
        if self.backend == "postgres":
            try:
                conn.execute("LOCK TABLE schema_migrations IN EXCLUSIVE MODE")
            except Exception:
                pass

        row = conn.execute(
            "SELECT COALESCE(MAX(version), 0) AS version FROM schema_migrations"
        ).fetchone()
        current = int(row["version"] if row else 0)

        migrations: list[tuple[int, Any]] = [
            (1, self._migrate_invitations_patient_id),
            (2, self._migrate_users_auth_tables),
            (3, self._migrate_attachments_metadata),
            (4, self._migrate_invitations_identity_fields),
            (5, self._migrate_invitations_registration_fields),
            (6, self._migrate_registration_challenges),
            (7, self._migrate_email_suppressions),
            (8, self._migrate_users_display_name),
            (9, self._migrate_users_settings_fields),
            (10, self._migrate_tenant_branding),
            (11, self._migrate_refresh_session_label),
            (12, self._migrate_attachments_encryption_fields),
            (13, self._migrate_conversation_notification_states),
        ]

        for version, migrate_fn in migrations:
            if version <= current:
                continue
            migrate_fn(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (version, applied_at),
            )
            current = version

    def _migrate_invitations_patient_id(self, conn: Any) -> None:
        if self.backend == "sqlite":
            columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(invitations)").fetchall()
            }
            if "patient_id" not in columns:
                conn.execute("ALTER TABLE invitations ADD COLUMN patient_id TEXT")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_invitations_tenant_patient ON invitations (tenant_id, patient_id, created_at)"
            )
            return

        # Postgres
        conn.execute("ALTER TABLE invitations ADD COLUMN IF NOT EXISTS patient_id TEXT")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_invitations_tenant_patient ON invitations (tenant_id, patient_id, created_at)"
        )

    def _migrate_users_auth_tables(self, conn: Any) -> None:
        if self.backend == "sqlite":
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    display_name TEXT,
                    email TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users (email)")
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_tenant_actor ON users (tenant_id, actor_id)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS auth_otp_codes (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    email TEXT NOT NULL,
                    code_hash TEXT NOT NULL,
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 5,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    consumed_at TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_auth_otp_email ON auth_otp_codes (email, created_at)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_auth_otp_expiry ON auth_otp_codes (expires_at)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS auth_refresh_tokens (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked_at TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_auth_refresh_user ON auth_refresh_tokens (user_id, created_at)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_auth_refresh_expiry ON auth_refresh_tokens (expires_at)"
            )
            return

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                display_name TEXT,
                email TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                purpose TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users (email)")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_tenant_actor ON users (tenant_id, actor_id)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS auth_otp_codes (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                email TEXT NOT NULL,
                code_hash TEXT NOT NULL,
                attempt_count INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 5,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                consumed_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_auth_otp_email ON auth_otp_codes (email, created_at)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_auth_otp_expiry ON auth_otp_codes (expires_at)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS auth_refresh_tokens (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                revoked_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_auth_refresh_user ON auth_refresh_tokens (user_id, created_at)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_auth_refresh_expiry ON auth_refresh_tokens (expires_at)"
        )

    def _migrate_attachments_metadata(self, conn: Any) -> None:
        if self.backend == "sqlite":
            columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(attachments)").fetchall()
            }
            if "filename" not in columns:
                conn.execute("ALTER TABLE attachments ADD COLUMN filename TEXT")
            if "mime_type" not in columns:
                conn.execute("ALTER TABLE attachments ADD COLUMN mime_type TEXT")
            if "size_bytes" not in columns:
                conn.execute("ALTER TABLE attachments ADD COLUMN size_bytes INTEGER")
            if "sha256" not in columns:
                conn.execute("ALTER TABLE attachments ADD COLUMN sha256 TEXT")

            conn.execute(
                """
                UPDATE attachments
                SET filename = COALESCE(filename, 'attachment'),
                    mime_type = COALESCE(mime_type, 'application/octet-stream'),
                    size_bytes = COALESCE(size_bytes, 0),
                    sha256 = COALESCE(sha256, '')
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_attachments_message ON attachments (tenant_id, message_id)"
            )
            return

        conn.execute("ALTER TABLE attachments ADD COLUMN IF NOT EXISTS filename TEXT")
        conn.execute("ALTER TABLE attachments ADD COLUMN IF NOT EXISTS mime_type TEXT")
        conn.execute("ALTER TABLE attachments ADD COLUMN IF NOT EXISTS size_bytes BIGINT")
        conn.execute("ALTER TABLE attachments ADD COLUMN IF NOT EXISTS sha256 TEXT")
        conn.execute(
            """
            UPDATE attachments
            SET filename = COALESCE(filename, 'attachment'),
                mime_type = COALESCE(mime_type, 'application/octet-stream'),
                size_bytes = COALESCE(size_bytes, 0),
                sha256 = COALESCE(sha256, '')
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_attachments_message ON attachments (tenant_id, message_id)"
        )

    def _migrate_invitations_identity_fields(self, conn: Any) -> None:
        if self.backend == "sqlite":
            columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(invitations)").fetchall()
            }
            if "first_name" not in columns:
                conn.execute("ALTER TABLE invitations ADD COLUMN first_name TEXT")
            if "last_name" not in columns:
                conn.execute("ALTER TABLE invitations ADD COLUMN last_name TEXT")
            if "birth_date" not in columns:
                conn.execute("ALTER TABLE invitations ADD COLUMN birth_date TEXT")
            return

        conn.execute("ALTER TABLE invitations ADD COLUMN IF NOT EXISTS first_name TEXT")
        conn.execute("ALTER TABLE invitations ADD COLUMN IF NOT EXISTS last_name TEXT")
        conn.execute("ALTER TABLE invitations ADD COLUMN IF NOT EXISTS birth_date TEXT")

    def _migrate_invitations_registration_fields(self, conn: Any) -> None:
        if self.backend == "sqlite":
            columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(invitations)").fetchall()
            }
            if "accepted_at" not in columns:
                conn.execute("ALTER TABLE invitations ADD COLUMN accepted_at TEXT")
            if "accepted_user_id" not in columns:
                conn.execute("ALTER TABLE invitations ADD COLUMN accepted_user_id TEXT")
            if "consumed_at" not in columns:
                conn.execute("ALTER TABLE invitations ADD COLUMN consumed_at TEXT")
            if "delivery_status" not in columns:
                conn.execute("ALTER TABLE invitations ADD COLUMN delivery_status TEXT")
            if "delivery_error_code" not in columns:
                conn.execute("ALTER TABLE invitations ADD COLUMN delivery_error_code TEXT")
            conn.execute(
                """
                UPDATE invitations
                SET delivery_status = COALESCE(
                    delivery_status,
                    CASE
                        WHEN status = 'REVOKED' THEN 'FAILED'
                        ELSE 'SENT'
                    END
                )
                """
            )
            return

        conn.execute("ALTER TABLE invitations ADD COLUMN IF NOT EXISTS accepted_at TEXT")
        conn.execute("ALTER TABLE invitations ADD COLUMN IF NOT EXISTS accepted_user_id TEXT")
        conn.execute("ALTER TABLE invitations ADD COLUMN IF NOT EXISTS consumed_at TEXT")
        conn.execute("ALTER TABLE invitations ADD COLUMN IF NOT EXISTS delivery_status TEXT")
        conn.execute("ALTER TABLE invitations ADD COLUMN IF NOT EXISTS delivery_error_code TEXT")
        conn.execute(
            """
            UPDATE invitations
            SET delivery_status = COALESCE(
                delivery_status,
                CASE
                    WHEN status = 'REVOKED' THEN 'FAILED'
                    ELSE 'SENT'
                END
            )
            """
        )

    def _migrate_registration_challenges(self, conn: Any) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS registration_challenges (
                id TEXT PRIMARY KEY,
                invitation_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                target_email TEXT NOT NULL,
                pending_password_hash TEXT NOT NULL,
                otp_code_hash TEXT NOT NULL,
                attempt_count INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 5,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                consumed_at TEXT,
                FOREIGN KEY (invitation_id) REFERENCES invitations(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_registration_challenges_invitation ON registration_challenges (invitation_id, created_at)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_registration_challenges_expiry ON registration_challenges (expires_at)"
        )

    def _migrate_email_suppressions(self, conn: Any) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS email_suppressions (
                id TEXT PRIMARY KEY,
                email_hash TEXT NOT NULL UNIQUE,
                reason TEXT NOT NULL,
                provider_message_id TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_email_suppressions_created ON email_suppressions (created_at)"
        )

    def _migrate_users_display_name(self, conn: Any) -> None:
        if self.backend == "sqlite":
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
            if "display_name" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN display_name TEXT")
            return

        conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS display_name TEXT")

    def _migrate_users_settings_fields(self, conn: Any) -> None:
        if self.backend == "sqlite":
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
            if "first_name" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN first_name TEXT")
            if "last_name" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN last_name TEXT")
            if "avatar_storage_key" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN avatar_storage_key TEXT")
            if "auth_method" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN auth_method TEXT")
            if "consent_given_at" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN consent_given_at TEXT")
            if "deletion_status" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN deletion_status TEXT")
            if "deletion_requested_at" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN deletion_requested_at TEXT")
            if "deletion_scheduled_at" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN deletion_scheduled_at TEXT")
        else:
            conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS first_name TEXT")
            conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS last_name TEXT")
            conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_storage_key TEXT")
            conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS auth_method TEXT")
            conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS consent_given_at TEXT")
            conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS deletion_status TEXT")
            conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS deletion_requested_at TEXT")
            conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS deletion_scheduled_at TEXT")

        conn.execute(
            """
            UPDATE users
            SET auth_method = COALESCE(NULLIF(auth_method, ''), 'local')
            """
        )
        conn.execute(
            """
            UPDATE users
            SET consent_given_at = COALESCE(
                consent_given_at,
                (
                    SELECT MAX(i.accepted_at)
                    FROM invitations AS i
                    WHERE i.tenant_id = users.tenant_id
                      AND i.accepted_at IS NOT NULL
                      AND (
                        i.accepted_user_id = users.id
                        OR LOWER(i.patient_email) = LOWER(users.email)
                      )
                ),
                users.created_at
            )
            """
        )

    def _migrate_tenant_branding(self, conn: Any) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tenant_branding (
                tenant_id TEXT PRIMARY KEY,
                primary_color TEXT NOT NULL DEFAULT '162 61% 26%',
                accent_color TEXT NOT NULL DEFAULT '217 82% 57%',
                logo_storage_key TEXT,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL
            )
            """
        )

    def _migrate_refresh_session_label(self, conn: Any) -> None:
        if self.backend == "sqlite":
            columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(auth_refresh_tokens)").fetchall()
            }
            if "session_label" not in columns:
                conn.execute("ALTER TABLE auth_refresh_tokens ADD COLUMN session_label TEXT")
            return

        conn.execute("ALTER TABLE auth_refresh_tokens ADD COLUMN IF NOT EXISTS session_label TEXT")

    def _migrate_attachments_encryption_fields(self, conn: Any) -> None:
        if self.backend == "sqlite":
            columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(attachments)").fetchall()
            }
            if "encrypted" not in columns:
                conn.execute(
                    "ALTER TABLE attachments ADD COLUMN encrypted INTEGER NOT NULL DEFAULT 0"
                )
            if "encrypted_metadata" not in columns:
                conn.execute("ALTER TABLE attachments ADD COLUMN encrypted_metadata TEXT")
            return

        conn.execute(
            "ALTER TABLE attachments ADD COLUMN IF NOT EXISTS encrypted INTEGER NOT NULL DEFAULT 0"
        )
        conn.execute("ALTER TABLE attachments ADD COLUMN IF NOT EXISTS encrypted_metadata TEXT")

    def _migrate_conversation_notification_states(self, conn: Any) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS conversation_notification_states (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                conversation_id TEXT NOT NULL,
                recipient_actor_id TEXT NOT NULL,
                last_seen_at TEXT,
                first_unseen_at TEXT,
                notification_sent_at TEXT,
                reminder_stage INTEGER NOT NULL DEFAULT 0,
                last_reminder_at TEXT,
                updated_at TEXT NOT NULL,
                UNIQUE (tenant_id, conversation_id, recipient_actor_id),
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_conversation_notification_due ON conversation_notification_states (tenant_id, reminder_stage, notification_sent_at, last_reminder_at)"
        )
