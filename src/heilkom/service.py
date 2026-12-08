"""Core HeilKom business logic with strict tenant isolation."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from typing import Any, Callable, TypeVar

from cryptography.exceptions import InvalidTag
from PIL import Image, UnidentifiedImageError

from heilkom import email_service
from heilkom.audit import append_audit_event, verify_audit_chain
from heilkom.auth import mint_hs256_token
from heilkom.constants import (
    INVITATION_ACCEPTED,
    INVITATION_DELIVERY_FAILED,
    INVITATION_DELIVERY_PENDING,
    INVITATION_DELIVERY_SENT,
    INVITATION_EXPIRED,
    INVITATION_OPEN,
    INVITATION_REVOKED,
    INVITATION_STATUSES,
    PURPOSE_COMPLIANCE,
    PURPOSE_DSAR,
    PURPOSE_TREATMENT,
    PURPOSES,
    RECORD_RETENTION_DAYS,
    ROLE_DPO_AUDITOR,
    ROLE_PATIENT,
    ROLE_PRACTICE_ADMIN,
    ROLE_PRACTITIONER,
)
from heilkom.db import Database
from heilkom.encryption import CryptoEngine, EncryptedData, get_server_key_manager
from heilkom.errors import ApiError
from heilkom.security import (
    assert_purpose,
    assert_role,
    validate_context,
    validate_identifier,
    validate_storage_key,
)
from heilkom.storage import StorageBackend, sanitize_filename
from heilkom.types import RequestContext

_T = TypeVar("_T")
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_HSL_PATTERN = re.compile(r"^(\d{1,3})\s+(\d{1,3})%\s+(\d{1,3})%$")
_WEAK_PASSWORDS = {
    "password",
    "password123",
    "12345678",
    "123456789",
    "1234567890",
    "qwerty123",
    "admin1234",
    "letmein123",
    "welcome123",
    "heilkom123",
}
_DEFAULT_DISPLAY_NAMES_BY_ROLE = {
    ROLE_PRACTITIONER: "Heilpraktiker",
    ROLE_PATIENT: "Patient",
    ROLE_PRACTICE_ADMIN: "Praxis-Admin",
    ROLE_DPO_AUDITOR: "Datenschutz",
}
_AVATAR_ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
_BRANDING_LOGO_ALLOWED_MIME_TYPES = {"image/png", "image/jpeg", "image/webp"}


class HeilKomService:
    def __init__(self, db: Database, storage: StorageBackend | None = None):
        self.db = db
        self.storage = storage
        self._write_retry_max_attempts = 4
        self._write_retry_base_delay_seconds = 0.05
        self._max_conversation_page_size = 100
        self._max_message_page_size = 200
        self._max_invitation_page_size = 200
        self._max_message_preview_length = 120
        try:
            self._max_message_body_chars = int(os.getenv("HEILKOM_MAX_MESSAGE_BODY_CHARS", "50000"))
        except Exception:
            self._max_message_body_chars = 50000
        if self._max_message_body_chars < 1000:
            self._max_message_body_chars = 1000

    @staticmethod
    def _utc_now(value: datetime | None = None) -> datetime:
        if value is None:
            value = datetime.now(timezone.utc)
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).replace(microsecond=0)

    @staticmethod
    def _to_iso(value: datetime) -> str:
        return HeilKomService._utc_now(value).isoformat()

    @staticmethod
    def _from_iso(value: str) -> datetime:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    @staticmethod
    def _row_to_dict(row: Any) -> dict[str, Any]:
        return dict(row) if row is not None else {}

    @staticmethod
    def _hash_secret(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    @staticmethod
    def _hash_pii(value: str) -> str:
        """Hash PII for audit metadata so the audit chain can be kept immutable without storing raw PII."""
        key = os.getenv("HEILKOM_AUDIT_PII_HASH_KEY", "")
        if not key:
            env_name = (os.getenv("HEILKOM_ENV", "development") or "development").strip().lower()
            if env_name == "production":
                raise RuntimeError("HEILKOM_AUDIT_PII_HASH_KEY is required in production")
            return HeilKomService._hash_secret(value)
        return hmac.new(key.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()

    @staticmethod
    def _normalize_email(value: str) -> str:
        email = (value or "").strip().lower()
        if not _EMAIL_PATTERN.fullmatch(email):
            raise ApiError(400, "invalid_email")
        return email

    @staticmethod
    def _mask_email(value: str) -> str:
        email = (value or "").strip()
        if "@" not in email:
            return "***"
        local, domain = email.split("@", 1)
        if len(local) <= 2:
            masked_local = f"{local[:1]}***"
        else:
            masked_local = f"{local[:2]}***"
        return f"{masked_local}@{domain}"

    @staticmethod
    def _validate_new_password(password: str) -> None:
        if not isinstance(password, str):
            raise ApiError(400, "invalid_password")
        candidate = password.strip()
        if len(candidate) < 12:
            raise ApiError(400, "password_too_weak")
        normalized = candidate.lower()
        if normalized in _WEAK_PASSWORDS:
            raise ApiError(400, "password_too_weak")
        # Reject very low-entropy repeated characters.
        if len(set(candidate)) <= 2:
            raise ApiError(400, "password_too_weak")

    def _trim_message_preview(self, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            return None
        if self._is_encrypted_message_body(normalized):
            return "Verschluesselte Nachricht"
        if len(normalized) <= self._max_message_preview_length:
            return normalized
        clipped = normalized[: self._max_message_preview_length - 3].rstrip()
        return f"{clipped}..."

    @staticmethod
    def _is_encrypted_message_body(value: str | None) -> bool:
        if not value or not isinstance(value, str):
            return False
        try:
            payload = json.loads(value)
        except Exception:
            return False
        return bool(
            isinstance(payload, dict)
            and payload.get("encrypted") is True
            and payload.get("payload")
        )

    def _decrypt_message_body_for_server(
        self,
        conn: Any,
        tenant_id: str,
        conversation_id: str,
        body: str,
    ) -> str:
        if not self._is_encrypted_message_body(body):
            return body

        recovery_row = conn.execute(
            """
            SELECT encrypted_key
            FROM conversation_channel_keys
            WHERE tenant_id = ?
              AND conversation_id = ?
              AND recipient_type = 'recovery'
              AND recipient_id = 'server'
              AND is_active = 1
            ORDER BY version DESC, created_at DESC
            LIMIT 1
            """,
            (tenant_id, conversation_id),
        ).fetchone()
        if recovery_row is None:
            return body

        try:
            envelope = json.loads(body)
            payload = str(envelope.get("payload") or "")
            if not payload:
                return body
            encrypted_recovery = EncryptedData.from_bytes(
                base64.b64decode(recovery_row["encrypted_key"])
            )
            raw_key = get_server_key_manager().decrypt_channel_key_for_server(encrypted_recovery)
            return CryptoEngine.decrypt_message(payload, raw_key)
        except Exception:
            return body

    def _get_accessible_conversation_row(
        self,
        conn: Any,
        ctx: RequestContext,
        conversation_id: str,
    ) -> Any:
        conversation = conn.execute(
            """
            SELECT id, patient_id
            FROM conversations
            WHERE id = ? AND tenant_id = ?
            """,
            (conversation_id, ctx.tenant_id),
        ).fetchone()
        if conversation is None:
            raise ApiError(403, "forbidden_conversation")
        if ctx.role == ROLE_PATIENT and ctx.actor_id != conversation["patient_id"]:
            raise ApiError(403, "forbidden_patient_actor")
        return conversation

    def _is_email_suppressed(self, conn: Any, email: str) -> bool:
        row = conn.execute(
            """
            SELECT id
            FROM email_suppressions
            WHERE email_hash = ?
            LIMIT 1
            """,
            (self._hash_pii(email),),
        ).fetchone()
        return row is not None

    @staticmethod
    def _otp_code_hash(code: str) -> str:
        key = os.getenv("HEILKOM_OTP_HASH_KEY") or os.getenv("HEILKOM_JWT_SECRET", "")
        if key:
            return hmac.new(key.encode("utf-8"), code.encode("utf-8"), hashlib.sha256).hexdigest()
        return HeilKomService._hash_secret(code)

    @staticmethod
    def _password_scrypt(password: str, *, salt: bytes | None = None) -> str:
        if salt is None:
            salt = secrets.token_bytes(16)
        n = 1 << 14
        r = 8
        p = 1
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=32,
        )
        return "$".join(
            [
                "s1",
                str(n),
                str(r),
                str(p),
                base64.urlsafe_b64encode(salt).decode("ascii"),
                base64.urlsafe_b64encode(digest).decode("ascii"),
            ]
        )

    @staticmethod
    def _verify_password_hash(password: str, password_hash: str) -> bool:
        try:
            scheme, n_raw, r_raw, p_raw, salt_raw, digest_raw = password_hash.split("$", 5)
            if scheme != "s1":
                return False
            n = int(n_raw)
            r = int(r_raw)
            p = int(p_raw)
            salt = base64.urlsafe_b64decode(salt_raw.encode("ascii"))
            expected = base64.urlsafe_b64decode(digest_raw.encode("ascii"))
        except Exception:
            return False

        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)

    def _delete_storage_keys(self, storage_keys: list[str]) -> None:
        if not self.storage:
            return
        for key in storage_keys:
            self.storage.delete(key)

    @staticmethod
    def _friendly_auth_error() -> ApiError:
        return ApiError(401, "invalid_credentials")

    @staticmethod
    def _default_display_name_for_role(role: str) -> str:
        return _DEFAULT_DISPLAY_NAMES_BY_ROLE.get(role, "Nutzer")

    @staticmethod
    def _current_session_id(ctx: RequestContext) -> str | None:
        session_id = (ctx.session_id or "").strip()
        return session_id or None

    @staticmethod
    def _normalized_text(value: Any, *, max_length: int, field_error: str) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ApiError(400, field_error)
        candidate = value.strip()
        if not candidate:
            return None
        if len(candidate) > max_length:
            raise ApiError(400, field_error)
        return candidate

    @staticmethod
    def _validate_hsl_token(value: str) -> str:
        if not isinstance(value, str):
            raise ApiError(400, "invalid_color_format")
        normalized = value.strip()
        match = _HSL_PATTERN.fullmatch(normalized)
        if match is None:
            raise ApiError(400, "invalid_color_format")
        hue = int(match.group(1))
        saturation = int(match.group(2))
        lightness = int(match.group(3))
        if hue < 0 or hue > 360:
            raise ApiError(400, "hue_out_of_range")
        if saturation < 0 or saturation > 100:
            raise ApiError(400, "saturation_out_of_range")
        if lightness < 0 or lightness > 100:
            raise ApiError(400, "lightness_out_of_range")
        return f"{hue} {saturation}% {lightness}%"

    @staticmethod
    def _mime_type_for_key(storage_key: str) -> str:
        lower = storage_key.lower()
        if lower.endswith(".svg"):
            # SVG is treated as untrusted binary to prevent stored script execution.
            return "application/octet-stream"
        if lower.endswith(".png"):
            return "image/png"
        if lower.endswith(".webp"):
            return "image/webp"
        guessed = mimetypes.guess_type(storage_key)[0]
        return guessed or "application/octet-stream"

    def _branding_defaults(self) -> dict[str, str]:
        return {
            "primaryColor": "162 61% 26%",
            "accentColor": "217 82% 57%",
        }

    def health_check(self) -> dict[str, Any]:
        checks: dict[str, str] = {}

        try:
            with self.db.connect() as conn:
                conn.execute("SELECT 1")
            checks["db"] = "ok"
        except Exception:
            checks["db"] = "error"

        if self.storage is None:
            checks["storage"] = "disabled"
        else:
            checks["storage"] = "ok"

        status = "ok" if checks.get("db") == "ok" else "degraded"
        return {
            "status": status,
            "checks": checks,
        }

    def _issue_access_token(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        role: str,
        purpose: str,
        display_name: str | None = None,
        auth_method: str | None = None,
        session_id: str | None = None,
        now: datetime,
    ) -> str:
        auth_mode = os.getenv("HEILKOM_AUTH_MODE", "HS256").upper()
        if auth_mode != "HS256":
            raise ApiError(500, "local_auth_requires_hs256")

        secret = os.getenv("HEILKOM_JWT_SECRET", "")
        if not secret:
            raise ApiError(500, "jwt_secret_not_configured")
        issuer = os.getenv("HEILKOM_JWT_ISSUER", "heilkom")
        audience = os.getenv("HEILKOM_JWT_AUDIENCE", "heilkom-api")
        ttl = int(os.getenv("HEILKOM_ACCESS_TOKEN_TTL_SECONDS", "900"))
        exp = int((now + timedelta(seconds=max(60, ttl))).timestamp())
        resolved_display_name = (display_name or "").strip() or self._default_display_name_for_role(
            role
        )
        resolved_auth_method = (auth_method or "local").strip().lower() or "local"
        resolved_session_id = (session_id or "").strip() or None
        claims: dict[str, Any] = {
            "tid": tenant_id,
            "sub": actor_id,
            "name": resolved_display_name,
            "display_name": resolved_display_name,
            "role": role,
            "purpose": purpose,
            "auth_method": resolved_auth_method,
            "iss": issuer,
            "aud": audience,
            "exp": exp,
        }
        if resolved_session_id:
            claims["sid"] = resolved_session_id
        return mint_hs256_token(
            secret=secret,
            claims=claims,
        )

    def _send_otp_mail(self, *, to_email: str, code: str) -> None:
        email_service.send_otp_mail(to_email=to_email, code=code)

    def _send_invitation_mail(
        self,
        *,
        to_email: str,
        invite_url: str,
        first_name: str | None,
        last_name: str | None,
    ) -> None:
        email_service.send_invitation_mail(
            to_email=to_email,
            invite_url=invite_url,
            first_name=first_name,
            last_name=last_name,
        )

    def _send_registration_otp_mail(
        self,
        *,
        to_email: str,
        code: str,
        invite_token: str | None = None,
        challenge_id: str | None = None,
    ) -> None:
        email_service.send_registration_otp_mail(
            to_email=to_email,
            code=code,
            invite_token=invite_token,
            challenge_id=challenge_id,
        )

    def _send_email_change_notice(self, *, to_email: str, masked_new_email: str) -> None:
        email_service.send_email_change_notice(
            to_email=to_email,
            masked_new_email=masked_new_email,
        )

    def _send_unread_message_notice(
        self,
        *,
        to_email: str,
        app_url: str,
        counterpart_name: str | None,
    ) -> None:
        email_service.send_unread_message_notice(
            to_email=to_email,
            app_url=app_url,
            counterpart_name=counterpart_name,
        )

    def _send_unread_message_reminder(
        self,
        *,
        to_email: str,
        app_url: str,
        reminder_number: int,
        counterpart_name: str | None,
    ) -> None:
        email_service.send_unread_message_reminder(
            to_email=to_email,
            app_url=app_url,
            reminder_number=reminder_number,
            counterpart_name=counterpart_name,
        )

    def _run_write_operation(self, operation: Callable[[Any], _T]) -> _T:
        attempt = 0
        while True:
            attempt += 1
            try:
                with self.db.connect() as conn:
                    result = operation(conn)
                    conn.commit()
                    return result
            except ApiError:
                raise
            except Exception as exc:
                if (
                    not self._is_retryable_write_error(exc)
                    or attempt >= self._write_retry_max_attempts
                ):
                    raise
                time.sleep(self._write_retry_base_delay_seconds * (2 ** (attempt - 1)))

    def _is_retryable_write_error(self, exc: Exception) -> bool:
        if self.db.backend != "postgres":
            return False
        sqlstate = self._extract_sqlstate(exc)
        return sqlstate in {"40P01", "40001"}

    @staticmethod
    def _is_unique_violation(exc: Exception) -> bool:
        if isinstance(exc, sqlite3.IntegrityError):
            message = str(exc).lower()
            return "unique constraint failed" in message or "primary key" in message
        sqlstate = HeilKomService._extract_sqlstate(exc)
        return sqlstate == "23505"

    @staticmethod
    def _compose_patient_display_name(
        patient_display_name: str | None,
        first_name: str | None,
        last_name: str | None,
    ) -> str | None:
        explicit = (patient_display_name or "").strip()
        if explicit:
            return explicit
        parts = [
            value.strip()
            for value in (first_name, last_name)
            if isinstance(value, str) and value.strip()
        ]
        if parts:
            return " ".join(parts)
        return None

    @staticmethod
    def _compose_full_name(first_name: str | None, last_name: str | None) -> str | None:
        parts = [
            value.strip()
            for value in (first_name, last_name)
            if isinstance(value, str) and value.strip()
        ]
        if not parts:
            return None
        return " ".join(parts)

    def _normalize_birth_date(self, birth_date: str, *, now: datetime | None = None) -> str:
        if not isinstance(birth_date, str):
            raise ApiError(400, "invalid_birth_date")
        candidate = birth_date.strip()
        if not candidate:
            raise ApiError(400, "invalid_birth_date")
        try:
            parsed = date.fromisoformat(candidate)
        except ValueError as exc:
            raise ApiError(400, "invalid_birth_date") from exc
        if parsed > self._utc_now(now).date():
            raise ApiError(400, "invalid_birth_date")
        return parsed.isoformat()

    def _resolve_user_display_name(
        self,
        *,
        role: str,
        display_name: str | None,
        first_name: str | None,
        last_name: str | None,
    ) -> str:
        full_name = self._compose_full_name(first_name, last_name)
        if full_name:
            return full_name
        explicit = (display_name or "").strip()
        if explicit:
            return explicit
        return self._default_display_name_for_role(role)

    def _lookup_patient_display_name(
        self,
        conn: Any,
        *,
        tenant_id: str,
        patient_id: str,
    ) -> str | None:
        row = conn.execute(
            """
            SELECT patient_display_name, first_name, last_name
            FROM invitations
            WHERE tenant_id = ?
              AND (
                patient_id = ?
                OR accepted_user_id = (
                    SELECT id
                    FROM users
                    WHERE tenant_id = ? AND actor_id = ?
                    LIMIT 1
                )
              )
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (tenant_id, patient_id, tenant_id, patient_id),
        ).fetchone()
        if row is None:
            user_row = conn.execute(
                """
                SELECT display_name, first_name, last_name, role
                FROM users
                WHERE tenant_id = ? AND actor_id = ?
                LIMIT 1
                """,
                (tenant_id, patient_id),
            ).fetchone()
            if user_row is None:
                user_row = conn.execute(
                    """
                    SELECT display_name, first_name, last_name, role
                    FROM users
                    WHERE tenant_id = ? AND id = ?
                    LIMIT 1
                    """,
                    (tenant_id, patient_id),
                ).fetchone()
            if user_row is None:
                return None
            return self._resolve_user_display_name(
                role=user_row["role"],
                display_name=user_row["display_name"],
                first_name=user_row["first_name"],
                last_name=user_row["last_name"],
            )

        return self._compose_patient_display_name(
            row["patient_display_name"],
            row["first_name"],
            row["last_name"],
        )

    def _lookup_conversation_counterpart_display_name(
        self,
        conn: Any,
        *,
        tenant_id: str,
        conversation_id: str,
        patient_actor_id: str,
    ) -> str | None:
        counterpart_actor_id: str | None = None
        counterpart = conn.execute(
            """
            SELECT sender_id
            FROM messages
            WHERE tenant_id = ?
              AND conversation_id = ?
              AND sender_id != ?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (tenant_id, conversation_id, patient_actor_id),
        ).fetchone()
        if counterpart is not None:
            counterpart_actor_id = counterpart["sender_id"]
        else:
            conversation = conn.execute(
                """
                SELECT classified_by, legal_hold_set_by
                FROM conversations
                WHERE tenant_id = ? AND id = ?
                LIMIT 1
                """,
                (tenant_id, conversation_id),
            ).fetchone()
            if conversation is not None:
                if (
                    conversation["classified_by"]
                    and conversation["classified_by"] != patient_actor_id
                ):
                    counterpart_actor_id = conversation["classified_by"]
                elif (
                    conversation["legal_hold_set_by"]
                    and conversation["legal_hold_set_by"] != patient_actor_id
                ):
                    counterpart_actor_id = conversation["legal_hold_set_by"]
            if counterpart_actor_id is None:
                invite_creator = conn.execute(
                    """
                    SELECT created_by
                    FROM invitations
                    WHERE tenant_id = ?
                      AND (
                        patient_id = ?
                        OR accepted_user_id = (
                            SELECT id
                            FROM users
                            WHERE tenant_id = ? AND actor_id = ?
                            LIMIT 1
                        )
                      )
                    ORDER BY COALESCE(accepted_at, created_at) DESC, id DESC
                    LIMIT 1
                    """,
                    (tenant_id, patient_actor_id, tenant_id, patient_actor_id),
                ).fetchone()
                if invite_creator is not None and invite_creator["created_by"] != patient_actor_id:
                    counterpart_actor_id = invite_creator["created_by"]

        if counterpart_actor_id is None:
            counterpart_actor_id = self._lookup_default_patient_counterpart_actor_id(
                conn,
                tenant_id=tenant_id,
                patient_actor_id=patient_actor_id,
            )

        if not counterpart_actor_id:
            return None

        user_row = conn.execute(
            """
            SELECT id, actor_id, display_name, first_name, last_name, role
            FROM users
            WHERE tenant_id = ? AND actor_id = ?
            LIMIT 1
            """,
            (tenant_id, counterpart_actor_id),
        ).fetchone()
        if user_row is None:
            user_row = conn.execute(
                """
                SELECT id, actor_id, display_name, first_name, last_name, role
                FROM users
                WHERE tenant_id = ? AND id = ?
                LIMIT 1
                """,
                (tenant_id, counterpart_actor_id),
            ).fetchone()
        if user_row is None:
            return None
        return self._resolve_user_display_name(
            role=user_row["role"],
            display_name=user_row["display_name"],
            first_name=user_row["first_name"],
            last_name=user_row["last_name"],
        )

    def _lookup_default_patient_counterpart_actor_id(
        self,
        conn: Any,
        *,
        tenant_id: str,
        patient_actor_id: str,
    ) -> str | None:
        row = conn.execute(
            """
            SELECT actor_id
            FROM users
            WHERE tenant_id = ?
              AND actor_id != ?
              AND active = 1
              AND role IN (?, ?, ?)
            ORDER BY CASE role
                WHEN ? THEN 0
                WHEN ? THEN 1
                ELSE 2
            END,
            created_at ASC,
            actor_id ASC
            LIMIT 1
            """,
            (
                tenant_id,
                patient_actor_id,
                ROLE_PRACTITIONER,
                ROLE_PRACTICE_ADMIN,
                ROLE_DPO_AUDITOR,
                ROLE_PRACTITIONER,
                ROLE_PRACTICE_ADMIN,
            ),
        ).fetchone()
        if row is None:
            return None
        return row["actor_id"]

    def _lookup_user_email_by_actor_id(
        self,
        conn: Any,
        *,
        tenant_id: str,
        actor_id: str,
    ) -> str | None:
        row = conn.execute(
            """
            SELECT email
            FROM users
            WHERE tenant_id = ? AND actor_id = ? AND active = 1
            LIMIT 1
            """,
            (tenant_id, actor_id),
        ).fetchone()
        if row is None:
            return None
        email = (row["email"] or "").strip().lower()
        return email or None

    def _lookup_conversation_counterpart_actor_id(
        self,
        conn: Any,
        *,
        tenant_id: str,
        conversation_id: str,
        patient_actor_id: str,
    ) -> str | None:
        counterpart = conn.execute(
            """
            SELECT sender_id
            FROM messages
            WHERE tenant_id = ?
              AND conversation_id = ?
              AND sender_id != ?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (tenant_id, conversation_id, patient_actor_id),
        ).fetchone()
        if counterpart is not None:
            return counterpart["sender_id"]

        conversation = conn.execute(
            """
            SELECT classified_by, legal_hold_set_by
            FROM conversations
            WHERE tenant_id = ? AND id = ?
            LIMIT 1
            """,
            (tenant_id, conversation_id),
        ).fetchone()
        if conversation is not None:
            if conversation["classified_by"] and conversation["classified_by"] != patient_actor_id:
                return conversation["classified_by"]
            if (
                conversation["legal_hold_set_by"]
                and conversation["legal_hold_set_by"] != patient_actor_id
            ):
                return conversation["legal_hold_set_by"]

        invite_creator = conn.execute(
            """
            SELECT created_by
            FROM invitations
            WHERE tenant_id = ?
              AND (
                patient_id = ?
                OR accepted_user_id = (
                    SELECT id
                    FROM users
                    WHERE tenant_id = ? AND actor_id = ?
                    LIMIT 1
                )
              )
            ORDER BY COALESCE(accepted_at, created_at) DESC, id DESC
            LIMIT 1
            """,
            (tenant_id, patient_actor_id, tenant_id, patient_actor_id),
        ).fetchone()
        if invite_creator is not None and invite_creator["created_by"] != patient_actor_id:
            return invite_creator["created_by"]

        return self._lookup_default_patient_counterpart_actor_id(
            conn,
            tenant_id=tenant_id,
            patient_actor_id=patient_actor_id,
        )

    def _build_conversation_app_url(self, conversation_id: str) -> str:
        base_url = (os.getenv("HEILKOM_LOGIN_BASE_URL", "") or "").strip().rstrip("/")
        if not base_url:
            base_url = "http://localhost:8080"
        return f"{base_url}/app/chat?conversation={conversation_id}"

    @staticmethod
    def _notification_reminder_steps() -> tuple[int, int, int]:
        def _read(name: str, default: int) -> int:
            try:
                value = int(os.getenv(name, str(default)))
            except Exception:
                value = default
            return max(1, value)

        return (
            _read("HEILKOM_NOTIFICATION_FIRST_REMINDER_DAYS", 3),
            _read("HEILKOM_NOTIFICATION_SECOND_REMINDER_DAYS", 7),
            _read("HEILKOM_NOTIFICATION_THIRD_REMINDER_DAYS", 7),
        )

    @staticmethod
    def _extract_sqlstate(exc: Exception) -> str | None:
        current: BaseException | None = exc
        while current is not None:
            value = getattr(current, "sqlstate", None) or getattr(current, "pgcode", None)
            if isinstance(value, str) and value:
                return value
            current = current.__cause__  # pragma: no cover - defensive traversal
        return None

    def create_conversation(
        self,
        ctx: RequestContext,
        conversation_id: str,
        patient_id: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, {PURPOSE_TREATMENT})
        validate_identifier(conversation_id, "conversation_id")
        validate_identifier(patient_id, "patient_id")

        timestamp = self._to_iso(self._utc_now(now))
        retention_until = self._to_iso(self._utc_now(now) + timedelta(days=RECORD_RETENTION_DAYS))

        def _operation(conn: Any) -> None:
            existing = conn.execute(
                "SELECT 1 FROM conversations WHERE id = ? AND tenant_id = ?",
                (conversation_id, ctx.tenant_id),
            ).fetchone()
            if existing is not None:
                raise ApiError(409, "conversation_exists")

            try:
                conn.execute(
                    """
                    INSERT INTO conversations (
                        id,
                        tenant_id,
                        patient_id,
                        classification,
                        created_at,
                        last_message_at,
                        retention_until
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        conversation_id,
                        ctx.tenant_id,
                        patient_id,
                        "RECORD_RELEVANT",
                        timestamp,
                        timestamp,
                        retention_until,
                    ),
                )
            except Exception as exc:
                if self._is_unique_violation(exc):
                    raise ApiError(409, "conversation_exists") from exc
                raise
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="conversation_created",
                resource_type="conversation",
                resource_id=conversation_id,
                occurred_at=timestamp,
                metadata={"patient_id": patient_id},
            )

        self._run_write_operation(_operation)

        return {
            "id": conversation_id,
            "tenantId": ctx.tenant_id,
            "patientId": patient_id,
            "createdAt": timestamp,
        }

    def add_message(
        self,
        ctx: RequestContext,
        conversation_id: str,
        message_id: str,
        body: str,
        *,
        allow_empty_body: bool = False,
        storage_keys: list[str] | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, {PURPOSE_TREATMENT})
        validate_identifier(conversation_id, "conversation_id")
        validate_identifier(message_id, "message_id")
        if not isinstance(body, str):
            raise ApiError(400, "invalid_message_body")
        if not isinstance(allow_empty_body, bool):
            raise ApiError(400, "invalid_allow_empty_body")
        if not body.strip() and not allow_empty_body:
            raise ApiError(400, "message_body_required")
        if len(body) > self._max_message_body_chars:
            raise ApiError(400, "message_body_too_long")

        storage_keys = storage_keys if storage_keys is not None else []
        if not isinstance(storage_keys, list) or not all(
            isinstance(key, str) for key in storage_keys
        ):
            raise ApiError(400, "invalid_storage_keys")
        for key in storage_keys:
            validate_storage_key(key)
            expected_prefix = f"{ctx.tenant_id}/"
            if not key.startswith(expected_prefix):
                raise ApiError(400, "storage_key_tenant_mismatch")

        timestamp = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> None:
            conversation = conn.execute(
                """
                SELECT id, patient_id
                FROM conversations
                WHERE id = ? AND tenant_id = ?
                """,
                (conversation_id, ctx.tenant_id),
            ).fetchone()
            if conversation is None:
                raise ApiError(403, "forbidden_conversation")

            if ctx.role == ROLE_PATIENT and ctx.actor_id != conversation["patient_id"]:
                raise ApiError(403, "forbidden_patient_actor")

            existing = conn.execute(
                "SELECT id FROM messages WHERE id = ? AND tenant_id = ?",
                (message_id, ctx.tenant_id),
            ).fetchone()
            if existing is not None:
                raise ApiError(409, "message_exists")

            try:
                conn.execute(
                    """
                    INSERT INTO messages (
                        id,
                        conversation_id,
                        tenant_id,
                        sender_id,
                        body,
                        created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        message_id,
                        conversation_id,
                        ctx.tenant_id,
                        ctx.actor_id,
                        body,
                        timestamp,
                    ),
                )
            except Exception as exc:
                if self._is_unique_violation(exc):
                    raise ApiError(409, "message_exists") from exc
                raise

            for key in storage_keys:
                attachment_id = str(uuid.uuid4())
                conn.execute(
                    """
                    INSERT INTO attachments (
                        id,
                        message_id,
                        conversation_id,
                        tenant_id,
                        storage_key,
                        filename,
                        mime_type,
                        size_bytes,
                        sha256,
                        created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        attachment_id,
                        message_id,
                        conversation_id,
                        ctx.tenant_id,
                        key,
                        key.rsplit("/", 1)[-1] or "attachment",
                        "application/octet-stream",
                        0,
                        "",
                        timestamp,
                    ),
                )

            conn.execute(
                """
                UPDATE conversations
                SET last_message_at = ?
                WHERE id = ? AND tenant_id = ?
                """,
                (timestamp, conversation_id, ctx.tenant_id),
            )

            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="message_created",
                resource_type="message",
                resource_id=message_id,
                occurred_at=timestamp,
                metadata={
                    "conversation_id": conversation_id,
                    "attachment_count": len(storage_keys),
                },
            )

        self._run_write_operation(_operation)

        return {
            "id": message_id,
            "conversationId": conversation_id,
            "tenantId": ctx.tenant_id,
            "senderId": ctx.actor_id,
            "body": body,
            "promotedToRecord": False,
            "messageType": "TEXT",
            "readBy": [],
            "attachments": [],
            "createdAt": timestamp,
            "attachmentCount": len(storage_keys),
        }

    def handle_new_message_notifications(
        self,
        *,
        tenant_id: str,
        conversation_id: str,
        sender_id: str,
        created_at: str,
        online_actor_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        online_actor_ids = set(online_actor_ids or set())

        def _operation(conn: Any) -> list[dict[str, str]]:
            conversation = conn.execute(
                """
                SELECT id, patient_id
                FROM conversations
                WHERE tenant_id = ? AND id = ?
                LIMIT 1
                """,
                (tenant_id, conversation_id),
            ).fetchone()
            if conversation is None:
                return []

            recipient_actor_ids: list[str] = []
            patient_id = conversation["patient_id"]
            if sender_id == patient_id:
                counterpart_actor_id = self._lookup_conversation_counterpart_actor_id(
                    conn,
                    tenant_id=tenant_id,
                    conversation_id=conversation_id,
                    patient_actor_id=patient_id,
                )
                if counterpart_actor_id:
                    recipient_actor_ids.append(counterpart_actor_id)
            else:
                recipient_actor_ids.append(patient_id)

            deliveries: list[dict[str, str]] = []
            for recipient_actor_id in recipient_actor_ids:
                if not recipient_actor_id or recipient_actor_id == sender_id:
                    continue
                if recipient_actor_id in online_actor_ids:
                    continue

                state = conn.execute(
                    """
                    SELECT id, first_unseen_at, notification_sent_at
                    FROM conversation_notification_states
                    WHERE tenant_id = ? AND conversation_id = ? AND recipient_actor_id = ?
                    LIMIT 1
                    """,
                    (tenant_id, conversation_id, recipient_actor_id),
                ).fetchone()
                if state is not None and state["first_unseen_at"] and state["notification_sent_at"]:
                    continue

                recipient_email = self._lookup_user_email_by_actor_id(
                    conn,
                    tenant_id=tenant_id,
                    actor_id=recipient_actor_id,
                )
                if not recipient_email or self._is_email_suppressed(conn, recipient_email):
                    continue

                counterpart_name = self._lookup_conversation_counterpart_display_name(
                    conn,
                    tenant_id=tenant_id,
                    conversation_id=conversation_id,
                    patient_actor_id=patient_id,
                )
                if sender_id != patient_id:
                    counterpart_name = self._lookup_patient_display_name(
                        conn,
                        tenant_id=tenant_id,
                        patient_id=patient_id,
                    )

                if state is None:
                    state_id = str(uuid.uuid4())
                    conn.execute(
                        """
                        INSERT INTO conversation_notification_states (
                            id,
                            tenant_id,
                            conversation_id,
                            recipient_actor_id,
                            first_unseen_at,
                            notification_sent_at,
                            reminder_stage,
                            last_reminder_at,
                            updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, 0, NULL, ?)
                        """,
                        (
                            state_id,
                            tenant_id,
                            conversation_id,
                            recipient_actor_id,
                            created_at,
                            created_at,
                            created_at,
                        ),
                    )
                else:
                    state_id = state["id"]
                    conn.execute(
                        """
                        UPDATE conversation_notification_states
                        SET first_unseen_at = ?,
                            notification_sent_at = ?,
                            reminder_stage = 0,
                            last_reminder_at = NULL,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (created_at, created_at, created_at, state["id"]),
                    )

                deliveries.append(
                    {
                        "stateId": state_id,
                        "email": recipient_email,
                        "counterpartName": counterpart_name or "",
                    }
                )

            return deliveries

        deliveries = self._run_write_operation(_operation)
        app_url = self._build_conversation_app_url(conversation_id)
        sent = 0
        for delivery in deliveries:
            try:
                self._send_unread_message_notice(
                    to_email=delivery["email"],
                    app_url=app_url,
                    counterpart_name=delivery.get("counterpartName") or None,
                )
                sent += 1
            except Exception:
                self._run_write_operation(
                    lambda conn, state_id=delivery["stateId"], created_at=created_at: conn.execute(
                        """
                        UPDATE conversation_notification_states
                        SET first_unseen_at = NULL,
                            notification_sent_at = NULL,
                            reminder_stage = 0,
                            last_reminder_at = NULL,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (created_at, state_id),
                    )
                )
                continue
        return {"sent": sent}

    def mark_conversation_read(
        self,
        ctx: RequestContext,
        conversation_id: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE, PURPOSE_DSAR})
        validate_identifier(conversation_id, "conversation_id")

        now_iso = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> list[str]:
            conversation = conn.execute(
                """
                SELECT id, patient_id
                FROM conversations
                WHERE id = ? AND tenant_id = ?
                """,
                (conversation_id, ctx.tenant_id),
            ).fetchone()
            if conversation is None:
                raise ApiError(403, "forbidden_conversation")
            if ctx.role == ROLE_PATIENT and conversation["patient_id"] != ctx.actor_id:
                raise ApiError(403, "forbidden_patient_actor")

            unread_rows = conn.execute(
                """
                SELECT m.id
                FROM messages AS m
                WHERE m.tenant_id = ?
                  AND m.conversation_id = ?
                  AND m.sender_id != ?
                  AND NOT EXISTS (
                      SELECT 1
                      FROM message_reads AS mr
                      WHERE mr.tenant_id = m.tenant_id
                        AND mr.message_id = m.id
                        AND mr.reader_id = ?
                  )
                ORDER BY m.created_at ASC, m.id ASC
                """,
                (ctx.tenant_id, conversation_id, ctx.actor_id, ctx.actor_id),
            ).fetchall()

            message_ids: list[str] = []
            for row in unread_rows:
                message_ids.append(row["id"])
                conn.execute(
                    """
                    INSERT OR IGNORE INTO message_reads (
                        id,
                        tenant_id,
                        conversation_id,
                        message_id,
                        reader_id,
                        read_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        ctx.tenant_id,
                        conversation_id,
                        row["id"],
                        ctx.actor_id,
                        now_iso,
                    ),
                )

            state = conn.execute(
                """
                SELECT id
                FROM conversation_notification_states
                WHERE tenant_id = ? AND conversation_id = ? AND recipient_actor_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id, conversation_id, ctx.actor_id),
            ).fetchone()
            if state is None:
                conn.execute(
                    """
                    INSERT INTO conversation_notification_states (
                        id,
                        tenant_id,
                        conversation_id,
                        recipient_actor_id,
                        last_seen_at,
                        first_unseen_at,
                        notification_sent_at,
                        reminder_stage,
                        last_reminder_at,
                        updated_at
                    ) VALUES (?, ?, ?, ?, ?, NULL, NULL, 0, NULL, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        ctx.tenant_id,
                        conversation_id,
                        ctx.actor_id,
                        now_iso,
                        now_iso,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE conversation_notification_states
                    SET last_seen_at = ?,
                        first_unseen_at = NULL,
                        notification_sent_at = NULL,
                        reminder_stage = 0,
                        last_reminder_at = NULL,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (now_iso, now_iso, state["id"]),
                )

            return message_ids

        message_ids = self._run_write_operation(_operation)
        return {
            "conversationId": conversation_id,
            "messageIds": message_ids,
            "readAt": now_iso,
            "readerId": ctx.actor_id,
        }

    def add_message_attachments(
        self,
        ctx: RequestContext,
        conversation_id: str,
        message_id: str,
        attachments: list[dict[str, Any]],
        *,
        now: datetime | None = None,
    ) -> list[dict[str, Any]]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, {PURPOSE_TREATMENT})
        validate_identifier(conversation_id, "conversation_id")
        validate_identifier(message_id, "message_id")
        if not isinstance(attachments, list) or not attachments:
            raise ApiError(400, "invalid_attachments")

        now_iso = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> list[dict[str, Any]]:
            conversation = conn.execute(
                """
                SELECT id, patient_id
                FROM conversations
                WHERE id = ? AND tenant_id = ?
                """,
                (conversation_id, ctx.tenant_id),
            ).fetchone()
            if conversation is None:
                raise ApiError(403, "forbidden_conversation")
            if ctx.role == ROLE_PATIENT and conversation["patient_id"] != ctx.actor_id:
                raise ApiError(403, "forbidden_patient_actor")

            message = conn.execute(
                """
                SELECT id
                FROM messages
                WHERE id = ? AND conversation_id = ? AND tenant_id = ?
                """,
                (message_id, conversation_id, ctx.tenant_id),
            ).fetchone()
            if message is None:
                raise ApiError(403, "forbidden_message")

            inserted: list[dict[str, Any]] = []
            for attachment in attachments:
                attachment_id = attachment.get("id", "")
                storage_key = attachment.get("storageKey", "")
                filename = attachment.get("filename", "")
                mime_type = attachment.get("mimeType", "")
                size_bytes = attachment.get("sizeBytes", 0)
                sha256_value = attachment.get("sha256", "")
                encrypted = bool(attachment.get("encrypted", False))
                encrypted_metadata = attachment.get("encryptedMetadata")

                validate_identifier(attachment_id, "attachment_id")
                validate_storage_key(storage_key)
                if not storage_key.startswith(f"{ctx.tenant_id}/"):
                    raise ApiError(400, "storage_key_tenant_mismatch")
                if not isinstance(filename, str) or not filename.strip():
                    raise ApiError(400, "invalid_filename")
                if not isinstance(mime_type, str) or not mime_type.strip():
                    raise ApiError(400, "invalid_mime_type")
                if not isinstance(size_bytes, int) or size_bytes < 0:
                    raise ApiError(400, "invalid_attachment_size")
                if not isinstance(sha256_value, str) or not re.fullmatch(
                    r"[a-f0-9]{64}", sha256_value
                ):
                    raise ApiError(400, "invalid_attachment_sha256")
                if encrypted_metadata is not None and not isinstance(encrypted_metadata, str):
                    raise ApiError(400, "invalid_encrypted_attachment_metadata")

                conn.execute(
                    """
                    INSERT INTO attachments (
                        id,
                        message_id,
                        conversation_id,
                        tenant_id,
                        storage_key,
                        filename,
                        mime_type,
                        size_bytes,
                        sha256,
                        encrypted,
                        encrypted_metadata,
                        created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        attachment_id,
                        message_id,
                        conversation_id,
                        ctx.tenant_id,
                        storage_key,
                        filename.strip(),
                        mime_type.strip(),
                        size_bytes,
                        sha256_value,
                        1 if encrypted else 0,
                        encrypted_metadata,
                        now_iso,
                    ),
                )
                inserted.append(
                    {
                        "id": attachment_id,
                        "messageId": message_id,
                        "conversationId": conversation_id,
                        "filename": filename.strip(),
                        "mimeType": mime_type.strip(),
                        "sizeBytes": size_bytes,
                        "encrypted": encrypted,
                        "encryptedMetadata": encrypted_metadata,
                        "createdAt": now_iso,
                    }
                )

            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="message_attachments_uploaded",
                resource_type="message",
                resource_id=message_id,
                occurred_at=now_iso,
                metadata={"conversation_id": conversation_id, "count": len(inserted)},
            )
            return inserted

        return self._run_write_operation(_operation)

    def get_attachment_for_actor(
        self,
        ctx: RequestContext,
        attachment_id: str,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE, PURPOSE_DSAR})
        validate_identifier(attachment_id, "attachment_id")

        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT a.id,
                       a.message_id,
                       a.conversation_id,
                       a.tenant_id,
                       a.storage_key,
                       a.filename,
                       a.mime_type,
                       a.size_bytes,
                       a.sha256,
                       a.encrypted,
                       a.encrypted_metadata,
                       a.created_at,
                       c.patient_id
                FROM attachments AS a
                JOIN conversations AS c ON c.id = a.conversation_id
                WHERE a.id = ? AND a.tenant_id = ?
                """,
                (attachment_id, ctx.tenant_id),
            ).fetchone()
        if row is None:
            raise ApiError(403, "forbidden_attachment")
        if ctx.role == ROLE_PATIENT and row["patient_id"] != ctx.actor_id:
            raise ApiError(403, "forbidden_patient_actor")

        return {
            "id": row["id"],
            "messageId": row["message_id"],
            "conversationId": row["conversation_id"],
            "tenantId": row["tenant_id"],
            "storageKey": row["storage_key"],
            "filename": row["filename"],
            "mimeType": row["mime_type"],
            "sizeBytes": int(row["size_bytes"]),
            "sha256": row["sha256"],
            "encrypted": bool(row["encrypted"]),
            "encryptedMetadata": row["encrypted_metadata"],
            "createdAt": row["created_at"],
        }

    def delete_attachment(
        self,
        ctx: RequestContext,
        attachment_id: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE})
        validate_identifier(attachment_id, "attachment_id")
        now_iso = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> dict[str, Any]:
            row = conn.execute(
                """
                SELECT id,
                       tenant_id,
                       message_id,
                       conversation_id,
                       storage_key,
                       filename
                FROM attachments
                WHERE id = ? AND tenant_id = ?
                """,
                (attachment_id, ctx.tenant_id),
            ).fetchone()
            if row is None:
                raise ApiError(403, "forbidden_attachment")

            conn.execute(
                "DELETE FROM attachments WHERE id = ? AND tenant_id = ?",
                (attachment_id, ctx.tenant_id),
            )
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="attachment_deleted",
                resource_type="attachment",
                resource_id=attachment_id,
                occurred_at=now_iso,
                metadata={
                    "message_id": row["message_id"],
                    "conversation_id": row["conversation_id"],
                },
            )
            return {
                "id": row["id"],
                "messageId": row["message_id"],
                "conversationId": row["conversation_id"],
                "storageKey": row["storage_key"],
                "filename": row["filename"],
                "deletedAt": now_iso,
            }

        result = self._run_write_operation(_operation)
        self._delete_storage_keys([result["storageKey"]])
        return result

    def promote_message_to_record(
        self,
        ctx: RequestContext,
        message_id: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, {PURPOSE_TREATMENT})
        validate_identifier(message_id, "message_id")

        now_dt = self._utc_now(now)
        timestamp = self._to_iso(now_dt)
        record_until = self._to_iso(now_dt + timedelta(days=RECORD_RETENTION_DAYS))

        def _operation(conn: Any) -> dict[str, Any]:
            row = conn.execute(
                """
                SELECT m.id AS message_id,
                       m.body AS body,
                       m.promoted_to_record AS promoted_to_record,
                       c.id AS conversation_id,
                       c.patient_id AS patient_id
                FROM messages AS m
                JOIN conversations AS c ON c.id = m.conversation_id
                WHERE m.id = ? AND m.tenant_id = ? AND c.tenant_id = ?
                """,
                (message_id, ctx.tenant_id, ctx.tenant_id),
            ).fetchone()
            if row is None:
                raise ApiError(403, "forbidden_message")

            existing_record = conn.execute(
                """
                SELECT id, retention_until
                FROM record_entries
                WHERE source_message_id = ? AND tenant_id = ?
                """,
                (message_id, ctx.tenant_id),
            ).fetchone()
            if existing_record is not None:
                return {
                    "recordEntryId": existing_record["id"],
                    "sourceMessageId": message_id,
                    "patientId": row["patient_id"],
                    "retentionUntil": existing_record["retention_until"],
                    "idempotent": True,
                }

            record_entry_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT OR IGNORE INTO record_entries (
                    id,
                    tenant_id,
                    patient_id,
                    source_message_id,
                    source_conversation_id,
                    created_at,
                    retention_until,
                    content_snapshot
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_entry_id,
                    ctx.tenant_id,
                    row["patient_id"],
                    message_id,
                    row["conversation_id"],
                    timestamp,
                    record_until,
                    self._decrypt_message_body_for_server(
                        conn,
                        ctx.tenant_id,
                        row["conversation_id"],
                        row["body"],
                    ),
                ),
            )

            persisted_record = conn.execute(
                """
                SELECT id, retention_until
                FROM record_entries
                WHERE source_message_id = ? AND tenant_id = ?
                """,
                (message_id, ctx.tenant_id),
            ).fetchone()
            if persisted_record is None:
                raise ApiError(500, "record_promotion_failed")

            if persisted_record["id"] != record_entry_id:
                return {
                    "recordEntryId": persisted_record["id"],
                    "sourceMessageId": message_id,
                    "patientId": row["patient_id"],
                    "retentionUntil": persisted_record["retention_until"],
                    "idempotent": True,
                }

            conn.execute(
                """
                UPDATE messages
                SET promoted_to_record = 1
                WHERE id = ? AND tenant_id = ?
                """,
                (message_id, ctx.tenant_id),
            )

            conn.execute(
                """
                UPDATE conversations
                SET retention_until = ?
                WHERE id = ? AND tenant_id = ?
                """,
                (
                    record_until,
                    row["conversation_id"],
                    ctx.tenant_id,
                ),
            )
            self._close_open_retention_tasks(conn, ctx.tenant_id, row["conversation_id"])

            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="message_promoted_to_record",
                resource_type="message",
                resource_id=message_id,
                occurred_at=timestamp,
                metadata={"record_entry_id": record_entry_id},
            )

            return {
                "recordEntryId": record_entry_id,
                "sourceMessageId": message_id,
                "patientId": row["patient_id"],
                "retentionUntil": record_until,
                "idempotent": False,
            }

        return self._run_write_operation(_operation)

    def set_legal_hold(
        self,
        ctx: RequestContext,
        conversation_id: str,
        active: bool,
        reason: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, {PURPOSE_COMPLIANCE})
        validate_identifier(conversation_id, "conversation_id")
        if not isinstance(active, bool):
            raise ApiError(400, "invalid_active")
        if not isinstance(reason, str):
            raise ApiError(400, "invalid_reason")
        if active and not reason.strip():
            raise ApiError(400, "reason_required")

        timestamp = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> None:
            conversation = conn.execute(
                "SELECT id FROM conversations WHERE id = ? AND tenant_id = ?",
                (conversation_id, ctx.tenant_id),
            ).fetchone()
            if conversation is None:
                raise ApiError(403, "forbidden_conversation")

            conn.execute(
                """
                UPDATE conversations
                SET legal_hold = ?,
                    legal_hold_reason = ?,
                    legal_hold_set_by = ?
                WHERE id = ? AND tenant_id = ?
                """,
                (
                    1 if active else 0,
                    reason if active else None,
                    ctx.actor_id if active else None,
                    conversation_id,
                    ctx.tenant_id,
                ),
            )

            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="conversation_legal_hold_set",
                resource_type="conversation",
                resource_id=conversation_id,
                occurred_at=timestamp,
                metadata={"active": active},
            )

        self._run_write_operation(_operation)

        return {
            "conversationId": conversation_id,
            "legalHold": active,
            "legalHoldReason": reason if active else None,
        }

    def list_retention_tasks(
        self,
        ctx: RequestContext,
        *,
        now: datetime | None = None,
    ) -> list[dict[str, Any]]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, {PURPOSE_COMPLIANCE})

        now_dt = self._utc_now(now)
        now_iso = self._to_iso(now_dt)

        def _operation(conn: Any) -> list[Any]:
            rows = conn.execute(
                """
                SELECT id, conversation_id, task_type, due_at, status, created_at
                FROM retention_tasks
                WHERE tenant_id = ? AND status = 'OPEN'
                ORDER BY due_at ASC, id ASC
                """,
                (ctx.tenant_id,),
            ).fetchall()
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="retention_tasks_viewed",
                resource_type="retention_task",
                resource_id="queue",
                occurred_at=now_iso,
                metadata={"open_count": len(rows)},
            )
            return rows

        rows = self._run_write_operation(_operation)

        return [self._row_to_dict(row) for row in rows]

    def list_conversations(
        self,
        ctx: RequestContext,
        *,
        limit: int = 50,
        cursor: str | None = None,
        patient_id: str | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE, PURPOSE_DSAR})

        if limit < 1 or limit > self._max_conversation_page_size:
            raise ApiError(400, "invalid_limit")

        if patient_id is not None:
            validate_identifier(patient_id, "patient_id")

        if ctx.role == ROLE_PATIENT:
            if patient_id is not None and patient_id != ctx.actor_id:
                raise ApiError(403, "forbidden_patient_actor")
            patient_id = ctx.actor_id

        cursor_last_message_at, cursor_id = self._parse_cursor(cursor) if cursor else (None, None)

        params: list[str] = [ctx.actor_id, ctx.actor_id, ctx.tenant_id]
        query = """
            SELECT c.id,
                   c.tenant_id,
                   c.patient_id,
                   c.classification,
                   c.created_at,
                   c.last_message_at,
                   c.legal_hold,
                   (
                       SELECT m.body
                       FROM messages AS m
                       WHERE m.tenant_id = c.tenant_id
                         AND m.conversation_id = c.id
                       ORDER BY m.created_at DESC, m.id DESC
                       LIMIT 1
                   ) AS last_message_preview,
                   (
                       SELECT COUNT(*)
                       FROM messages AS m
                       WHERE m.tenant_id = c.tenant_id
                         AND m.conversation_id = c.id
                         AND m.sender_id != ?
                         AND NOT EXISTS (
                             SELECT 1
                             FROM message_reads AS mr
                             WHERE mr.tenant_id = c.tenant_id
                               AND mr.message_id = m.id
                               AND mr.reader_id = ?
                         )
                   ) AS unread_count
            FROM conversations AS c
            WHERE c.tenant_id = ?
        """
        if patient_id is not None:
            query += " AND c.patient_id = ?"
            params.append(patient_id)
        if cursor_last_message_at is not None and cursor_id is not None:
            query += """
                AND (
                    c.last_message_at < ?
                    OR (c.last_message_at = ? AND c.id < ?)
                )
            """
            params.extend([cursor_last_message_at, cursor_last_message_at, cursor_id])
        query += """
            ORDER BY c.last_message_at DESC, c.id DESC
            LIMIT ?
        """
        params.append(limit + 1)

        with self.db.connect() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
            patient_display_names: dict[str, str | None] = {}
            counterpart_display_names: dict[str, str | None] = {}
            for row in rows:
                pid = row["patient_id"]
                if pid not in patient_display_names:
                    patient_display_names[pid] = self._lookup_patient_display_name(
                        conn,
                        tenant_id=row["tenant_id"],
                        patient_id=pid,
                    )
                if ctx.role == ROLE_PATIENT:
                    counterpart_display_names[row["id"]] = (
                        self._lookup_conversation_counterpart_display_name(
                            conn,
                            tenant_id=row["tenant_id"],
                            conversation_id=row["id"],
                            patient_actor_id=pid,
                        )
                    )

        next_cursor: str | None = None
        if len(rows) > limit:
            boundary = rows[limit - 1]
            next_cursor = self._encode_cursor(boundary["last_message_at"], boundary["id"])
            rows = rows[:limit]

        items = [
            {
                "id": row["id"],
                "tenantId": row["tenant_id"],
                "patientId": row["patient_id"],
                "patientDisplayName": (
                    counterpart_display_names.get(row["id"]) if ctx.role == ROLE_PATIENT else None
                )
                or patient_display_names.get(row["patient_id"])
                or (
                    self._default_display_name_for_role(ROLE_PRACTITIONER)
                    if ctx.role == ROLE_PATIENT
                    else None
                ),
                "classification": row["classification"],
                "lastMessageAt": row["last_message_at"],
                "lastMessagePreview": self._trim_message_preview(row["last_message_preview"]),
                "unreadCount": int(row["unread_count"] or 0),
                "legalHold": bool(row["legal_hold"]),
            }
            for row in rows
        ]

        payload: dict[str, Any] = {"items": items}
        if next_cursor is not None:
            payload["nextCursor"] = next_cursor
        return payload

    def get_conversation_detail(
        self,
        ctx: RequestContext,
        conversation_id: str,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE, PURPOSE_DSAR})
        validate_identifier(conversation_id, "conversation_id")

        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT id,
                       tenant_id,
                       patient_id,
                       classification,
                       classification_reason,
                       classified_at,
                       classified_by,
                       retention_until,
                       legal_hold,
                       legal_hold_reason,
                       legal_hold_set_by,
                       created_at,
                       last_message_at
                FROM conversations
                WHERE id = ? AND tenant_id = ?
                """,
                (conversation_id, ctx.tenant_id),
            ).fetchone()
            patient_display_name = (
                self._lookup_patient_display_name(
                    conn,
                    tenant_id=ctx.tenant_id,
                    patient_id=row["patient_id"],
                )
                if row is not None
                else None
            )
            counterpart_actor_id: str | None = None
            counterpart_display_name: str | None = None
            counterpart_avatar_url: str | None = None
            if row is not None:
                if ctx.role == ROLE_PATIENT:
                    counterpart = conn.execute(
                        """
                        SELECT sender_id
                        FROM messages
                        WHERE tenant_id = ?
                          AND conversation_id = ?
                          AND sender_id != ?
                        ORDER BY created_at DESC, id DESC
                        LIMIT 1
                        """,
                        (ctx.tenant_id, conversation_id, ctx.actor_id),
                    ).fetchone()
                    if counterpart is not None:
                        counterpart_actor_id = counterpart["sender_id"]
                    elif row["classified_by"] and row["classified_by"] != ctx.actor_id:
                        counterpart_actor_id = row["classified_by"]
                    elif row["legal_hold_set_by"] and row["legal_hold_set_by"] != ctx.actor_id:
                        counterpart_actor_id = row["legal_hold_set_by"]
                    else:
                        invite_creator = conn.execute(
                            """
                            SELECT created_by
                            FROM invitations
                            WHERE tenant_id = ?
                              AND (
                                patient_id = ?
                                OR accepted_user_id = (
                                    SELECT id
                                    FROM users
                                    WHERE tenant_id = ? AND actor_id = ?
                                    LIMIT 1
                                )
                              )
                            ORDER BY COALESCE(accepted_at, created_at) DESC, id DESC
                            LIMIT 1
                            """,
                            (ctx.tenant_id, row["patient_id"], ctx.tenant_id, row["patient_id"]),
                        ).fetchone()
                        if (
                            invite_creator is not None
                            and invite_creator["created_by"] != ctx.actor_id
                        ):
                            counterpart_actor_id = invite_creator["created_by"]
                    if counterpart_actor_id:
                        counterpart_user = conn.execute(
                            """
                            SELECT display_name, first_name, last_name, role
                            FROM users
                            WHERE tenant_id = ? AND actor_id = ?
                            LIMIT 1
                            """,
                            (ctx.tenant_id, counterpart_actor_id),
                        ).fetchone()
                        if counterpart_user is not None:
                            counterpart_display_name = self._resolve_user_display_name(
                                role=counterpart_user["role"],
                                display_name=counterpart_user["display_name"],
                                first_name=counterpart_user["first_name"],
                                last_name=counterpart_user["last_name"],
                            )
                    if counterpart_actor_id is None:
                        counterpart_actor_id = self._lookup_default_patient_counterpart_actor_id(
                            conn,
                            tenant_id=ctx.tenant_id,
                            patient_actor_id=ctx.actor_id,
                        )
                        if counterpart_actor_id:
                            counterpart_user = conn.execute(
                                """
                                SELECT display_name, first_name, last_name, role
                                FROM users
                                WHERE tenant_id = ? AND actor_id = ?
                                LIMIT 1
                                """,
                                (ctx.tenant_id, counterpart_actor_id),
                            ).fetchone()
                            if counterpart_user is not None:
                                counterpart_display_name = self._resolve_user_display_name(
                                    role=counterpart_user["role"],
                                    display_name=counterpart_user["display_name"],
                                    first_name=counterpart_user["first_name"],
                                    last_name=counterpart_user["last_name"],
                                )
                else:
                    counterpart_actor_id = row["patient_id"]
                    counterpart_display_name = patient_display_name

                if counterpart_actor_id:
                    counterpart_user_row = conn.execute(
                        """
                        SELECT id,
                               actor_id,
                               display_name,
                               first_name,
                               last_name,
                               role,
                               avatar_storage_key,
                               updated_at
                        FROM users
                        WHERE tenant_id = ? AND actor_id = ?
                        LIMIT 1
                        """,
                        (ctx.tenant_id, counterpart_actor_id),
                    ).fetchone()
                    if counterpart_user_row is None:
                        counterpart_user_row = conn.execute(
                            """
                            SELECT id,
                                   actor_id,
                                   display_name,
                                   first_name,
                                   last_name,
                                   role,
                                   avatar_storage_key,
                                   updated_at
                            FROM users
                            WHERE tenant_id = ? AND id = ?
                            LIMIT 1
                            """,
                            (ctx.tenant_id, counterpart_actor_id),
                        ).fetchone()
                        if counterpart_user_row is not None:
                            counterpart_actor_id = counterpart_user_row["actor_id"]
                    if counterpart_user_row is not None:
                        if not counterpart_display_name:
                            counterpart_display_name = self._resolve_user_display_name(
                                role=counterpart_user_row["role"],
                                display_name=counterpart_user_row["display_name"],
                                first_name=counterpart_user_row["first_name"],
                                last_name=counterpart_user_row["last_name"],
                            )
                        if counterpart_user_row["avatar_storage_key"]:
                            avatar_version = int(
                                self._from_iso(counterpart_user_row["updated_at"]).timestamp()
                            )
                            counterpart_avatar_url = f"/v1/conversations/{conversation_id}/actors/{counterpart_actor_id}/avatar?v={avatar_version}"

        if row is None:
            raise ApiError(403, "forbidden_conversation")
        if ctx.role == ROLE_PATIENT and row["patient_id"] != ctx.actor_id:
            raise ApiError(403, "forbidden_patient_actor")

        return {
            "id": row["id"],
            "tenantId": row["tenant_id"],
            "patientId": row["patient_id"],
            "patientDisplayName": patient_display_name,
            "counterpartActorId": counterpart_actor_id,
            "counterpartDisplayName": counterpart_display_name,
            "counterpartAvatarUrl": counterpart_avatar_url,
            "classification": row["classification"],
            "classificationReason": row["classification_reason"],
            "classifiedAt": row["classified_at"],
            "classifiedBy": row["classified_by"],
            "retentionUntil": row["retention_until"],
            "legalHold": bool(row["legal_hold"]),
            "legalHoldReason": row["legal_hold_reason"],
            "legalHoldSetBy": row["legal_hold_set_by"],
            "createdAt": row["created_at"],
            "lastMessageAt": row["last_message_at"],
        }

    def get_conversation_actor_avatar_meta(
        self,
        ctx: RequestContext,
        conversation_id: str,
        actor_id: str,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE, PURPOSE_DSAR})
        validate_identifier(conversation_id, "conversation_id")
        validate_identifier(actor_id, "actor_id")

        with self.db.connect() as conn:
            conversation = conn.execute(
                """
                SELECT id, patient_id, classified_by, legal_hold_set_by
                FROM conversations
                WHERE id = ? AND tenant_id = ?
                LIMIT 1
                """,
                (conversation_id, ctx.tenant_id),
            ).fetchone()
            if conversation is None:
                raise ApiError(403, "forbidden_conversation")
            if ctx.role == ROLE_PATIENT and conversation["patient_id"] != ctx.actor_id:
                raise ApiError(403, "forbidden_patient_actor")

            # Ensure actor_id is part of this conversation context to prevent broad tenant-wide avatar enumeration.
            if actor_id != conversation["patient_id"]:
                participant = conn.execute(
                    """
                    SELECT 1
                    FROM messages
                    WHERE tenant_id = ?
                      AND conversation_id = ?
                      AND sender_id = ?
                    LIMIT 1
                    """,
                    (ctx.tenant_id, conversation_id, actor_id),
                ).fetchone()
                if participant is None and actor_id not in {
                    conversation["classified_by"],
                    conversation["legal_hold_set_by"],
                }:
                    invite_creator = conn.execute(
                        """
                        SELECT 1
                        FROM invitations
                        WHERE tenant_id = ?
                          AND created_by = ?
                          AND (
                            patient_id = ?
                            OR accepted_user_id = (
                                SELECT id
                                FROM users
                                WHERE tenant_id = ? AND actor_id = ?
                                LIMIT 1
                            )
                          )
                        LIMIT 1
                        """,
                        (
                            ctx.tenant_id,
                            actor_id,
                            conversation["patient_id"],
                            ctx.tenant_id,
                            conversation["patient_id"],
                        ),
                    ).fetchone()
                    if invite_creator is None:
                        fallback_counterpart_actor_id = None
                        if ctx.role == ROLE_PATIENT:
                            fallback_counterpart_actor_id = (
                                self._lookup_default_patient_counterpart_actor_id(
                                    conn,
                                    tenant_id=ctx.tenant_id,
                                    patient_actor_id=conversation["patient_id"],
                                )
                            )
                        if actor_id != fallback_counterpart_actor_id:
                            raise ApiError(403, "forbidden_actor")

            user_row = conn.execute(
                """
                SELECT avatar_storage_key
                FROM users
                WHERE tenant_id = ? AND actor_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id, actor_id),
            ).fetchone()
            if user_row is None or not user_row["avatar_storage_key"]:
                raise ApiError(404, "avatar_not_found")

        key = user_row["avatar_storage_key"]
        return {
            "storageKey": key,
            "mimeType": self._mime_type_for_key(key),
            "filename": sanitize_filename(key.rsplit("/", 1)[-1] or "avatar.webp"),
        }

    def list_messages(
        self,
        ctx: RequestContext,
        conversation_id: str,
        *,
        limit: int = 100,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE, PURPOSE_DSAR})
        validate_identifier(conversation_id, "conversation_id")

        if limit < 1 or limit > self._max_message_page_size:
            raise ApiError(400, "invalid_limit")

        cursor_created_at, cursor_id = self._parse_cursor(cursor) if cursor else (None, None)
        message_reads: dict[str, list[str]] = {}
        message_attachments: dict[str, list[dict[str, Any]]] = {}

        with self.db.connect() as conn:
            conversation = conn.execute(
                """
                SELECT id, patient_id
                FROM conversations
                WHERE id = ? AND tenant_id = ?
                """,
                (conversation_id, ctx.tenant_id),
            ).fetchone()
            if conversation is None:
                raise ApiError(403, "forbidden_conversation")
            if ctx.role == ROLE_PATIENT and conversation["patient_id"] != ctx.actor_id:
                raise ApiError(403, "forbidden_patient_actor")

            params: list[str | int] = [ctx.tenant_id, conversation_id]
            query = """
                SELECT id,
                       conversation_id,
                       tenant_id,
                       sender_id,
                       body,
                       promoted_to_record,
                       created_at
                FROM messages
                WHERE tenant_id = ? AND conversation_id = ?
            """
            if cursor_created_at is not None and cursor_id is not None:
                query += """
                    AND (
                        created_at > ?
                        OR (created_at = ? AND id > ?)
                    )
                """
                params.extend([cursor_created_at, cursor_created_at, cursor_id])
            query += """
                ORDER BY created_at ASC, id ASC
                LIMIT ?
            """
            params.append(limit + 1)
            rows = conn.execute(query, tuple(params)).fetchall()

            message_ids = [row["id"] for row in rows]
            if message_ids:
                placeholders = ", ".join(["?"] * len(message_ids))
                read_rows = conn.execute(
                    f"""
                    SELECT message_id, reader_id
                    FROM message_reads
                    WHERE tenant_id = ? AND message_id IN ({placeholders})
                    ORDER BY reader_id ASC
                    """,
                    tuple([ctx.tenant_id, *message_ids]),
                ).fetchall()
                for read_row in read_rows:
                    message_reads.setdefault(read_row["message_id"], []).append(
                        read_row["reader_id"]
                    )

                attachment_rows = conn.execute(
                    f"""
                    SELECT id,
                           message_id,
                           filename,
                           mime_type,
                           size_bytes,
                           encrypted,
                           encrypted_metadata,
                           created_at
                    FROM attachments
                    WHERE tenant_id = ? AND message_id IN ({placeholders})
                    ORDER BY created_at ASC, id ASC
                    """,
                    tuple([ctx.tenant_id, *message_ids]),
                ).fetchall()
                for attachment in attachment_rows:
                    message_attachments.setdefault(attachment["message_id"], []).append(
                        {
                            "id": attachment["id"],
                            "filename": attachment["filename"],
                            "mimeType": attachment["mime_type"],
                            "sizeBytes": int(attachment["size_bytes"]),
                            "encrypted": bool(attachment["encrypted"]),
                            "encryptedMetadata": attachment["encrypted_metadata"],
                            "createdAt": attachment["created_at"],
                        }
                    )

        next_cursor: str | None = None
        if len(rows) > limit:
            boundary = rows[limit - 1]
            next_cursor = self._encode_cursor(boundary["created_at"], boundary["id"])
            rows = rows[:limit]

        items = [
            {
                "id": row["id"],
                "conversationId": row["conversation_id"],
                "senderId": row["sender_id"],
                "body": row["body"],
                "createdAt": row["created_at"],
                "promotedToRecord": bool(row["promoted_to_record"]),
                "messageType": "TEXT",
                "readBy": message_reads.get(row["id"], []),
                "attachments": message_attachments.get(row["id"], []),
            }
            for row in rows
        ]
        payload: dict[str, Any] = {"items": items}
        if next_cursor is not None:
            payload["nextCursor"] = next_cursor
        return payload

    def get_auth_config(self) -> dict[str, Any]:
        issuer = os.getenv("HEILKOM_OIDC_ISSUER") or os.getenv("HEILKOM_JWT_ISSUER", "heilkom")
        client_id = os.getenv("HEILKOM_OIDC_CLIENT_ID", "heilkom-web")
        audience = os.getenv("HEILKOM_OIDC_AUDIENCE") or os.getenv(
            "HEILKOM_JWT_AUDIENCE", "heilkom-api"
        )
        scopes = os.getenv("HEILKOM_OIDC_SCOPES", "openid profile email")
        redirect_uri = os.getenv("HEILKOM_OIDC_REDIRECT_URI", "http://localhost:8080/auth/callback")
        logout_redirect_uri = os.getenv(
            "HEILKOM_OIDC_LOGOUT_REDIRECT_URI", "http://localhost:8080/login"
        )
        provider = os.getenv("HEILKOM_AUTH_PROVIDER", "local")
        dev_token_login = os.getenv("HEILKOM_DEV_TOKEN_LOGIN", "").lower() in {"1", "true", "yes"}
        return {
            "issuer": issuer,
            "clientId": client_id,
            "audience": audience,
            "scopes": scopes,
            "redirectUri": redirect_uri,
            "logoutRedirectUri": logout_redirect_uri,
            "provider": provider,
            "devTokenLogin": dev_token_login,
        }

    def ensure_bootstrap_user_from_env(self) -> None:
        email = os.getenv("HEILKOM_BOOTSTRAP_EMAIL", "").strip()
        password = os.getenv("HEILKOM_BOOTSTRAP_PASSWORD", "")

        tenant_id = os.getenv("HEILKOM_BOOTSTRAP_TENANT_ID", "tenantA").strip()
        actor_id = os.getenv("HEILKOM_BOOTSTRAP_ACTOR_ID", "hpA").strip()
        display_name = os.getenv("HEILKOM_BOOTSTRAP_DISPLAY_NAME", "").strip()
        role = os.getenv("HEILKOM_BOOTSTRAP_ROLE", ROLE_PRACTITIONER).strip().upper()
        purpose = os.getenv("HEILKOM_BOOTSTRAP_PURPOSE", PURPOSE_TREATMENT).strip().lower()
        if role not in {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR}:
            role = ROLE_PRACTITIONER
        if purpose not in {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE, PURPOSE_DSAR}:
            purpose = PURPOSE_TREATMENT
        if email and password:
            if not display_name and role == ROLE_PRACTITIONER:
                display_name = "Heilpraktiker"
            self.upsert_local_user(
                tenant_id=tenant_id,
                actor_id=actor_id,
                display_name=display_name or None,
                email=email,
                password=password,
                role=role,
                purpose=purpose,
                active=True,
            )

        patient_email = os.getenv("HEILKOM_BOOTSTRAP_PATIENT_EMAIL", "").strip()
        patient_password = os.getenv("HEILKOM_BOOTSTRAP_PATIENT_PASSWORD", "")
        if not patient_email or not patient_password:
            return

        patient_tenant_id = os.getenv("HEILKOM_BOOTSTRAP_PATIENT_TENANT_ID", tenant_id).strip()
        patient_actor_id = os.getenv("HEILKOM_BOOTSTRAP_PATIENT_ACTOR_ID", "patientA").strip()
        patient_display_name = os.getenv("HEILKOM_BOOTSTRAP_PATIENT_DISPLAY_NAME", "").strip()
        patient_first_name = os.getenv("HEILKOM_BOOTSTRAP_PATIENT_FIRST_NAME", "").strip() or None
        patient_last_name = os.getenv("HEILKOM_BOOTSTRAP_PATIENT_LAST_NAME", "").strip() or None
        if not patient_display_name and (patient_first_name or patient_last_name):
            patient_display_name = " ".join(
                part for part in [patient_first_name, patient_last_name] if part
            )
        self.upsert_local_user(
            tenant_id=patient_tenant_id,
            actor_id=patient_actor_id,
            display_name=patient_display_name or None,
            first_name=patient_first_name,
            last_name=patient_last_name,
            email=patient_email,
            password=patient_password,
            role=ROLE_PATIENT,
            purpose=PURPOSE_TREATMENT,
            active=True,
        )

    def upsert_local_user(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        display_name: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
        email: str,
        password: str,
        role: str,
        purpose: str,
        active: bool = True,
    ) -> dict[str, Any]:
        validate_identifier(tenant_id, "tenant_id")
        validate_identifier(actor_id, "actor_id")
        normalized_email = self._normalize_email(email)
        if role not in {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR}:
            raise ApiError(400, "invalid_role")
        if purpose not in {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE, PURPOSE_DSAR}:
            raise ApiError(400, "invalid_purpose")
        if not isinstance(password, str) or len(password) < 8:
            raise ApiError(400, "password_too_short")
        normalized_display_name: str | None = None
        if display_name is not None:
            if not isinstance(display_name, str):
                raise ApiError(400, "invalid_display_name")
            candidate = display_name.strip()
            if candidate:
                if len(candidate) > 120:
                    raise ApiError(400, "display_name_too_long")
                normalized_display_name = candidate
        normalized_first_name = self._normalized_text(
            first_name, max_length=50, field_error="invalid_first_name"
        )
        normalized_last_name = self._normalized_text(
            last_name, max_length=50, field_error="invalid_last_name"
        )

        now_iso = self._to_iso(self._utc_now())
        password_hash = self._password_scrypt(password)
        user_id = f"user-{uuid.uuid4().hex[:24]}"

        def _operation(conn: Any) -> dict[str, Any]:
            existing = conn.execute(
                """
                SELECT id
                FROM users
                WHERE email = ?
                """,
                (normalized_email,),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO users (
                        id,
                        tenant_id,
                        actor_id,
                        display_name,
                        first_name,
                        last_name,
                        email,
                        password_hash,
                        role,
                        purpose,
                        active,
                        created_at,
                        updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        tenant_id,
                        actor_id,
                        normalized_display_name,
                        normalized_first_name,
                        normalized_last_name,
                        normalized_email,
                        password_hash,
                        role,
                        purpose,
                        1 if active else 0,
                        now_iso,
                        now_iso,
                    ),
                )
                result_id = user_id
            else:
                result_id = existing["id"]
                conn.execute(
                    """
                    UPDATE users
                    SET tenant_id = ?,
                        actor_id = ?,
                        display_name = COALESCE(?, display_name),
                        first_name = COALESCE(?, first_name),
                        last_name = COALESCE(?, last_name),
                        password_hash = ?,
                        role = ?,
                        purpose = ?,
                        active = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        tenant_id,
                        actor_id,
                        normalized_display_name,
                        normalized_first_name,
                        normalized_last_name,
                        password_hash,
                        role,
                        purpose,
                        1 if active else 0,
                        now_iso,
                        result_id,
                    ),
                )

            return {
                "id": result_id,
                "tenantId": tenant_id,
                "actorId": actor_id,
                "displayName": normalized_display_name,
                "email": normalized_email,
                "role": role,
                "purpose": purpose,
                "active": active,
            }

        return self._run_write_operation(_operation)

    def auth_login(
        self, email: str, password: str, *, now: datetime | None = None
    ) -> dict[str, Any]:
        normalized_email = self._normalize_email(email)
        if not isinstance(password, str) or not password:
            raise self._friendly_auth_error()

        now_dt = self._utc_now(now)
        now_iso = self._to_iso(now_dt)
        expires_at = self._to_iso(now_dt + timedelta(minutes=10))
        code = f"{secrets.randbelow(1_000_000):06d}"
        code_hash = self._otp_code_hash(code)
        max_attempts = 5

        def _operation(conn: Any) -> dict[str, Any]:
            user = conn.execute(
                """
                SELECT id, tenant_id, actor_id, email, password_hash, role, purpose, active
                FROM users
                WHERE email = ?
                """,
                (normalized_email,),
            ).fetchone()
            if user is None or not bool(user["active"]):
                raise self._friendly_auth_error()
            if not self._verify_password_hash(password, user["password_hash"]):
                raise self._friendly_auth_error()

            conn.execute(
                """
                UPDATE auth_otp_codes
                SET consumed_at = ?
                WHERE email = ? AND consumed_at IS NULL
                """,
                (now_iso, normalized_email),
            )

            otp_id = f"otp-{uuid.uuid4().hex[:24]}"
            conn.execute(
                """
                INSERT INTO auth_otp_codes (
                    id,
                    user_id,
                    tenant_id,
                    email,
                    code_hash,
                    attempt_count,
                    max_attempts,
                    created_at,
                    expires_at,
                    consumed_at
                ) VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, NULL)
                """,
                (
                    otp_id,
                    user["id"],
                    user["tenant_id"],
                    normalized_email,
                    code_hash,
                    max_attempts,
                    now_iso,
                    expires_at,
                ),
            )
            append_audit_event(
                conn,
                tenant_id=user["tenant_id"],
                actor_id=user["actor_id"],
                action="auth_otp_sent",
                resource_type="user",
                resource_id=user["id"],
                occurred_at=now_iso,
                metadata={"email_hash": self._hash_pii(normalized_email)[:16]},
            )
            return {
                "tenantId": user["tenant_id"],
                "actorId": user["actor_id"],
                "otpCode": code,
            }

        self._run_write_operation(_operation)
        self._send_otp_mail(to_email=normalized_email, code=code)
        response: dict[str, Any] = {"step": "code_sent"}
        if os.getenv("HEILKOM_DEV_EXPOSE_OTP", "").lower() in {"1", "true", "yes"}:
            response["devCode"] = code
        return response

    def auth_verify_code(
        self,
        email: str,
        code: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        normalized_email = self._normalize_email(email)
        if not isinstance(code, str) or not re.fullmatch(r"\d{6}", code.strip()):
            raise ApiError(401, "invalid_code")
        normalized_code = code.strip()
        now_dt = self._utc_now(now)
        now_iso = self._to_iso(now_dt)
        refresh_ttl_days = int(os.getenv("HEILKOM_REFRESH_TOKEN_TTL_DAYS", "14"))
        refresh_expires = self._to_iso(now_dt + timedelta(days=max(1, refresh_ttl_days)))

        def _operation(conn: Any) -> dict[str, Any]:
            user = conn.execute(
                """
                SELECT id,
                       tenant_id,
                       actor_id,
                       display_name,
                       first_name,
                       last_name,
                       role,
                       purpose,
                       active,
                       auth_method
                FROM users
                WHERE email = ?
                """,
                (normalized_email,),
            ).fetchone()
            if user is None or not bool(user["active"]):
                raise ApiError(401, "invalid_code")

            otp = conn.execute(
                """
                SELECT id,
                       code_hash,
                       attempt_count,
                       max_attempts,
                       expires_at,
                       consumed_at
                FROM auth_otp_codes
                WHERE email = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (normalized_email,),
            ).fetchone()
            if otp is None or otp["consumed_at"] is not None:
                raise ApiError(401, "invalid_code")

            attempts = int(otp["attempt_count"])
            max_attempts_value = int(otp["max_attempts"])
            if attempts >= max_attempts_value or otp["expires_at"] <= now_iso:
                conn.execute(
                    "UPDATE auth_otp_codes SET consumed_at = ? WHERE id = ?",
                    (now_iso, otp["id"]),
                )
                return {"error": "invalid_code", "status": 401}

            if not hmac.compare_digest(self._otp_code_hash(normalized_code), otp["code_hash"]):
                attempts += 1
                consumed_at = now_iso if attempts >= max_attempts_value else None
                conn.execute(
                    """
                    UPDATE auth_otp_codes
                    SET attempt_count = ?, consumed_at = COALESCE(consumed_at, ?)
                    WHERE id = ?
                    """,
                    (attempts, consumed_at, otp["id"]),
                )
                return {"error": "invalid_code", "status": 401}

            conn.execute(
                "UPDATE auth_otp_codes SET consumed_at = ? WHERE id = ?",
                (now_iso, otp["id"]),
            )

            refresh_token = secrets.token_urlsafe(48)
            refresh_id = f"rt-{uuid.uuid4().hex[:24]}"
            refresh_hash = self._hash_secret(refresh_token)
            conn.execute(
                """
                INSERT INTO auth_refresh_tokens (
                    id,
                    user_id,
                    tenant_id,
                    token_hash,
                    created_at,
                    expires_at,
                    revoked_at
                ) VALUES (?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    refresh_id,
                    user["id"],
                    user["tenant_id"],
                    refresh_hash,
                    now_iso,
                    refresh_expires,
                ),
            )
            access_token = self._issue_access_token(
                tenant_id=user["tenant_id"],
                actor_id=user["actor_id"],
                role=user["role"],
                purpose=user["purpose"],
                display_name=self._resolve_user_display_name(
                    role=user["role"],
                    display_name=user["display_name"],
                    first_name=user["first_name"],
                    last_name=user["last_name"],
                ),
                auth_method=user["auth_method"],
                session_id=refresh_id,
                now=now_dt,
            )

            append_audit_event(
                conn,
                tenant_id=user["tenant_id"],
                actor_id=user["actor_id"],
                action="auth_login_success",
                resource_type="user",
                resource_id=user["id"],
                occurred_at=now_iso,
                metadata={},
            )
            return {
                "accessToken": access_token,
                "refreshToken": refresh_token,
            }

        payload = self._run_write_operation(_operation)
        if "error" in payload:
            raise ApiError(int(payload.get("status", 401)), str(payload["error"]))
        return payload

    def auth_refresh(self, refresh_token: str, *, now: datetime | None = None) -> dict[str, Any]:
        if not isinstance(refresh_token, str) or not refresh_token.strip():
            raise ApiError(401, "invalid_refresh_token")
        token_hash = self._hash_secret(refresh_token.strip())
        now_dt = self._utc_now(now)
        now_iso = self._to_iso(now_dt)
        refresh_ttl_days = int(os.getenv("HEILKOM_REFRESH_TOKEN_TTL_DAYS", "14"))
        refresh_expires = self._to_iso(now_dt + timedelta(days=max(1, refresh_ttl_days)))

        def _operation(conn: Any) -> dict[str, Any]:
            row = conn.execute(
                """
                SELECT rt.id AS refresh_id,
                       rt.user_id AS user_id,
                       rt.tenant_id AS tenant_id,
                       rt.expires_at AS expires_at,
                       rt.revoked_at AS revoked_at,
                       u.actor_id AS actor_id,
                       u.display_name AS display_name,
                       u.first_name AS first_name,
                       u.last_name AS last_name,
                       u.role AS role,
                       u.purpose AS purpose,
                       u.auth_method AS auth_method,
                       u.active AS active
                FROM auth_refresh_tokens AS rt
                JOIN users AS u ON u.id = rt.user_id
                WHERE rt.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if (
                row is None
                or row["revoked_at"] is not None
                or row["expires_at"] <= now_iso
                or not bool(row["active"])
            ):
                raise ApiError(401, "invalid_refresh_token")

            conn.execute(
                "UPDATE auth_refresh_tokens SET revoked_at = ? WHERE id = ?",
                (now_iso, row["refresh_id"]),
            )

            next_refresh_token = secrets.token_urlsafe(48)
            next_refresh_id = f"rt-{uuid.uuid4().hex[:24]}"
            next_hash = self._hash_secret(next_refresh_token)
            conn.execute(
                """
                INSERT INTO auth_refresh_tokens (
                    id,
                    user_id,
                    tenant_id,
                    token_hash,
                    created_at,
                    expires_at,
                    revoked_at
                ) VALUES (?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    next_refresh_id,
                    row["user_id"],
                    row["tenant_id"],
                    next_hash,
                    now_iso,
                    refresh_expires,
                ),
            )
            access_token = self._issue_access_token(
                tenant_id=row["tenant_id"],
                actor_id=row["actor_id"],
                role=row["role"],
                purpose=row["purpose"],
                display_name=self._resolve_user_display_name(
                    role=row["role"],
                    display_name=row["display_name"],
                    first_name=row["first_name"],
                    last_name=row["last_name"],
                ),
                auth_method=row["auth_method"],
                session_id=next_refresh_id,
                now=now_dt,
            )
            return {
                "accessToken": access_token,
                "refreshToken": next_refresh_token,
            }

        return self._run_write_operation(_operation)

    def get_user_me(self, ctx: RequestContext) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, PURPOSES)

        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT id,
                       tenant_id,
                       actor_id,
                       display_name,
                       first_name,
                       last_name,
                       email,
                       role,
                       purpose,
                       auth_method,
                       avatar_storage_key,
                       consent_given_at,
                       deletion_status,
                       deletion_requested_at,
                       deletion_scheduled_at,
                       created_at,
                       updated_at
                FROM users
                WHERE tenant_id = ? AND actor_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id, ctx.actor_id),
            ).fetchone()

        if row is None:
            raise ApiError(403, "forbidden_user")

        display_name = self._resolve_user_display_name(
            role=row["role"],
            display_name=row["display_name"],
            first_name=row["first_name"],
            last_name=row["last_name"],
        )
        auth_method = (row["auth_method"] or "").strip() or (ctx.auth_method or "local")
        avatar_url: str | None = None
        if row["avatar_storage_key"]:
            avatar_url = (
                f"/v1/users/me/avatar?v={int(self._from_iso(row['updated_at']).timestamp())}"
            )

        return {
            "userId": row["id"],
            "tenantId": row["tenant_id"],
            "actorId": row["actor_id"],
            "email": row["email"],
            "displayName": display_name,
            "firstName": row["first_name"],
            "lastName": row["last_name"],
            "role": row["role"],
            "purpose": row["purpose"],
            "authMethod": auth_method,
            "avatarUrl": avatar_url,
            "consentGivenAt": row["consent_given_at"],
            "deletionStatus": row["deletion_status"],
            "deletionRequestedAt": row["deletion_requested_at"],
            "deletionScheduledAt": row["deletion_scheduled_at"],
            "createdAt": row["created_at"],
            "updatedAt": row["updated_at"],
        }

    def patch_user_me(
        self,
        ctx: RequestContext,
        *,
        display_name: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, PURPOSES)

        now_iso = self._to_iso(self._utc_now(now))
        normalized_display_name = self._normalized_text(
            display_name, max_length=80, field_error="invalid_display_name"
        )
        if (
            display_name is not None
            and normalized_display_name is not None
            and len(normalized_display_name) < 2
        ):
            raise ApiError(400, "display_name_too_short")
        normalized_first_name = self._normalized_text(
            first_name, max_length=50, field_error="invalid_first_name"
        )
        normalized_last_name = self._normalized_text(
            last_name, max_length=50, field_error="invalid_last_name"
        )

        if display_name is None and first_name is None and last_name is None:
            raise ApiError(400, "nothing_to_update")

        def _operation(conn: Any) -> dict[str, Any]:
            user = conn.execute(
                """
                SELECT id, display_name, first_name, last_name, role
                FROM users
                WHERE tenant_id = ? AND actor_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id, ctx.actor_id),
            ).fetchone()
            if user is None:
                raise ApiError(403, "forbidden_user")

            changed_fields: list[str] = []
            next_display_name = user["display_name"]
            next_first_name = user["first_name"]
            next_last_name = user["last_name"]

            if display_name is not None:
                next_display_name = normalized_display_name
                changed_fields.append("displayName")
            if first_name is not None:
                next_first_name = normalized_first_name
                changed_fields.append("firstName")
            if last_name is not None:
                next_last_name = normalized_last_name
                changed_fields.append("lastName")

            conn.execute(
                """
                UPDATE users
                SET display_name = ?,
                    first_name = ?,
                    last_name = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (next_display_name, next_first_name, next_last_name, now_iso, user["id"]),
            )

            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="user.profile_updated",
                resource_type="user",
                resource_id=user["id"],
                occurred_at=now_iso,
                metadata={"changedFields": changed_fields},
            )

            resolved_display = (
                next_display_name or ""
            ).strip() or self._default_display_name_for_role(user["role"])
            return {
                "userId": user["id"],
                "displayName": resolved_display,
                "firstName": next_first_name,
                "lastName": next_last_name,
                "updatedAt": now_iso,
            }

        return self._run_write_operation(_operation)

    def change_password(
        self,
        ctx: RequestContext,
        *,
        current_password: str,
        new_password: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, PURPOSES)
        if not isinstance(current_password, str) or not current_password:
            raise ApiError(400, "current_password_invalid")
        self._validate_new_password(new_password)

        now_iso = self._to_iso(self._utc_now(now))
        session_id = self._current_session_id(ctx)

        def _operation(conn: Any) -> dict[str, Any]:
            user = conn.execute(
                """
                SELECT id, password_hash, auth_method
                FROM users
                WHERE tenant_id = ? AND actor_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id, ctx.actor_id),
            ).fetchone()
            if user is None:
                raise ApiError(403, "forbidden_user")
            if (user["auth_method"] or "local").lower() != "local":
                raise ApiError(405, "method_not_allowed")
            if not self._verify_password_hash(current_password, user["password_hash"]):
                raise ApiError(401, "current_password_invalid")
            if self._verify_password_hash(new_password.strip(), user["password_hash"]):
                raise ApiError(400, "password_unchanged")

            conn.execute(
                """
                UPDATE users
                SET password_hash = ?, updated_at = ?
                WHERE id = ?
                """,
                (self._password_scrypt(new_password.strip()), now_iso, user["id"]),
            )
            if session_id:
                conn.execute(
                    """
                    UPDATE auth_refresh_tokens
                    SET revoked_at = ?
                    WHERE user_id = ? AND revoked_at IS NULL AND id != ?
                    """,
                    (now_iso, user["id"], session_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE auth_refresh_tokens
                    SET revoked_at = ?
                    WHERE user_id = ? AND revoked_at IS NULL
                    """,
                    (now_iso, user["id"]),
                )

            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="user.password_changed",
                resource_type="user",
                resource_id=user["id"],
                occurred_at=now_iso,
                metadata={"session_scope": "others" if session_id else "all"},
            )
            return {"success": True, "message": "password_changed"}

        return self._run_write_operation(_operation)

    def set_user_avatar(
        self,
        ctx: RequestContext,
        *,
        filename: str,
        content_type: str,
        payload: bytes,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, PURPOSES)
        if self.storage is None:
            raise ApiError(500, "storage_not_configured")
        mime_type = (content_type or "").strip().lower()
        if mime_type not in _AVATAR_ALLOWED_MIME_TYPES:
            raise ApiError(400, "invalid_file_type")
        if not payload or len(payload) > 2 * 1024 * 1024:
            raise ApiError(400, "file_too_large")

        try:
            with Image.open(BytesIO(payload)) as source:
                image = source.convert("RGB")
                width, height = image.size
                side = min(width, height)
                left = int((width - side) / 2)
                top = int((height - side) / 2)
                image = image.crop((left, top, left + side, top + side))
                image = image.resize((256, 256), Image.Resampling.LANCZOS)
                out = BytesIO()
                image.save(out, format="WEBP", quality=90, method=6)
                normalized_payload = out.getvalue()
        except (UnidentifiedImageError, OSError) as exc:
            raise ApiError(400, "invalid_file_type") from exc

        now_iso = self._to_iso(self._utc_now(now))
        key = f"{ctx.tenant_id}/users/{ctx.actor_id}/avatar-{uuid.uuid4().hex[:12]}.webp"
        self.storage.save_bytes(key, normalized_payload, "image/webp")

        try:

            def _operation(conn: Any) -> dict[str, Any]:
                user = conn.execute(
                    """
                    SELECT id, avatar_storage_key
                    FROM users
                    WHERE tenant_id = ? AND actor_id = ?
                    LIMIT 1
                    """,
                    (ctx.tenant_id, ctx.actor_id),
                ).fetchone()
                if user is None:
                    raise ApiError(403, "forbidden_user")
                previous_key = user["avatar_storage_key"]
                conn.execute(
                    """
                    UPDATE users
                    SET avatar_storage_key = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (key, now_iso, user["id"]),
                )
                append_audit_event(
                    conn,
                    tenant_id=ctx.tenant_id,
                    actor_id=ctx.actor_id,
                    action="user.avatar_updated",
                    resource_type="user",
                    resource_id=user["id"],
                    occurred_at=now_iso,
                    metadata={},
                )
                return {"userId": user["id"], "previousKey": previous_key}

            result = self._run_write_operation(_operation)
        except Exception:
            self.storage.delete(key)
            raise

        if result.get("previousKey"):
            self.storage.delete(str(result["previousKey"]))
        return {"avatarUrl": f"/v1/users/me/avatar?v={int(self._from_iso(now_iso).timestamp())}"}

    def get_user_avatar_meta(self, ctx: RequestContext) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, PURPOSES)
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT avatar_storage_key
                FROM users
                WHERE tenant_id = ? AND actor_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id, ctx.actor_id),
            ).fetchone()
        if row is None or not row["avatar_storage_key"]:
            raise ApiError(404, "avatar_not_found")
        return {
            "storageKey": row["avatar_storage_key"],
            "mimeType": self._mime_type_for_key(row["avatar_storage_key"]),
            "filename": sanitize_filename(
                row["avatar_storage_key"].rsplit("/", 1)[-1] or "avatar.webp"
            ),
        }

    def delete_user_avatar(
        self, ctx: RequestContext, *, now: datetime | None = None
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, PURPOSES)
        now_iso = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> dict[str, Any]:
            row = conn.execute(
                """
                SELECT id, avatar_storage_key
                FROM users
                WHERE tenant_id = ? AND actor_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id, ctx.actor_id),
            ).fetchone()
            if row is None:
                raise ApiError(403, "forbidden_user")
            conn.execute(
                "UPDATE users SET avatar_storage_key = NULL, updated_at = ? WHERE id = ?",
                (now_iso, row["id"]),
            )
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="user.avatar_deleted",
                resource_type="user",
                resource_id=row["id"],
                occurred_at=now_iso,
                metadata={},
            )
            return {"storageKey": row["avatar_storage_key"]}

        result = self._run_write_operation(_operation)
        key = result.get("storageKey")
        if isinstance(key, str) and key and self.storage is not None:
            self.storage.delete(key)
        return {"deleted": True, "deletedAt": now_iso}

    def get_tenant_branding(self, ctx: RequestContext) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN, ROLE_PATIENT, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, PURPOSES)

        defaults = self._branding_defaults()
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT tenant_id,
                       primary_color,
                       accent_color,
                       logo_storage_key,
                       updated_at,
                       updated_by
                FROM tenant_branding
                WHERE tenant_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id,),
            ).fetchone()
        if row is None:
            return {
                "tenantId": ctx.tenant_id,
                "primaryColor": defaults["primaryColor"],
                "accentColor": defaults["accentColor"],
                "logoUrl": None,
                "updatedAt": None,
                "updatedBy": None,
            }
        logo_url: str | None = None
        if row["logo_storage_key"]:
            logo_url = f"/v1/tenants/me/branding/logo?v={int(self._from_iso(row['updated_at']).timestamp())}"
        return {
            "tenantId": row["tenant_id"],
            "primaryColor": row["primary_color"],
            "accentColor": row["accent_color"],
            "logoUrl": logo_url,
            "updatedAt": row["updated_at"],
            "updatedBy": row["updated_by"],
        }

    def patch_tenant_branding(
        self,
        ctx: RequestContext,
        *,
        primary_color: str | None = None,
        accent_color: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, PURPOSES)
        if primary_color is None and accent_color is None:
            raise ApiError(400, "nothing_to_update")

        normalized_primary = (
            self._validate_hsl_token(primary_color) if primary_color is not None else None
        )
        normalized_accent = (
            self._validate_hsl_token(accent_color) if accent_color is not None else None
        )
        now_iso = self._to_iso(self._utc_now(now))
        defaults = self._branding_defaults()

        def _operation(conn: Any) -> dict[str, Any]:
            existing = conn.execute(
                """
                SELECT primary_color, accent_color, logo_storage_key
                FROM tenant_branding
                WHERE tenant_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id,),
            ).fetchone()
            next_primary = normalized_primary or (
                existing["primary_color"] if existing else defaults["primaryColor"]
            )
            next_accent = normalized_accent or (
                existing["accent_color"] if existing else defaults["accentColor"]
            )
            current_logo = existing["logo_storage_key"] if existing else None

            conn.execute(
                """
                INSERT INTO tenant_branding (
                    tenant_id,
                    primary_color,
                    accent_color,
                    logo_storage_key,
                    updated_at,
                    updated_by
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(tenant_id) DO UPDATE SET
                    primary_color = excluded.primary_color,
                    accent_color = excluded.accent_color,
                    logo_storage_key = excluded.logo_storage_key,
                    updated_at = excluded.updated_at,
                    updated_by = excluded.updated_by
                """,
                (ctx.tenant_id, next_primary, next_accent, current_logo, now_iso, ctx.actor_id),
            )
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="tenant.branding_updated",
                resource_type="tenant_branding",
                resource_id=ctx.tenant_id,
                occurred_at=now_iso,
                metadata={},
            )
            return {
                "tenantId": ctx.tenant_id,
                "primaryColor": next_primary,
                "accentColor": next_accent,
                "logoUrl": f"/v1/tenants/me/branding/logo?v={int(self._from_iso(now_iso).timestamp())}"
                if current_logo
                else None,
                "updatedAt": now_iso,
                "updatedBy": ctx.actor_id,
            }

        return self._run_write_operation(_operation)

    def set_tenant_logo(
        self,
        ctx: RequestContext,
        *,
        filename: str,
        content_type: str,
        payload: bytes,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, PURPOSES)
        if self.storage is None:
            raise ApiError(500, "storage_not_configured")
        mime_type = (content_type or "").strip().lower()
        if mime_type not in _BRANDING_LOGO_ALLOWED_MIME_TYPES:
            raise ApiError(400, "invalid_file_type")
        if not payload or len(payload) > 500 * 1024:
            raise ApiError(400, "file_too_large")

        ext = {
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/webp": ".webp",
        }[mime_type]
        clean_name = sanitize_filename(filename or f"logo{ext}")
        storage_key = f"{ctx.tenant_id}/branding/logo-{uuid.uuid4().hex[:12]}-{clean_name}{ext if not clean_name.lower().endswith(ext) else ''}"
        now_iso = self._to_iso(self._utc_now(now))
        self.storage.save_bytes(storage_key, payload, mime_type)

        try:

            def _operation(conn: Any) -> dict[str, Any]:
                defaults = self._branding_defaults()
                existing = conn.execute(
                    """
                    SELECT logo_storage_key, primary_color, accent_color
                    FROM tenant_branding
                    WHERE tenant_id = ?
                    LIMIT 1
                    """,
                    (ctx.tenant_id,),
                ).fetchone()
                previous_key = existing["logo_storage_key"] if existing else None
                primary_color = existing["primary_color"] if existing else defaults["primaryColor"]
                accent_color = existing["accent_color"] if existing else defaults["accentColor"]

                conn.execute(
                    """
                    INSERT INTO tenant_branding (
                        tenant_id,
                        primary_color,
                        accent_color,
                        logo_storage_key,
                        updated_at,
                        updated_by
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(tenant_id) DO UPDATE SET
                        primary_color = excluded.primary_color,
                        accent_color = excluded.accent_color,
                        logo_storage_key = excluded.logo_storage_key,
                        updated_at = excluded.updated_at,
                        updated_by = excluded.updated_by
                    """,
                    (
                        ctx.tenant_id,
                        primary_color,
                        accent_color,
                        storage_key,
                        now_iso,
                        ctx.actor_id,
                    ),
                )

                append_audit_event(
                    conn,
                    tenant_id=ctx.tenant_id,
                    actor_id=ctx.actor_id,
                    action="tenant.branding_updated",
                    resource_type="tenant_branding",
                    resource_id=ctx.tenant_id,
                    occurred_at=now_iso,
                    metadata={"logo_updated": True},
                )
                return {"previousKey": previous_key}

            result = self._run_write_operation(_operation)
        except Exception:
            self.storage.delete(storage_key)
            raise

        previous_key = result.get("previousKey")
        if isinstance(previous_key, str) and previous_key:
            self.storage.delete(previous_key)
        return {
            "logoUrl": f"/v1/tenants/me/branding/logo?v={int(self._from_iso(now_iso).timestamp())}"
        }

    def get_tenant_logo_meta(self, ctx: RequestContext) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, PURPOSES)
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT logo_storage_key
                FROM tenant_branding
                WHERE tenant_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id,),
            ).fetchone()
        if row is None or not row["logo_storage_key"]:
            raise ApiError(404, "logo_not_found")
        key = row["logo_storage_key"]
        return {
            "storageKey": key,
            "mimeType": self._mime_type_for_key(key),
            "filename": sanitize_filename(key.rsplit("/", 1)[-1] or "logo"),
        }

    def delete_tenant_logo(
        self, ctx: RequestContext, *, now: datetime | None = None
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, PURPOSES)
        now_iso = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> dict[str, Any]:
            row = conn.execute(
                """
                SELECT logo_storage_key
                FROM tenant_branding
                WHERE tenant_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id,),
            ).fetchone()
            old_key = row["logo_storage_key"] if row is not None else None
            if row is not None:
                conn.execute(
                    """
                    UPDATE tenant_branding
                    SET logo_storage_key = NULL,
                        updated_at = ?,
                        updated_by = ?
                    WHERE tenant_id = ?
                    """,
                    (now_iso, ctx.actor_id, ctx.tenant_id),
                )
                append_audit_event(
                    conn,
                    tenant_id=ctx.tenant_id,
                    actor_id=ctx.actor_id,
                    action="tenant.branding_updated",
                    resource_type="tenant_branding",
                    resource_id=ctx.tenant_id,
                    occurred_at=now_iso,
                    metadata={"logo_deleted": True},
                )
            return {"oldKey": old_key}

        result = self._run_write_operation(_operation)
        old_key = result.get("oldKey")
        if isinstance(old_key, str) and old_key and self.storage is not None:
            self.storage.delete(old_key)
        return {"deleted": True, "deletedAt": now_iso}

    def reset_tenant_branding(
        self, ctx: RequestContext, *, now: datetime | None = None
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, PURPOSES)
        defaults = self._branding_defaults()
        now_iso = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> dict[str, Any]:
            existing = conn.execute(
                "SELECT logo_storage_key FROM tenant_branding WHERE tenant_id = ? LIMIT 1",
                (ctx.tenant_id,),
            ).fetchone()
            old_key = existing["logo_storage_key"] if existing is not None else None
            conn.execute(
                """
                INSERT INTO tenant_branding (
                    tenant_id,
                    primary_color,
                    accent_color,
                    logo_storage_key,
                    updated_at,
                    updated_by
                ) VALUES (?, ?, ?, NULL, ?, ?)
                ON CONFLICT(tenant_id) DO UPDATE SET
                    primary_color = excluded.primary_color,
                    accent_color = excluded.accent_color,
                    logo_storage_key = NULL,
                    updated_at = excluded.updated_at,
                    updated_by = excluded.updated_by
                """,
                (
                    ctx.tenant_id,
                    defaults["primaryColor"],
                    defaults["accentColor"],
                    now_iso,
                    ctx.actor_id,
                ),
            )
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="tenant.branding_updated",
                resource_type="tenant_branding",
                resource_id=ctx.tenant_id,
                occurred_at=now_iso,
                metadata={"reset": True},
            )
            return {"oldKey": old_key}

        result = self._run_write_operation(_operation)
        old_key = result.get("oldKey")
        if isinstance(old_key, str) and old_key and self.storage is not None:
            self.storage.delete(old_key)
        return {
            "tenantId": ctx.tenant_id,
            "primaryColor": defaults["primaryColor"],
            "accentColor": defaults["accentColor"],
            "logoUrl": None,
            "updatedAt": now_iso,
            "updatedBy": ctx.actor_id,
        }

    def list_user_sessions(
        self, ctx: RequestContext, *, now: datetime | None = None
    ) -> list[dict[str, Any]]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, PURPOSES)
        now_iso = self._to_iso(self._utc_now(now))

        with self.db.connect() as conn:
            user = conn.execute(
                """
                SELECT id
                FROM users
                WHERE tenant_id = ? AND actor_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id, ctx.actor_id),
            ).fetchone()
            if user is None:
                raise ApiError(403, "forbidden_user")

            rows = conn.execute(
                """
                SELECT id, created_at, expires_at, session_label
                FROM auth_refresh_tokens
                WHERE user_id = ?
                  AND tenant_id = ?
                  AND revoked_at IS NULL
                  AND expires_at > ?
                ORDER BY created_at DESC, id DESC
                """,
                (user["id"], ctx.tenant_id, now_iso),
            ).fetchall()

        current_session_id = self._current_session_id(ctx)
        return [
            {
                "id": row["id"],
                "createdAt": row["created_at"],
                "expiresAt": row["expires_at"],
                "label": row["session_label"],
                "isCurrent": bool(current_session_id and current_session_id == row["id"]),
            }
            for row in rows
        ]

    def export_my_data(self, ctx: RequestContext) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PATIENT})
        elevated = RequestContext(
            tenant_id=ctx.tenant_id,
            actor_id=ctx.actor_id,
            role=ROLE_DPO_AUDITOR,
            purpose=PURPOSE_DSAR,
            session_id=ctx.session_id,
            auth_method=ctx.auth_method,
        )
        payload = self.dsar_export(elevated, ctx.actor_id)

        # Patient export: hide internal storage keys and show only own read events.
        sanitized_attachments: list[dict[str, Any]] = []
        for att in payload.get("attachments", []):
            item = dict(att)
            item.pop("storage_key", None)
            sanitized_attachments.append(item)

        sanitized_reads = [
            read
            for read in payload.get("messageReads", [])
            if read.get("reader_id") == ctx.actor_id
        ]

        payload["attachments"] = sanitized_attachments
        payload["messageReads"] = sanitized_reads
        return payload

    def request_my_deletion(
        self,
        ctx: RequestContext,
        *,
        confirmation: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PATIENT})
        assert_purpose(ctx, PURPOSES)
        if confirmation != "DELETE_MY_ACCOUNT":
            raise ApiError(400, "invalid_confirmation")

        now_dt = self._utc_now(now)
        now_iso = self._to_iso(now_dt)
        scheduled_iso = self._to_iso(now_dt + timedelta(days=14))

        def _operation(conn: Any) -> dict[str, Any]:
            user = conn.execute(
                """
                SELECT id, deletion_status
                FROM users
                WHERE tenant_id = ? AND actor_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id, ctx.actor_id),
            ).fetchone()
            if user is None:
                raise ApiError(403, "forbidden_user")
            if user["deletion_status"] == "PENDING_DELETION":
                raise ApiError(400, "deletion_already_requested")

            legal_hold = conn.execute(
                """
                SELECT id
                FROM conversations
                WHERE tenant_id = ? AND patient_id = ? AND legal_hold = 1
                LIMIT 1
                """,
                (ctx.tenant_id, ctx.actor_id),
            ).fetchone()
            if legal_hold is not None:
                raise ApiError(409, "active_legal_hold")

            conn.execute(
                """
                UPDATE users
                SET deletion_status = 'PENDING_DELETION',
                    deletion_requested_at = ?,
                    deletion_scheduled_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (now_iso, scheduled_iso, now_iso, user["id"]),
            )
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="user.deletion_requested",
                resource_type="user",
                resource_id=user["id"],
                occurred_at=now_iso,
                metadata={"scheduled_at": scheduled_iso},
            )
            return {
                "deletionRequestedAt": now_iso,
                "deletionScheduledAt": scheduled_iso,
                "canCancelUntil": scheduled_iso,
            }

        return self._run_write_operation(_operation)

    def cancel_my_deletion(
        self, ctx: RequestContext, *, now: datetime | None = None
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PATIENT})
        assert_purpose(ctx, PURPOSES)
        now_iso = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> dict[str, Any]:
            user = conn.execute(
                """
                SELECT id, deletion_status
                FROM users
                WHERE tenant_id = ? AND actor_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id, ctx.actor_id),
            ).fetchone()
            if user is None:
                raise ApiError(403, "forbidden_user")
            if user["deletion_status"] != "PENDING_DELETION":
                raise ApiError(400, "deletion_not_requested")

            conn.execute(
                """
                UPDATE users
                SET deletion_status = NULL,
                    deletion_requested_at = NULL,
                    deletion_scheduled_at = NULL,
                    updated_at = ?
                WHERE id = ?
                """,
                (now_iso, user["id"]),
            )
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="user.deletion_cancelled",
                resource_type="user",
                resource_id=user["id"],
                occurred_at=now_iso,
                metadata={},
            )
            return {"cancelled": True, "cancelledAt": now_iso}

        return self._run_write_operation(_operation)

    def create_ws_session(
        self,
        ctx: RequestContext,
        *,
        now: datetime | None = None,
        ttl_seconds: int | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        if ctx.purpose not in PURPOSES:
            raise ApiError(403, "forbidden_purpose")
        ticket_ttl = ttl_seconds
        if ticket_ttl is None:
            ticket_ttl = int(os.getenv("HEILKOM_WS_TICKET_TTL_SECONDS", "120"))
        if ticket_ttl < 30 or ticket_ttl > 600:
            raise ApiError(400, "invalid_ws_ticket_ttl")

        now_dt = self._utc_now(now)
        created_at = self._to_iso(now_dt)
        expires_at = self._to_iso(now_dt + timedelta(seconds=ticket_ttl))
        ticket = secrets.token_urlsafe(32)
        ticket_hash = self._hash_secret(ticket)
        ticket_id = str(uuid.uuid4())

        def _operation(conn: Any) -> None:
            conn.execute(
                """
                INSERT INTO ws_tickets (
                    id,
                    tenant_id,
                    actor_id,
                    role,
                    purpose,
                    ticket_hash,
                    created_at,
                    expires_at,
                    used_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    ticket_id,
                    ctx.tenant_id,
                    ctx.actor_id,
                    ctx.role,
                    ctx.purpose,
                    ticket_hash,
                    created_at,
                    expires_at,
                ),
            )
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="ws_ticket_created",
                resource_type="ws_ticket",
                resource_id=ticket_id,
                occurred_at=created_at,
                metadata={"expires_at": expires_at},
            )

        self._run_write_operation(_operation)

        return {
            "ticket": ticket,
            "expiresAt": expires_at,
        }

    def consume_ws_session(
        self,
        ticket: str,
        *,
        now: datetime | None = None,
    ) -> RequestContext:
        if not isinstance(ticket, str) or len(ticket) < 20:
            raise ApiError(401, "invalid_ws_ticket")

        now_iso = self._to_iso(self._utc_now(now))
        ticket_hash = self._hash_secret(ticket)

        def _operation(conn: Any) -> RequestContext:
            row = conn.execute(
                """
                UPDATE ws_tickets
                SET used_at = ?
                WHERE id = (
                    SELECT id
                    FROM ws_tickets
                    WHERE ticket_hash = ? AND used_at IS NULL AND expires_at >= ?
                    LIMIT 1
                )
                RETURNING id, tenant_id, actor_id, role, purpose, expires_at
                """,
                (now_iso, ticket_hash, now_iso),
            ).fetchone()
            if row is not None:
                return RequestContext(
                    tenant_id=row["tenant_id"],
                    actor_id=row["actor_id"],
                    role=row["role"],
                    purpose=row["purpose"],
                )

            expired_row = conn.execute(
                """
                SELECT id, expires_at
                FROM ws_tickets
                WHERE ticket_hash = ? AND used_at IS NULL
                """,
                (ticket_hash,),
            ).fetchone()
            if expired_row is None:
                raise ApiError(401, "invalid_ws_ticket")

            if expired_row["expires_at"] < now_iso:
                conn.execute(
                    "UPDATE ws_tickets SET used_at = ? WHERE id = ?",
                    (now_iso, expired_row["id"]),
                )
                raise ApiError(401, "ws_ticket_expired")
            raise ApiError(401, "invalid_ws_ticket")

        return self._run_write_operation(_operation)

    def mark_message_read(
        self,
        ctx: RequestContext,
        conversation_id: str,
        message_id: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE, PURPOSE_DSAR})
        validate_identifier(conversation_id, "conversation_id")
        validate_identifier(message_id, "message_id")

        now_iso = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> list[str]:
            conversation = conn.execute(
                """
                SELECT id, patient_id
                FROM conversations
                WHERE id = ? AND tenant_id = ?
                """,
                (conversation_id, ctx.tenant_id),
            ).fetchone()
            if conversation is None:
                raise ApiError(403, "forbidden_conversation")
            if ctx.role == ROLE_PATIENT and conversation["patient_id"] != ctx.actor_id:
                raise ApiError(403, "forbidden_patient_actor")

            message = conn.execute(
                """
                SELECT id
                FROM messages
                WHERE id = ? AND tenant_id = ? AND conversation_id = ?
                """,
                (message_id, ctx.tenant_id, conversation_id),
            ).fetchone()
            if message is None:
                raise ApiError(403, "forbidden_message")

            insert = conn.execute(
                """
                INSERT OR IGNORE INTO message_reads (
                    id,
                    tenant_id,
                    conversation_id,
                    message_id,
                    reader_id,
                    read_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    ctx.tenant_id,
                    conversation_id,
                    message_id,
                    ctx.actor_id,
                    now_iso,
                ),
            )
            if insert.rowcount == 1:
                append_audit_event(
                    conn,
                    tenant_id=ctx.tenant_id,
                    actor_id=ctx.actor_id,
                    action="message_read_marked",
                    resource_type="message",
                    resource_id=message_id,
                    occurred_at=now_iso,
                    metadata={"conversation_id": conversation_id},
                )

            rows = conn.execute(
                """
                SELECT reader_id
                FROM message_reads
                WHERE tenant_id = ? AND message_id = ?
                ORDER BY reader_id ASC
                """,
                (ctx.tenant_id, message_id),
            ).fetchall()

            state = conn.execute(
                """
                SELECT id
                FROM conversation_notification_states
                WHERE tenant_id = ? AND conversation_id = ? AND recipient_actor_id = ?
                LIMIT 1
                """,
                (ctx.tenant_id, conversation_id, ctx.actor_id),
            ).fetchone()
            if state is None:
                conn.execute(
                    """
                    INSERT INTO conversation_notification_states (
                        id,
                        tenant_id,
                        conversation_id,
                        recipient_actor_id,
                        last_seen_at,
                        first_unseen_at,
                        notification_sent_at,
                        reminder_stage,
                        last_reminder_at,
                        updated_at
                    ) VALUES (?, ?, ?, ?, ?, NULL, NULL, 0, NULL, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        ctx.tenant_id,
                        conversation_id,
                        ctx.actor_id,
                        now_iso,
                        now_iso,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE conversation_notification_states
                    SET last_seen_at = ?,
                        first_unseen_at = NULL,
                        notification_sent_at = NULL,
                        reminder_stage = 0,
                        last_reminder_at = NULL,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (now_iso, now_iso, state["id"]),
                )
            return [row["reader_id"] for row in rows]

        read_by = self._run_write_operation(_operation)

        return {
            "conversationId": conversation_id,
            "messageId": message_id,
            "readBy": read_by,
            "readAt": now_iso,
        }

    def create_invitation(
        self,
        ctx: RequestContext,
        patient_email: str,
        patient_display_name: str | None = None,
        *,
        patient_id: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
        birth_date: str | None = None,
        expires_in_days: int = 7,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE})

        try:
            email = self._normalize_email(patient_email)
        except ApiError as exc:
            if exc.message == "invalid_email":
                raise ApiError(400, "invalid_patient_email") from exc
            raise
        if patient_id is not None:
            validate_identifier(patient_id, "patient_id")

        normalized_first_name: str | None = None
        if first_name is not None:
            if not isinstance(first_name, str):
                raise ApiError(400, "invalid_first_name")
            candidate = first_name.strip()
            if not candidate:
                raise ApiError(400, "invalid_first_name")
            if len(candidate) > 80:
                raise ApiError(400, "first_name_too_long")
            normalized_first_name = candidate

        normalized_last_name: str | None = None
        if last_name is not None:
            if not isinstance(last_name, str):
                raise ApiError(400, "invalid_last_name")
            candidate = last_name.strip()
            if not candidate:
                raise ApiError(400, "invalid_last_name")
            if len(candidate) > 80:
                raise ApiError(400, "last_name_too_long")
            normalized_last_name = candidate

        normalized_birth_date: str | None = None
        if birth_date is not None:
            normalized_birth_date = self._normalize_birth_date(birth_date, now=now)

        if any(
            value is not None
            for value in (normalized_first_name, normalized_last_name, normalized_birth_date)
        ) and not all(
            value is not None
            for value in (normalized_first_name, normalized_last_name, normalized_birth_date)
        ):
            raise ApiError(400, "incomplete_patient_identity")

        display_name: str | None = None
        if patient_display_name is not None:
            if not isinstance(patient_display_name, str):
                raise ApiError(400, "invalid_patient_display_name")
            candidate = patient_display_name.strip()
            if candidate:
                if len(candidate) > 120:
                    raise ApiError(400, "patient_display_name_too_long")
                display_name = candidate
        if display_name is None and normalized_first_name and normalized_last_name:
            display_name = f"{normalized_first_name} {normalized_last_name}"

        if not isinstance(expires_in_days, int) or expires_in_days < 1 or expires_in_days > 30:
            raise ApiError(400, "invalid_expires_in_days")

        invite_id = f"inv-{uuid.uuid4().hex[:20]}"
        token = secrets.token_urlsafe(24)
        token_hash = self._hash_secret(token)
        created_at_dt = self._utc_now(now)
        created_at = self._to_iso(created_at_dt)
        expires_at = self._to_iso(created_at_dt + timedelta(days=expires_in_days))
        invite_base_url = os.getenv(
            "HEILKOM_INVITE_BASE_URL", "http://localhost:8080/register"
        ).rstrip("/")
        invite_url = f"{invite_base_url}#t={token}"

        def _operation(conn: Any) -> dict[str, Any]:
            if self._is_email_suppressed(conn, email):
                raise ApiError(400, "email_suppressed")
            existing_user = conn.execute(
                """
                SELECT tenant_id, actor_id, role
                FROM users
                WHERE email = ?
                LIMIT 1
                """,
                (email,),
            ).fetchone()
            if existing_user is not None:
                if existing_user["tenant_id"] != ctx.tenant_id:
                    raise ApiError(409, "email_already_used")
                if (
                    existing_user["actor_id"] == ctx.actor_id
                    or existing_user["role"] != ROLE_PATIENT
                ):
                    raise ApiError(409, "email_already_used")
            conn.execute(
                """
                INSERT INTO invitations (
                    id,
                    tenant_id,
                    patient_id,
                    patient_email,
                    first_name,
                    last_name,
                    birth_date,
                    patient_display_name,
                    token_hash,
                    status,
                    created_at,
                    created_by,
                    expires_at,
                    revoked_at,
                    accepted_at,
                    accepted_user_id,
                    consumed_at,
                    delivery_status,
                    delivery_error_code
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, ?, NULL)
                """,
                (
                    invite_id,
                    ctx.tenant_id,
                    patient_id,
                    email,
                    normalized_first_name,
                    normalized_last_name,
                    normalized_birth_date,
                    display_name,
                    token_hash,
                    INVITATION_OPEN,
                    created_at,
                    ctx.actor_id,
                    expires_at,
                    INVITATION_DELIVERY_PENDING,
                ),
            )
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="invitation_created",
                resource_type="invitation",
                resource_id=invite_id,
                occurred_at=created_at,
                metadata={
                    "patient_email_hash": self._hash_pii(email)[:16],
                    "expires_at": expires_at,
                    **({"patient_id": patient_id} if patient_id else {}),
                    **(
                        {
                            "patient_identity_hash": self._hash_pii(
                                f"{normalized_first_name}|{normalized_last_name}|{normalized_birth_date}"
                            )[:16]
                        }
                        if normalized_first_name and normalized_last_name and normalized_birth_date
                        else {}
                    ),
                },
            )
            return {
                "id": invite_id,
                "tenantId": ctx.tenant_id,
                "patientId": patient_id,
                "patientEmail": email,
                "firstName": normalized_first_name,
                "lastName": normalized_last_name,
                "birthDate": normalized_birth_date,
                "patientDisplayName": display_name,
                "status": INVITATION_OPEN,
                "createdAt": created_at,
                "createdBy": ctx.actor_id,
                "expiresAt": expires_at,
                "inviteToken": token,
                "inviteUrl": invite_url,
                "mailSent": False,
                "revokedAt": None,
                "deliveryStatus": INVITATION_DELIVERY_PENDING,
                "statusReason": None,
            }

        invitation = self._run_write_operation(_operation)

        try:
            self._send_invitation_mail(
                to_email=email,
                invite_url=invite_url,
                first_name=normalized_first_name,
                last_name=normalized_last_name,
            )
        except Exception as exc:
            error_code = "smtp_delivery_failed"

            def _mark_delivery_failed(conn: Any) -> None:
                conn.execute(
                    """
                    UPDATE invitations
                    SET status = ?,
                        revoked_at = ?,
                        consumed_at = ?,
                        delivery_status = ?,
                        delivery_error_code = ?
                    WHERE id = ? AND tenant_id = ?
                    """,
                    (
                        INVITATION_REVOKED,
                        created_at,
                        created_at,
                        INVITATION_DELIVERY_FAILED,
                        error_code,
                        invite_id,
                        ctx.tenant_id,
                    ),
                )
                append_audit_event(
                    conn,
                    tenant_id=ctx.tenant_id,
                    actor_id=ctx.actor_id,
                    action="invitation_mail_failed",
                    resource_type="invitation",
                    resource_id=invite_id,
                    occurred_at=created_at,
                    metadata={"error_code": error_code},
                )

            self._run_write_operation(_mark_delivery_failed)
            raise ApiError(502, "email_delivery_failed") from exc

        def _mark_delivery_sent(conn: Any) -> None:
            conn.execute(
                """
                UPDATE invitations
                SET delivery_status = ?, delivery_error_code = NULL
                WHERE id = ? AND tenant_id = ?
                """,
                (INVITATION_DELIVERY_SENT, invite_id, ctx.tenant_id),
            )
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="invitation_mail_sent",
                resource_type="invitation",
                resource_id=invite_id,
                occurred_at=created_at,
                metadata={},
            )

        self._run_write_operation(_mark_delivery_sent)
        invitation["mailSent"] = True
        invitation["deliveryStatus"] = INVITATION_DELIVERY_SENT
        return invitation

    def list_invitations(
        self,
        ctx: RequestContext,
        *,
        status: str | None = None,
        limit: int = 100,
        now: datetime | None = None,
    ) -> list[dict[str, Any]]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE})
        if status is not None and status not in INVITATION_STATUSES:
            raise ApiError(400, "invalid_status")
        if limit < 1 or limit > self._max_invitation_page_size:
            raise ApiError(400, "invalid_limit")

        now_iso = self._to_iso(self._utc_now(now))
        params: list[Any] = [now_iso, ctx.tenant_id]
        query = """
            SELECT id,
                   tenant_id,
                   patient_id,
                   patient_email,
                   first_name,
                   last_name,
                   birth_date,
                   patient_display_name,
                   effective_status,
                   created_at,
                   created_by,
                   expires_at,
                   revoked_at,
                   accepted_at,
                   accepted_user_id,
                   delivery_status,
                   delivery_error_code
            FROM (
                SELECT id,
                       tenant_id,
                       patient_id,
                       patient_email,
                       first_name,
                       last_name,
                       birth_date,
                       patient_display_name,
                       created_at,
                       created_by,
                       expires_at,
                       revoked_at,
                       accepted_at,
                       accepted_user_id,
                       delivery_status,
                       delivery_error_code,
                       CASE
                         WHEN status = 'OPEN' AND expires_at < ? THEN 'EXPIRED'
                         ELSE status
                       END AS effective_status
                FROM invitations
                WHERE tenant_id = ?
            ) inv
        """
        if status is not None:
            query += " WHERE effective_status = ?"
            params.append(status)
        query += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(limit)

        with self.db.connect() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()

        return [
            {
                "id": row["id"],
                "tenantId": row["tenant_id"],
                "patientId": row["patient_id"],
                "patientEmail": row["patient_email"],
                "firstName": row["first_name"],
                "lastName": row["last_name"],
                "birthDate": row["birth_date"],
                "patientDisplayName": row["patient_display_name"],
                "status": row["effective_status"],
                "createdAt": row["created_at"],
                "createdBy": row["created_by"],
                "expiresAt": row["expires_at"],
                "revokedAt": row["revoked_at"],
                "acceptedAt": row["accepted_at"],
                "acceptedUserId": row["accepted_user_id"],
                "deliveryStatus": row["delivery_status"],
                "statusReason": row["delivery_error_code"],
            }
            for row in rows
        ]

    def revoke_invitation(
        self,
        ctx: RequestContext,
        invitation_id: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE})
        validate_identifier(invitation_id, "invitation_id")

        now_iso = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> dict[str, Any]:
            row = conn.execute(
                """
                SELECT id,
                       tenant_id,
                       patient_id,
                       patient_email,
                       first_name,
                       last_name,
                       birth_date,
                       patient_display_name,
                       status,
                       created_at,
                       created_by,
                       expires_at,
                       revoked_at,
                       accepted_at,
                       accepted_user_id,
                       delivery_status,
                       delivery_error_code
                FROM invitations
                WHERE id = ? AND tenant_id = ?
                """,
                (invitation_id, ctx.tenant_id),
            ).fetchone()
            if row is None:
                raise ApiError(403, "forbidden_invitation")

            effective_status = row["status"]
            if row["status"] == INVITATION_OPEN and row["expires_at"] < now_iso:
                effective_status = INVITATION_EXPIRED

            if row["status"] not in {INVITATION_REVOKED, INVITATION_ACCEPTED}:
                conn.execute(
                    """
                    UPDATE invitations
                    SET status = ?, revoked_at = ?, consumed_at = COALESCE(consumed_at, ?)
                    WHERE id = ? AND tenant_id = ?
                    """,
                    (INVITATION_REVOKED, now_iso, now_iso, invitation_id, ctx.tenant_id),
                )
                append_audit_event(
                    conn,
                    tenant_id=ctx.tenant_id,
                    actor_id=ctx.actor_id,
                    action="invitation_revoked",
                    resource_type="invitation",
                    resource_id=invitation_id,
                    occurred_at=now_iso,
                    metadata={"previous_status": effective_status},
                )

            return {
                "id": row["id"],
                "tenantId": row["tenant_id"],
                "patientId": row["patient_id"],
                "patientEmail": row["patient_email"],
                "firstName": row["first_name"],
                "lastName": row["last_name"],
                "birthDate": row["birth_date"],
                "patientDisplayName": row["patient_display_name"],
                "status": INVITATION_REVOKED
                if row["status"] not in {INVITATION_REVOKED, INVITATION_ACCEPTED}
                else effective_status,
                "createdAt": row["created_at"],
                "createdBy": row["created_by"],
                "expiresAt": row["expires_at"],
                "revokedAt": now_iso
                if row["status"] not in {INVITATION_REVOKED, INVITATION_ACCEPTED}
                else row["revoked_at"],
                "acceptedAt": row["accepted_at"],
                "acceptedUserId": row["accepted_user_id"],
                "deliveryStatus": row["delivery_status"],
                "statusReason": row["delivery_error_code"],
                "idempotent": row["status"] in {INVITATION_REVOKED, INVITATION_ACCEPTED},
            }

        return self._run_write_operation(_operation)

    def issue_invitation_link(
        self,
        ctx: RequestContext,
        invitation_id: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PRACTICE_ADMIN})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE})
        validate_identifier(invitation_id, "invitation_id")

        now_iso = self._to_iso(self._utc_now(now))
        invite_base_url = os.getenv(
            "HEILKOM_INVITE_BASE_URL", "http://localhost:8080/register"
        ).rstrip("/")

        def _operation(conn: Any) -> dict[str, Any]:
            row = conn.execute(
                """
                SELECT id,
                       tenant_id,
                       status,
                       expires_at,
                       revoked_at,
                       accepted_at,
                       consumed_at
                FROM invitations
                WHERE id = ? AND tenant_id = ?
                """,
                (invitation_id, ctx.tenant_id),
            ).fetchone()
            if row is None:
                raise ApiError(403, "forbidden_invitation")

            if (
                row["status"] != INVITATION_OPEN
                or row["expires_at"] <= now_iso
                or row["revoked_at"] is not None
                or row["accepted_at"] is not None
                or row["consumed_at"] is not None
            ):
                raise ApiError(400, "invalid_status")

            token = secrets.token_urlsafe(24)
            token_hash = self._hash_secret(token)
            conn.execute(
                """
                UPDATE invitations
                SET token_hash = ?, delivery_error_code = NULL
                WHERE id = ? AND tenant_id = ?
                """,
                (token_hash, invitation_id, ctx.tenant_id),
            )
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="invitation_link_issued",
                resource_type="invitation",
                resource_id=invitation_id,
                occurred_at=now_iso,
                metadata={"expires_at": row["expires_at"]},
            )
            return {
                "invitationId": row["id"],
                "inviteUrl": f"{invite_base_url}#t={token}",
                "expiresAt": row["expires_at"],
            }

        return self._run_write_operation(_operation)

    def public_resolve_invitation(
        self,
        token: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        if not isinstance(token, str) or len(token.strip()) < 16:
            raise ApiError(400, "invalid_or_expired_invitation")
        now_iso = self._to_iso(self._utc_now(now))
        token_hash = self._hash_secret(token.strip())

        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT id,
                       tenant_id,
                       first_name,
                       last_name,
                       birth_date,
                       patient_email,
                       status,
                       expires_at,
                       revoked_at,
                       accepted_at,
                       consumed_at
                FROM invitations
                WHERE token_hash = ?
                """,
                (token_hash,),
            ).fetchone()

        if row is None:
            raise ApiError(400, "invalid_or_expired_invitation")
        if (
            row["status"] != INVITATION_OPEN
            or row["expires_at"] <= now_iso
            or row["revoked_at"] is not None
            or row["accepted_at"] is not None
            or row["consumed_at"] is not None
        ):
            raise ApiError(400, "invalid_or_expired_invitation")

        return {
            "invitationId": row["id"],
            "tenantLabel": row["tenant_id"],
            "firstName": row["first_name"],
            "lastName": row["last_name"],
            "birthDateRequired": row["birth_date"] is not None,
            "invitedEmail": row["patient_email"],
            "invitedEmailMasked": self._mask_email(row["patient_email"]),
            "expiresAt": row["expires_at"],
        }

    def public_start_invitation_registration(
        self,
        *,
        token: str,
        new_password: str,
        birth_date: str | None = None,
        email: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        if not isinstance(token, str) or len(token.strip()) < 16:
            raise ApiError(400, "invalid_or_expired_invitation")
        token_hash = self._hash_secret(token.strip())
        self._validate_new_password(new_password)
        password_hash = self._password_scrypt(new_password.strip())
        now_dt = self._utc_now(now)
        now_iso = self._to_iso(now_dt)
        refresh_ttl_days = int(os.getenv("HEILKOM_REFRESH_TOKEN_TTL_DAYS", "14"))
        refresh_expires = self._to_iso(now_dt + timedelta(days=max(1, refresh_ttl_days)))

        if email is not None and email.strip():
            raise ApiError(400, "email_change_not_allowed")

        normalized_birth_date: str | None = None
        if birth_date is not None:
            normalized_birth_date = self._normalize_birth_date(birth_date, now=now)

        def _operation(conn: Any) -> dict[str, Any]:
            invitation = conn.execute(
                """
                SELECT id,
                       tenant_id,
                       patient_id,
                       patient_email,
                       birth_date,
                       first_name,
                       last_name,
                       patient_display_name,
                       status,
                       expires_at,
                       revoked_at,
                       accepted_at,
                       consumed_at,
                       created_by
                FROM invitations
                WHERE token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if invitation is None:
                raise ApiError(400, "invalid_or_expired_invitation")
            if (
                invitation["status"] != INVITATION_OPEN
                or invitation["expires_at"] <= now_iso
                or invitation["revoked_at"] is not None
                or invitation["accepted_at"] is not None
                or invitation["consumed_at"] is not None
            ):
                raise ApiError(400, "invalid_or_expired_invitation")

            required_birth_date = invitation["birth_date"]
            if required_birth_date is not None:
                if normalized_birth_date is None or not hmac.compare_digest(
                    normalized_birth_date, str(required_birth_date)
                ):
                    raise ApiError(400, "invalid_or_expired_invitation")

            target_email = invitation["patient_email"]
            if self._is_email_suppressed(conn, target_email):
                raise ApiError(400, "email_suppressed")

            resolved_display_name = self._compose_patient_display_name(
                invitation["patient_display_name"],
                invitation["first_name"],
                invitation["last_name"],
            )
            user = conn.execute(
                """
                SELECT id, tenant_id, actor_id, display_name, first_name, last_name, role
                FROM users
                WHERE email = ?
                """,
                (target_email,),
            ).fetchone()
            effective_first_name = invitation["first_name"] or (
                user["first_name"] if user is not None else None
            )
            effective_last_name = invitation["last_name"] or (
                user["last_name"] if user is not None else None
            )
            effective_display_name = self._resolve_user_display_name(
                role=ROLE_PATIENT,
                display_name=resolved_display_name
                or (user["display_name"] if user is not None else None),
                first_name=effective_first_name,
                last_name=effective_last_name,
            )

            actor_id = invitation["patient_id"] or (
                user["actor_id"] if user is not None else f"pat-{uuid.uuid4().hex[:20]}"
            )
            validate_identifier(actor_id, "patient_actor_id")

            if user is None:
                user_id = f"user-{uuid.uuid4().hex[:24]}"
                conn.execute(
                    """
                    INSERT INTO users (
                        id,
                        tenant_id,
                        actor_id,
                        display_name,
                        first_name,
                        last_name,
                        email,
                        password_hash,
                        role,
                        purpose,
                        active,
                        created_at,
                        updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (
                        user_id,
                        invitation["tenant_id"],
                        actor_id,
                        effective_display_name,
                        effective_first_name,
                        effective_last_name,
                        target_email,
                        password_hash,
                        ROLE_PATIENT,
                        PURPOSE_TREATMENT,
                        now_iso,
                        now_iso,
                    ),
                )
            else:
                if user["tenant_id"] != invitation["tenant_id"]:
                    raise ApiError(409, "email_already_used")
                if user["role"] != ROLE_PATIENT:
                    raise ApiError(409, "email_already_used")
                user_id = user["id"]
                conn.execute(
                    """
                    UPDATE users
                    SET actor_id = ?,
                        display_name = COALESCE(?, display_name),
                        first_name = COALESCE(?, first_name),
                        last_name = COALESCE(?, last_name),
                        password_hash = ?,
                        role = ?,
                        purpose = ?,
                        active = 1,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        actor_id,
                        effective_display_name,
                        effective_first_name,
                        effective_last_name,
                        password_hash,
                        ROLE_PATIENT,
                        PURPOSE_TREATMENT,
                        now_iso,
                        user_id,
                    ),
                )

            existing_conversation = conn.execute(
                """
                SELECT id
                FROM conversations
                WHERE tenant_id = ? AND patient_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (invitation["tenant_id"], actor_id),
            ).fetchone()
            if existing_conversation is None:
                conversation_id = f"conv-{uuid.uuid4().hex[:24]}"
                conn.execute(
                    """
                    INSERT INTO conversations (
                        id,
                        tenant_id,
                        patient_id,
                        classification,
                        created_at,
                        last_message_at,
                        retention_until
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        conversation_id,
                        invitation["tenant_id"],
                        actor_id,
                        "RECORD_RELEVANT",
                        now_iso,
                        now_iso,
                        self._to_iso(self._utc_now() + timedelta(days=RECORD_RETENTION_DAYS)),
                    ),
                )
                append_audit_event(
                    conn,
                    tenant_id=invitation["tenant_id"],
                    actor_id=str(invitation["created_by"] or actor_id),
                    action="conversation_created",
                    resource_type="conversation",
                    resource_id=conversation_id,
                    occurred_at=now_iso,
                    metadata={
                        "patient_id": actor_id,
                        "source": "invitation_registration",
                        "invitation_id": invitation["id"],
                    },
                )
            else:
                conversation_id = existing_conversation["id"]

            conn.execute(
                """
                UPDATE invitations
                SET status = ?,
                    accepted_at = ?,
                    accepted_user_id = ?,
                    consumed_at = ?,
                    revoked_at = NULL
                WHERE id = ?
                """,
                (
                    INVITATION_ACCEPTED,
                    now_iso,
                    user_id,
                    now_iso,
                    invitation["id"],
                ),
            )

            append_audit_event(
                conn,
                tenant_id=invitation["tenant_id"],
                actor_id=actor_id,
                action="registration_completed",
                resource_type="invitation",
                resource_id=invitation["id"],
                occurred_at=now_iso,
                metadata={"target_email_hash": self._hash_pii(target_email)[:16]},
            )
            append_audit_event(
                conn,
                tenant_id=invitation["tenant_id"],
                actor_id=actor_id,
                action="invitation_accepted",
                resource_type="invitation",
                resource_id=invitation["id"],
                occurred_at=now_iso,
                metadata={"accepted_user_id": user_id},
            )

            refresh_token = secrets.token_urlsafe(48)
            refresh_id = f"rt-{uuid.uuid4().hex[:24]}"
            refresh_hash = self._hash_secret(refresh_token)
            conn.execute(
                """
                INSERT INTO auth_refresh_tokens (
                    id,
                    user_id,
                    tenant_id,
                    token_hash,
                    created_at,
                    expires_at,
                    revoked_at
                ) VALUES (?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    refresh_id,
                    user_id,
                    invitation["tenant_id"],
                    refresh_hash,
                    now_iso,
                    refresh_expires,
                ),
            )
            access_token = self._issue_access_token(
                tenant_id=invitation["tenant_id"],
                actor_id=actor_id,
                role=ROLE_PATIENT,
                purpose=PURPOSE_TREATMENT,
                display_name=effective_display_name,
                auth_method="local",
                session_id=refresh_id,
                now=now_dt,
            )

            return {
                "accessToken": access_token,
                "refreshToken": refresh_token,
                "conversationId": conversation_id,
            }

        return self._run_write_operation(_operation)

    def ingest_email_suppressions(
        self,
        events: list[dict[str, Any]],
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        if not isinstance(events, list) or not events:
            raise ApiError(400, "invalid_events")
        allowed_reasons = {"bounce", "complaint", "manual"}
        now_iso = self._to_iso(self._utc_now(now))

        normalized: list[tuple[str, str, str | None]] = []
        for item in events:
            if not isinstance(item, dict):
                raise ApiError(400, "invalid_events")
            email = self._normalize_email(str(item.get("email", "")))
            reason = str(item.get("reason", "")).strip().lower()
            provider_message_id = item.get("providerMessageId")
            if reason not in allowed_reasons:
                raise ApiError(400, "invalid_reason")
            normalized.append(
                (
                    self._hash_pii(email),
                    reason,
                    str(provider_message_id) if provider_message_id else None,
                )
            )

        def _operation(conn: Any) -> int:
            for email_hash, reason, provider_message_id in normalized:
                suppression_id = f"sup-{uuid.uuid4().hex[:24]}"
                conn.execute(
                    """
                    INSERT OR IGNORE INTO email_suppressions (
                        id,
                        email_hash,
                        reason,
                        provider_message_id,
                        created_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        suppression_id,
                        email_hash,
                        reason,
                        provider_message_id,
                        now_iso,
                    ),
                )
                conn.execute(
                    """
                    UPDATE email_suppressions
                    SET reason = ?,
                        provider_message_id = COALESCE(?, provider_message_id)
                    WHERE email_hash = ?
                    """,
                    (reason, provider_message_id, email_hash),
                )
            return len(normalized)

        processed = self._run_write_operation(_operation)
        return {"processed": processed}

    def run_notification_reminder_job(self, *, now: datetime | None = None) -> dict[str, Any]:
        now_dt = self._utc_now(now)
        now_iso = self._to_iso(now_dt)
        first_days, second_days, third_days = self._notification_reminder_steps()

        def _operation(conn: Any) -> list[dict[str, Any]]:
            rows = conn.execute(
                """
                SELECT s.id,
                       s.tenant_id,
                       s.conversation_id,
                       s.recipient_actor_id,
                       s.notification_sent_at,
                       s.reminder_stage,
                       s.last_reminder_at,
                       c.patient_id
                FROM conversation_notification_states AS s
                JOIN conversations AS c
                  ON c.tenant_id = s.tenant_id
                 AND c.id = s.conversation_id
                WHERE s.notification_sent_at IS NOT NULL
                  AND s.reminder_stage < 3
                """
            ).fetchall()

            due: list[dict[str, Any]] = []
            for row in rows:
                base_value = row["notification_sent_at"]
                delay_days = first_days
                next_stage = 1
                if int(row["reminder_stage"] or 0) == 1:
                    base_value = row["last_reminder_at"] or row["notification_sent_at"]
                    delay_days = second_days
                    next_stage = 2
                elif int(row["reminder_stage"] or 0) == 2:
                    base_value = row["last_reminder_at"] or row["notification_sent_at"]
                    delay_days = third_days
                    next_stage = 3

                if not base_value:
                    continue
                due_at = self._from_iso(base_value) + timedelta(days=delay_days)
                if due_at > now_dt:
                    continue

                recipient_email = self._lookup_user_email_by_actor_id(
                    conn,
                    tenant_id=row["tenant_id"],
                    actor_id=row["recipient_actor_id"],
                )
                if not recipient_email or self._is_email_suppressed(conn, recipient_email):
                    conn.execute(
                        """
                        UPDATE conversation_notification_states
                        SET reminder_stage = 3,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (now_iso, row["id"]),
                    )
                    continue

                counterpart_name = self._lookup_conversation_counterpart_display_name(
                    conn,
                    tenant_id=row["tenant_id"],
                    conversation_id=row["conversation_id"],
                    patient_actor_id=row["patient_id"],
                )
                if row["recipient_actor_id"] == row["patient_id"]:
                    counterpart_name = self._lookup_conversation_counterpart_display_name(
                        conn,
                        tenant_id=row["tenant_id"],
                        conversation_id=row["conversation_id"],
                        patient_actor_id=row["patient_id"],
                    )
                else:
                    counterpart_name = self._lookup_patient_display_name(
                        conn,
                        tenant_id=row["tenant_id"],
                        patient_id=row["patient_id"],
                    )

                due.append(
                    {
                        "stateId": row["id"],
                        "email": recipient_email,
                        "conversationId": row["conversation_id"],
                        "counterpartName": counterpart_name or "",
                        "reminderNumber": next_stage,
                    }
                )

            return due

        due = self._run_write_operation(_operation)
        sent = 0
        for item in due:
            try:
                self._send_unread_message_reminder(
                    to_email=item["email"],
                    app_url=self._build_conversation_app_url(item["conversationId"]),
                    reminder_number=int(item["reminderNumber"]),
                    counterpart_name=item.get("counterpartName") or None,
                )
                self._run_write_operation(
                    lambda conn, state_id=item["stateId"], reminder_number=int(item["reminderNumber"]), now_iso=now_iso: (
                        conn.execute(
                            """
                        UPDATE conversation_notification_states
                        SET reminder_stage = ?,
                            last_reminder_at = ?,
                            updated_at = ?
                        WHERE id = ?
                        """,
                            (reminder_number, now_iso, now_iso, state_id),
                        )
                    )
                )
                sent += 1
            except Exception:
                continue

        return {"sent": sent, "executedAt": now_iso}

    def run_retention_job(
        self,
        *,
        now: datetime | None = None,
        ctx: RequestContext | None = None,
        tenant_id: str | None = None,
    ) -> dict[str, Any]:
        scope_tenant_id = tenant_id
        actor_id = "system:retention_worker"
        if ctx is not None:
            validate_context(ctx)
            assert_role(ctx, {ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
            assert_purpose(ctx, {PURPOSE_COMPLIANCE})
            if scope_tenant_id is not None and scope_tenant_id != ctx.tenant_id:
                raise ApiError(403, "forbidden_tenant_scope")
            scope_tenant_id = ctx.tenant_id
            actor_id = ctx.actor_id
        elif scope_tenant_id is not None:
            validate_identifier(scope_tenant_id, "tenant_id")

        now_dt = self._utc_now(now)
        now_iso = self._to_iso(now_dt)

        def _operation(conn: Any) -> tuple[int, int, int, list[str]]:
            deleted_conversations = 0
            deleted_records = 0
            deleted_users = 0
            deleted_storage_keys: list[str] = []

            # Best-effort cleanup to avoid unbounded ws_tickets growth.
            ws_query = "DELETE FROM ws_tickets WHERE (used_at IS NOT NULL OR expires_at <= ?)"
            ws_params: list[str] = [now_iso]
            if scope_tenant_id is not None:
                ws_query += " AND tenant_id = ?"
                ws_params.append(scope_tenant_id)
            conn.execute(ws_query, tuple(ws_params))

            if ctx is not None:
                append_audit_event(
                    conn,
                    tenant_id=ctx.tenant_id,
                    actor_id=ctx.actor_id,
                    action="retention_job_triggered",
                    resource_type="retention_job",
                    resource_id=scope_tenant_id,
                    occurred_at=now_iso,
                    metadata={"scope_tenant_id": scope_tenant_id},
                )

            deletion_query = """
                SELECT id,
                       tenant_id,
                       actor_id,
                       email,
                       avatar_storage_key
                FROM users
                WHERE deletion_status = 'PENDING_DELETION'
                  AND deletion_scheduled_at IS NOT NULL
                  AND deletion_scheduled_at <= ?
            """
            deletion_params: list[str] = [now_iso]
            if scope_tenant_id is not None:
                deletion_query += " AND tenant_id = ?"
                deletion_params.append(scope_tenant_id)
            deletion_rows = conn.execute(deletion_query, tuple(deletion_params)).fetchall()

            for user_row in deletion_rows:
                legal_hold_row = conn.execute(
                    """
                    SELECT id
                    FROM conversations
                    WHERE tenant_id = ? AND patient_id = ? AND legal_hold = 1
                    LIMIT 1
                    """,
                    (user_row["tenant_id"], user_row["actor_id"]),
                ).fetchone()
                if legal_hold_row is not None:
                    append_audit_event(
                        conn,
                        tenant_id=user_row["tenant_id"],
                        actor_id=actor_id,
                        action="user.deletion_blocked_by_legal_hold",
                        resource_type="user",
                        resource_id=user_row["id"],
                        occurred_at=now_iso,
                        metadata={"conversation_id": legal_hold_row["id"]},
                    )
                    continue

                user_attachment_rows = conn.execute(
                    """
                    SELECT a.storage_key
                    FROM attachments AS a
                    JOIN conversations AS c
                      ON c.id = a.conversation_id
                     AND c.tenant_id = a.tenant_id
                    WHERE c.tenant_id = ?
                      AND c.patient_id = ?
                    """,
                    (user_row["tenant_id"], user_row["actor_id"]),
                ).fetchall()
                deleted_storage_keys.extend([row["storage_key"] for row in user_attachment_rows])

                conn.execute(
                    """
                    DELETE FROM record_entries
                    WHERE tenant_id = ? AND patient_id = ?
                    """,
                    (user_row["tenant_id"], user_row["actor_id"]),
                )
                conn.execute(
                    """
                    DELETE FROM conversations
                    WHERE tenant_id = ? AND patient_id = ?
                    """,
                    (user_row["tenant_id"], user_row["actor_id"]),
                )

                conn.execute(
                    """
                    UPDATE auth_refresh_tokens
                    SET revoked_at = COALESCE(revoked_at, ?)
                    WHERE tenant_id = ? AND user_id = ?
                    """,
                    (now_iso, user_row["tenant_id"], user_row["id"]),
                )
                conn.execute(
                    """
                    DELETE FROM auth_otp_codes
                    WHERE tenant_id = ? AND user_id = ?
                    """,
                    (user_row["tenant_id"], user_row["id"]),
                )
                conn.execute(
                    """
                    DELETE FROM registration_challenges
                    WHERE tenant_id = ?
                      AND LOWER(target_email) = LOWER(?)
                    """,
                    (user_row["tenant_id"], user_row["email"]),
                )

                anonymized_email = f"deleted+{user_row['id']}@example.invalid"
                anonymized_display_name = "Gelöschter Benutzer"
                replacement_password_hash = self._password_scrypt(secrets.token_urlsafe(48))
                old_avatar_key = user_row["avatar_storage_key"]
                if old_avatar_key:
                    deleted_storage_keys.append(old_avatar_key)

                conn.execute(
                    """
                    UPDATE invitations
                    SET patient_email = ?,
                        patient_id = NULL,
                        first_name = NULL,
                        last_name = NULL,
                        birth_date = NULL,
                        patient_display_name = NULL
                    WHERE tenant_id = ?
                      AND (
                        patient_id = ?
                        OR accepted_user_id = ?
                        OR LOWER(patient_email) = LOWER(?)
                      )
                    """,
                    (
                        anonymized_email,
                        user_row["tenant_id"],
                        user_row["actor_id"],
                        user_row["id"],
                        user_row["email"],
                    ),
                )
                conn.execute(
                    """
                    UPDATE users
                    SET email = ?,
                        display_name = ?,
                        first_name = NULL,
                        last_name = NULL,
                        avatar_storage_key = NULL,
                        password_hash = ?,
                        active = 0,
                        deletion_status = 'DELETED',
                        deletion_scheduled_at = NULL,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        anonymized_email,
                        anonymized_display_name,
                        replacement_password_hash,
                        now_iso,
                        user_row["id"],
                    ),
                )

                append_audit_event(
                    conn,
                    tenant_id=user_row["tenant_id"],
                    actor_id=actor_id,
                    action="user.deletion_executed",
                    resource_type="user",
                    resource_id=user_row["id"],
                    occurred_at=now_iso,
                    metadata={},
                )
                deleted_users += 1

            conversation_query = """
                SELECT id, tenant_id
                FROM conversations
                WHERE legal_hold = 0
                  AND retention_until IS NOT NULL
                  AND retention_until <= ?
            """
            conversation_params: list[str] = [now_iso]
            if scope_tenant_id is not None:
                conversation_query += " AND tenant_id = ?"
                conversation_params.append(scope_tenant_id)
            conversation_rows = conn.execute(
                conversation_query,
                tuple(conversation_params),
            ).fetchall()

            for row in conversation_rows:
                attachment_rows = conn.execute(
                    """
                    SELECT storage_key
                    FROM attachments
                    WHERE tenant_id = ? AND conversation_id = ?
                    """,
                    (row["tenant_id"], row["id"]),
                ).fetchall()
                deleted_storage_keys.extend(
                    [attachment["storage_key"] for attachment in attachment_rows]
                )
                conn.execute(
                    "DELETE FROM conversations WHERE id = ? AND tenant_id = ?",
                    (row["id"], row["tenant_id"]),
                )
                append_audit_event(
                    conn,
                    tenant_id=row["tenant_id"],
                    actor_id=actor_id,
                    action="conversation_deleted_by_retention",
                    resource_type="conversation",
                    resource_id=row["id"],
                    occurred_at=now_iso,
                    metadata={},
                )
                deleted_conversations += 1

            record_query = """
                SELECT r.id, r.tenant_id
                FROM record_entries AS r
                LEFT JOIN conversations AS c
                  ON c.id = r.source_conversation_id
                 AND c.tenant_id = r.tenant_id
                WHERE r.retention_until <= ?
                  AND COALESCE(c.legal_hold, 0) = 0
            """
            record_params: list[str] = [now_iso]
            if scope_tenant_id is not None:
                record_query += " AND r.tenant_id = ?"
                record_params.append(scope_tenant_id)
            record_rows = conn.execute(
                record_query,
                tuple(record_params),
            ).fetchall()

            for row in record_rows:
                conn.execute(
                    "DELETE FROM record_entries WHERE id = ? AND tenant_id = ?",
                    (row["id"], row["tenant_id"]),
                )
                append_audit_event(
                    conn,
                    tenant_id=row["tenant_id"],
                    actor_id=actor_id,
                    action="record_deleted_by_retention",
                    resource_type="record_entry",
                    resource_id=row["id"],
                    occurred_at=now_iso,
                    metadata={},
                )
                deleted_records += 1

            return deleted_conversations, deleted_records, deleted_users, deleted_storage_keys

        deleted_conversations, deleted_records, deleted_users, deleted_storage_keys = (
            self._run_write_operation(_operation)
        )
        self._delete_storage_keys(deleted_storage_keys)

        return {
            "deletedConversations": deleted_conversations,
            "deletedRecordEntries": deleted_records,
            "deletedUsers": deleted_users,
            "executedAt": now_iso,
            "scopeTenantId": scope_tenant_id,
        }

    def dsar_export(
        self,
        ctx: RequestContext,
        patient_id: str,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, {PURPOSE_COMPLIANCE, PURPOSE_DSAR})
        validate_identifier(patient_id, "patient_id")

        def _operation(conn: Any) -> dict[str, list[Any]]:
            conversations = conn.execute(
                """
                SELECT id,
                       tenant_id,
                       patient_id,
                       classification,
                       classification_reason,
                       classified_at,
                       classified_by,
                       retention_until,
                       legal_hold,
                       legal_hold_reason,
                       legal_hold_set_by,
                       created_at,
                       last_message_at
                FROM conversations
                WHERE tenant_id = ? AND patient_id = ?
                ORDER BY created_at ASC, id ASC
                """,
                (ctx.tenant_id, patient_id),
            ).fetchall()

            messages = conn.execute(
                """
                SELECT m.id,
                       m.conversation_id,
                       m.sender_id,
                       m.body,
                       m.created_at,
                       m.promoted_to_record
                FROM messages AS m
                JOIN conversations AS c ON c.id = m.conversation_id
                WHERE c.tenant_id = ? AND c.patient_id = ?
                ORDER BY m.created_at ASC, m.id ASC
                """,
                (ctx.tenant_id, patient_id),
            ).fetchall()

            attachments = conn.execute(
                """
                SELECT a.id,
                       a.message_id,
                       a.conversation_id,
                       a.tenant_id,
                       a.storage_key,
                       a.filename,
                       a.mime_type,
                       a.size_bytes,
                       a.sha256,
                       a.encrypted,
                       a.encrypted_metadata,
                       a.created_at
                FROM attachments AS a
                JOIN conversations AS c ON c.id = a.conversation_id
                WHERE c.tenant_id = ? AND c.patient_id = ?
                ORDER BY a.created_at ASC, a.id ASC
                """,
                (ctx.tenant_id, patient_id),
            ).fetchall()

            message_reads = conn.execute(
                """
                SELECT mr.id,
                       mr.tenant_id,
                       mr.conversation_id,
                       mr.message_id,
                       mr.reader_id,
                       mr.read_at
                FROM message_reads AS mr
                JOIN conversations AS c ON c.id = mr.conversation_id
                WHERE c.tenant_id = ? AND c.patient_id = ?
                ORDER BY mr.read_at ASC, mr.id ASC
                """,
                (ctx.tenant_id, patient_id),
            ).fetchall()

            records = conn.execute(
                """
                SELECT id,
                       source_message_id,
                       source_conversation_id,
                       created_at,
                       retention_until,
                       content_snapshot
                FROM record_entries
                WHERE tenant_id = ? AND patient_id = ?
                ORDER BY created_at ASC, id ASC
                """,
                (ctx.tenant_id, patient_id),
            ).fetchall()

            invitations = conn.execute(
                """
                SELECT id,
                       tenant_id,
                       patient_id,
                       patient_email,
                       first_name,
                       last_name,
                       birth_date,
                       patient_display_name,
                       status,
                       created_at,
                       created_by,
                       expires_at,
                       revoked_at,
                       accepted_at,
                       accepted_user_id,
                       delivery_status,
                       delivery_error_code
                FROM invitations
                WHERE tenant_id = ? AND patient_id = ?
                ORDER BY created_at ASC, id ASC
                """,
                (ctx.tenant_id, patient_id),
            ).fetchall()

            occurred_at = self._to_iso(self._utc_now())
            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="dsar_export_generated",
                resource_type="patient",
                resource_id=patient_id,
                occurred_at=occurred_at,
                metadata={
                    "conversation_count": len(conversations),
                    "message_count": len(messages),
                    "attachment_count": len(attachments),
                    "message_read_count": len(message_reads),
                    "record_count": len(records),
                    "invitation_count": len(invitations),
                },
            )

            conversation_ids = [row["id"] for row in conversations]
            message_ids = [row["id"] for row in messages]
            record_ids = [row["id"] for row in records]
            invitation_ids = [row["id"] for row in invitations]

            def _fetch_audit_events(resource_type: str, ids: list[str]) -> list[Any]:
                if not ids:
                    return []
                rows: list[Any] = []
                chunk_size = 500  # avoid SQLite parameter limits
                for offset in range(0, len(ids), chunk_size):
                    chunk = ids[offset : offset + chunk_size]
                    placeholders = ", ".join(["?"] * len(chunk))
                    query = f"""
                        SELECT seq,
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
                        FROM audit_events
                        WHERE tenant_id = ?
                          AND resource_type = ?
                          AND resource_id IN ({placeholders})
                        ORDER BY seq ASC
                    """
                    rows.extend(
                        conn.execute(
                            query, tuple([ctx.tenant_id, resource_type, *chunk])
                        ).fetchall()
                    )
                return rows

            audit_rows: list[Any] = []
            audit_rows.extend(
                conn.execute(
                    """
                    SELECT seq,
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
                    FROM audit_events
                    WHERE tenant_id = ? AND resource_type = 'patient' AND resource_id = ?
                    ORDER BY seq ASC
                    """,
                    (ctx.tenant_id, patient_id),
                ).fetchall()
            )
            audit_rows.extend(_fetch_audit_events("conversation", conversation_ids))
            audit_rows.extend(_fetch_audit_events("message", message_ids))
            audit_rows.extend(_fetch_audit_events("record_entry", record_ids))
            audit_rows.extend(_fetch_audit_events("invitation", invitation_ids))

            # Deduplicate and return in seq order.
            by_seq: dict[int, Any] = {}
            for row in audit_rows:
                seq = row["seq"] if isinstance(row, dict) else row["seq"]
                by_seq[int(seq)] = row
            ordered_audit = [by_seq[key] for key in sorted(by_seq.keys())]

            return {
                "conversations": list(conversations),
                "messages": list(messages),
                "attachments": list(attachments),
                "messageReads": list(message_reads),
                "records": list(records),
                "invitations": list(invitations),
                "auditEvents": ordered_audit,
            }

        payload = self._run_write_operation(_operation)

        def _audit_row_to_dict(row: Any) -> dict[str, Any]:
            item = self._row_to_dict(row)
            try:
                item["metadata"] = json.loads(item.get("metadata_json") or "{}")
            except Exception:
                item["metadata"] = {}
            return item

        with self.db.connect() as conn:
            exported_messages = []
            for row in payload["messages"]:
                item = self._row_to_dict(row)
                item["body"] = self._decrypt_message_body_for_server(
                    conn,
                    ctx.tenant_id,
                    item["conversation_id"],
                    item["body"],
                )
                exported_messages.append(item)

            exported_records = []
            for row in payload["records"]:
                item = self._row_to_dict(row)
                item["content_snapshot"] = self._decrypt_message_body_for_server(
                    conn,
                    ctx.tenant_id,
                    item["source_conversation_id"],
                    item["content_snapshot"],
                )
                exported_records.append(item)

        return {
            "tenantId": ctx.tenant_id,
            "patientId": patient_id,
            "conversations": [self._row_to_dict(row) for row in payload["conversations"]],
            "messages": exported_messages,
            "attachments": [self._row_to_dict(row) for row in payload["attachments"]],
            "messageReads": [self._row_to_dict(row) for row in payload["messageReads"]],
            "records": exported_records,
            "invitations": [self._row_to_dict(row) for row in payload["invitations"]],
            "auditEvents": [_audit_row_to_dict(row) for row in payload["auditEvents"]],
        }

    def verify_audit_chain(self, tenant_id: str) -> bool:
        validate_identifier(tenant_id, "tenant_id")
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_events WHERE tenant_id = ? ORDER BY seq ASC",
                (tenant_id,),
            ).fetchall()
        return verify_audit_chain(rows)

    def get_conversation(self, tenant_id: str, conversation_id: str) -> dict[str, Any] | None:
        validate_identifier(tenant_id, "tenant_id")
        validate_identifier(conversation_id, "conversation_id")
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM conversations WHERE tenant_id = ? AND id = ?",
                (tenant_id, conversation_id),
            ).fetchone()
            if row is None:
                return None
            return self._row_to_dict(row)

    def get_message(self, tenant_id: str, message_id: str) -> dict[str, Any] | None:
        validate_identifier(tenant_id, "tenant_id")
        validate_identifier(message_id, "message_id")
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM messages WHERE tenant_id = ? AND id = ?",
                (tenant_id, message_id),
            ).fetchone()
            if row is None:
                return None
            return self._row_to_dict(row)

    def get_record_by_message(self, tenant_id: str, message_id: str) -> dict[str, Any] | None:
        validate_identifier(tenant_id, "tenant_id")
        validate_identifier(message_id, "message_id")
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT *
                FROM record_entries
                WHERE tenant_id = ? AND source_message_id = ?
                """,
                (tenant_id, message_id),
            ).fetchone()
            if row is None:
                return None
            return self._row_to_dict(row)

    def count_attachments_for_conversation(self, tenant_id: str, conversation_id: str) -> int:
        validate_identifier(tenant_id, "tenant_id")
        validate_identifier(conversation_id, "conversation_id")
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total
                FROM attachments
                WHERE tenant_id = ? AND conversation_id = ?
                """,
                (tenant_id, conversation_id),
            ).fetchone()
            return int(row["total"])

    def list_audit_events(self, tenant_id: str, action: str | None = None) -> list[dict[str, Any]]:
        validate_identifier(tenant_id, "tenant_id")
        with self.db.connect() as conn:
            if action:
                rows = conn.execute(
                    """
                    SELECT * FROM audit_events
                    WHERE tenant_id = ? AND action = ?
                    ORDER BY seq ASC
                    """,
                    (tenant_id, action),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM audit_events WHERE tenant_id = ? ORDER BY seq ASC",
                    (tenant_id,),
                ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    @staticmethod
    def _close_open_retention_tasks(conn: Any, tenant_id: str, conversation_id: str) -> None:
        conn.execute(
            """
            UPDATE retention_tasks
            SET status = 'CLOSED'
            WHERE tenant_id = ? AND conversation_id = ? AND status = 'OPEN'
            """,
            (tenant_id, conversation_id),
        )

    @staticmethod
    def _encode_cursor(created_at: str, row_id: str) -> str:
        raw = f"{created_at}|{row_id}".encode("utf-8")
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    def _parse_cursor(self, cursor: str) -> tuple[str, str]:
        if not isinstance(cursor, str) or not cursor:
            raise ApiError(400, "invalid_cursor")
        try:
            padded = cursor + ("=" * (-len(cursor) % 4))
            decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
            raise ApiError(400, "invalid_cursor") from exc
        parts = decoded.split("|", maxsplit=1)
        if len(parts) != 2:
            raise ApiError(400, "invalid_cursor")
        created_at, row_id = parts
        if not created_at or not row_id:
            raise ApiError(400, "invalid_cursor")
        try:
            self._from_iso(created_at)
        except ValueError as exc:
            raise ApiError(400, "invalid_cursor") from exc
        validate_identifier(row_id, "cursor_id")
        return created_at, row_id

    def log_security_event(
        self,
        ctx: RequestContext,
        event_type: str,
        severity: str = "LOW",
        resource_type: str | None = None,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        now: datetime | None = None,
    ) -> str:
        validate_context(ctx)
        now_dt = now or self._utc_now()
        now_iso = self._to_iso(now_dt)
        event_id = secrets.token_urlsafe(16)

        def _operation(conn: Any) -> str:
            conn.execute(
                """
                INSERT INTO security_events (
                    id, tenant_id, event_type, severity, actor_id,
                    ip_address, user_agent, resource_type, resource_id,
                    details_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    ctx.tenant_id,
                    event_type,
                    severity,
                    ctx.actor_id,
                    ip_address,
                    user_agent,
                    resource_type,
                    resource_id,
                    json.dumps(details or {}),
                    now_iso,
                ),
            )
            return event_id

        return self._run_write_operation(_operation)

    def list_security_events(
        self,
        ctx: RequestContext,
        event_type: str | None = None,
        severity: str | None = None,
        limit: int = 50,
        cursor: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        query_params: list[Any] = [ctx.tenant_id]
        where_clauses: list[str] = ["tenant_id = ?"]

        if event_type:
            where_clauses.append("event_type = ?")
            query_params.append(event_type)
        if severity:
            where_clauses.append("severity = ?")
            query_params.append(severity)

        if cursor:
            created_at, row_id = self._parse_cursor(cursor)
            where_clauses.append("(created_at, id) < (?, ?)")
            query_params.extend([created_at, row_id])

        where_clause = " AND ".join(where_clauses)
        query = f"""
            SELECT * FROM security_events
            WHERE {where_clause}
            ORDER BY created_at DESC, id DESC
            LIMIT ?
        """
        query_params.append(str(limit + 1))

        with self.db.connect() as conn:
            rows = conn.execute(query, query_params).fetchall()

        items = [self._row_to_dict(row) for row in rows[:limit]]
        next_cursor = None
        if len(rows) > limit:
            last = items[-1] if items else None
            if last:
                next_cursor = self._encode_cursor(last["created_at"], last["id"])

        return {"items": items, "nextCursor": next_cursor}

    def create_breach_incident(
        self,
        ctx: RequestContext,
        title: str,
        description: str,
        severity: str,
        affected_data_categories: list[str],
        affected_patients_count: int,
        details: dict[str, Any] | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        now_dt = now or self._utc_now()
        now_iso = self._to_iso(now_dt)
        incident_id = secrets.token_urlsafe(16)

        notification_due = now_dt + timedelta(hours=72)

        def _operation(conn: Any) -> dict[str, Any]:
            conn.execute(
                """
                INSERT INTO breach_incidents (
                    id, tenant_id, title, description, severity, status,
                    affected_data_categories_json, affected_patients_count,
                    detected_at, notification_due_at, details_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'DETECTED', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    incident_id,
                    ctx.tenant_id,
                    title,
                    description,
                    severity,
                    json.dumps(affected_data_categories),
                    affected_patients_count,
                    now_iso,
                    self._to_iso(notification_due),
                    json.dumps(details or {}),
                    now_iso,
                    now_iso,
                ),
            )
            return {
                "id": incident_id,
                "tenantId": ctx.tenant_id,
                "title": title,
                "status": "DETECTED",
                "detectedAt": now_iso,
                "notificationDueAt": self._to_iso(notification_due),
            }

        return self._run_write_operation(_operation)

    def list_breach_incidents(
        self,
        ctx: RequestContext,
        status: str | None = None,
        limit: int = 50,
        cursor: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        query_params: list[Any] = [ctx.tenant_id]
        where_clauses: list[str] = ["tenant_id = ?"]

        if status:
            where_clauses.append("status = ?")
            query_params.append(status)

        if cursor:
            created_at, row_id = self._parse_cursor(cursor)
            where_clauses.append("(created_at, id) < (?, ?)")
            query_params.extend([created_at, row_id])

        where_clause = " AND ".join(where_clauses)
        query = f"""
            SELECT * FROM breach_incidents
            WHERE {where_clause}
            ORDER BY created_at DESC, id DESC
            LIMIT ?
        """
        query_params.append(str(limit + 1))

        with self.db.connect() as conn:
            rows = conn.execute(query, query_params).fetchall()

        items = []
        for row in rows[:limit]:
            item = self._row_to_dict(row)
            item["affectedDataCategories"] = json.loads(
                item.get("affected_data_categories_json", "[]")
            )
            del item["affected_data_categories_json"]
            items.append(item)

        next_cursor = None
        if len(rows) > limit:
            last = items[-1] if items else None
            if last:
                next_cursor = self._encode_cursor(last["created_at"], last["id"])

        return {"items": items, "nextCursor": next_cursor}

    def update_breach_incident(
        self,
        ctx: RequestContext,
        incident_id: str,
        status: str | None = None,
        notified_at: datetime | None = None,
        resolved_at: datetime | None = None,
        details: dict[str, Any] | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        validate_identifier(incident_id, "incident_id")
        now_dt = now or self._utc_now()
        now_iso = self._to_iso(now_dt)

        def _operation(conn: Any) -> dict[str, Any]:
            row = conn.execute(
                "SELECT * FROM breach_incidents WHERE tenant_id = ? AND id = ?",
                (ctx.tenant_id, incident_id),
            ).fetchone()
            if row is None:
                raise ApiError(404, "incident_not_found")

            updates: list[str] = []
            params: list[Any] = []

            if status:
                updates.append("status = ?")
                params.append(status)
            if notified_at:
                updates.append("notified_at = ?")
                params.append(self._to_iso(notified_at))
            if resolved_at:
                updates.append("resolved_at = ?")
                params.append(self._to_iso(resolved_at))
            if details:
                updates.append("details_json = ?")
                params.append(json.dumps(details))

            if not updates:
                return self._row_to_dict(row)

            updates.append("updated_at = ?")
            params.append(now_iso)
            params.extend([ctx.tenant_id, incident_id])

            set_clause = ", ".join(updates)
            conn.execute(
                f"UPDATE breach_incidents SET {set_clause} WHERE tenant_id = ? AND id = ?",
                params,
            )

            updated_row = conn.execute(
                "SELECT * FROM breach_incidents WHERE tenant_id = ? AND id = ?",
                (ctx.tenant_id, incident_id),
            ).fetchone()
            return self._row_to_dict(updated_row)

        return self._run_write_operation(_operation)

    def get_or_create_user_encryption_key(
        self,
        ctx: RequestContext,
        public_key_pem: str,
        encrypted_private_key: str | None = None,
        salt: str | None = None,
        key_id: str | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        now_dt = self._utc_now()
        now_iso = self._to_iso(now_dt)
        lookup_key_id = key_id
        if lookup_key_id is not None:
            validate_identifier(lookup_key_id, "key_id")

        def _operation(conn: Any) -> dict[str, Any]:
            if lookup_key_id is None:
                existing = conn.execute(
                    """
                    SELECT *
                    FROM user_encryption_keys
                    WHERE tenant_id = ? AND actor_id = ? AND is_active = 1
                    ORDER BY created_at DESC, id DESC
                    LIMIT 1
                    """,
                    (ctx.tenant_id, ctx.actor_id),
                ).fetchone()
            else:
                existing = conn.execute(
                    """
                    SELECT *
                    FROM user_encryption_keys
                    WHERE tenant_id = ? AND actor_id = ? AND key_id = ? AND is_active = 1
                    LIMIT 1
                    """,
                    (ctx.tenant_id, ctx.actor_id, lookup_key_id),
                ).fetchone()

            if existing:
                row_dict = self._row_to_dict(existing)
                return {
                    "keyId": row_dict["key_id"],
                    "publicKeyPem": row_dict["public_key_pem"],
                    "hasPrivateKey": row_dict["encrypted_private_key"] is not None,
                    "createdAt": row_dict["created_at"],
                }

            next_key_id = lookup_key_id or f"key_{secrets.token_hex(16)}"

            conn.execute(
                """INSERT INTO user_encryption_keys
                   (id, tenant_id, actor_id, public_key_pem, encrypted_private_key, salt, key_id, is_active, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                (
                    f"uek_{secrets.token_hex(16)}",
                    ctx.tenant_id,
                    ctx.actor_id,
                    public_key_pem,
                    encrypted_private_key,
                    salt,
                    next_key_id,
                    now_iso,
                    now_iso,
                ),
            )

            return {
                "keyId": next_key_id,
                "publicKeyPem": public_key_pem,
                "hasPrivateKey": encrypted_private_key is not None,
                "createdAt": now_iso,
            }

        return self._run_write_operation(_operation)

    def list_my_encryption_keys(self, ctx: RequestContext) -> list[dict[str, Any]]:
        validate_context(ctx)

        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT key_id, public_key_pem, created_at
                FROM user_encryption_keys
                WHERE tenant_id = ? AND actor_id = ? AND is_active = 1
                ORDER BY created_at DESC, id DESC
                """,
                (ctx.tenant_id, ctx.actor_id),
            ).fetchall()

        return [
            {
                "keyId": row["key_id"],
                "publicKeyPem": row["public_key_pem"],
                "createdAt": row["created_at"],
            }
            for row in rows
        ]

    def get_user_public_key(self, ctx: RequestContext, actor_id: str) -> dict[str, Any] | None:
        validate_context(ctx)
        validate_identifier(actor_id, "actor_id")

        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT public_key_pem, key_id, created_at FROM user_encryption_keys WHERE tenant_id = ? AND actor_id = ? AND is_active = 1",
                (ctx.tenant_id, actor_id),
            ).fetchone()

            if not row:
                return None

            return {
                "actorId": actor_id,
                "publicKeyPem": row["public_key_pem"],
                "keyId": row["key_id"],
                "createdAt": row["created_at"],
            }

    def store_channel_key(
        self,
        ctx: RequestContext,
        conversation_id: str,
        encrypted_key: str,
        recipient_type: str,
        recipient_id: str,
        key_id: str | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        validate_identifier(conversation_id, "conversation_id")
        now_dt = self._utc_now()
        now_iso = self._to_iso(now_dt)
        key_id = key_id or f"ck_{secrets.token_hex(16)}"

        def _operation(conn: Any) -> dict[str, Any]:
            conv_row = conn.execute(
                "SELECT id FROM conversations WHERE tenant_id = ? AND id = ?",
                (ctx.tenant_id, conversation_id),
            ).fetchone()
            if not conv_row:
                raise ApiError(404, "conversation_not_found")

            conn.execute(
                """INSERT INTO conversation_channel_keys
                   (id, tenant_id, conversation_id, key_id, encrypted_key, recipient_type, recipient_id, version, is_active, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?)
                   ON CONFLICT (tenant_id, conversation_id, recipient_type, recipient_id, version)
                   DO UPDATE SET encrypted_key = excluded.encrypted_key, is_active = 1""",
                (
                    f"cck_{secrets.token_hex(16)}",
                    ctx.tenant_id,
                    conversation_id,
                    key_id,
                    encrypted_key,
                    recipient_type,
                    recipient_id,
                    now_iso,
                ),
            )

            return {
                "keyId": key_id,
                "conversationId": conversation_id,
                "recipientType": recipient_type,
                "recipientId": recipient_id,
                "createdAt": now_iso,
            }

        return self._run_write_operation(_operation)

    def get_channel_key_for_recipient(
        self,
        ctx: RequestContext,
        conversation_id: str,
        recipient_type: str,
        recipient_id: str,
    ) -> dict[str, Any] | None:
        validate_context(ctx)
        validate_identifier(conversation_id, "conversation_id")

        with self.db.connect() as conn:
            row = conn.execute(
                """SELECT key_id, encrypted_key, version, created_at
                   FROM conversation_channel_keys
                   WHERE tenant_id = ? AND conversation_id = ? AND recipient_type = ? AND recipient_id = ? AND is_active = 1
                   ORDER BY version DESC LIMIT 1""",
                (ctx.tenant_id, conversation_id, recipient_type, recipient_id),
            ).fetchone()

            if not row:
                return None

            return {
                "keyId": row["key_id"],
                "encryptedKey": row["encrypted_key"],
                "recipientType": recipient_type,
                "recipientId": recipient_id,
                "version": row["version"],
                "createdAt": row["created_at"],
            }

    def bootstrap_conversation_encryption(
        self,
        ctx: RequestContext,
        conversation_id: str,
        device_key_id: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE, PURPOSE_DSAR})
        validate_identifier(conversation_id, "conversation_id")
        validate_identifier(device_key_id, "device_key_id")

        now_iso = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> dict[str, Any]:
            self._get_accessible_conversation_row(conn, ctx, conversation_id)

            device_row = conn.execute(
                """
                SELECT key_id, public_key_pem
                FROM user_encryption_keys
                WHERE tenant_id = ? AND actor_id = ? AND key_id = ? AND is_active = 1
                LIMIT 1
                """,
                (ctx.tenant_id, ctx.actor_id, device_key_id),
            ).fetchone()
            if device_row is None:
                raise ApiError(404, "device_key_not_found")

            existing = conn.execute(
                """
                SELECT key_id, encrypted_key, version, created_at
                FROM conversation_channel_keys
                WHERE tenant_id = ?
                  AND conversation_id = ?
                  AND recipient_type = 'device'
                  AND recipient_id = ?
                  AND is_active = 1
                ORDER BY version DESC, created_at DESC
                LIMIT 1
                """,
                (ctx.tenant_id, conversation_id, device_key_id),
            ).fetchone()
            if existing is not None:
                return {
                    "keyId": existing["key_id"],
                    "encryptedKey": existing["encrypted_key"],
                    "recipientType": "device",
                    "recipientId": device_key_id,
                    "version": existing["version"],
                    "createdAt": existing["created_at"],
                }

            recovery = conn.execute(
                """
                SELECT key_id, encrypted_key, version, created_at
                FROM conversation_channel_keys
                WHERE tenant_id = ?
                  AND conversation_id = ?
                  AND recipient_type = 'recovery'
                  AND recipient_id = 'server'
                  AND is_active = 1
                ORDER BY version DESC, created_at DESC
                LIMIT 1
                """,
                (ctx.tenant_id, conversation_id),
            ).fetchone()

            if recovery is None:
                raw_channel_key = CryptoEngine.generate_channel_key()
                channel_key_id = f"ck_{secrets.token_hex(16)}"
                recovery_envelope = get_server_key_manager().encrypt_channel_key_for_server(
                    raw_channel_key
                )
                conn.execute(
                    """
                    INSERT INTO conversation_channel_keys (
                        id,
                        tenant_id,
                        conversation_id,
                        key_id,
                        encrypted_key,
                        recipient_type,
                        recipient_id,
                        version,
                        is_active,
                        created_at
                    ) VALUES (?, ?, ?, ?, ?, 'recovery', 'server', 1, 1, ?)
                    """,
                    (
                        f"cck_{secrets.token_hex(16)}",
                        ctx.tenant_id,
                        conversation_id,
                        channel_key_id,
                        base64.b64encode(recovery_envelope.to_bytes()).decode("utf-8"),
                        now_iso,
                    ),
                )
            else:
                channel_key_id = recovery["key_id"]
                recovery_envelope = EncryptedData.from_bytes(
                    base64.b64decode(recovery["encrypted_key"])
                )
                try:
                    raw_channel_key = get_server_key_manager().decrypt_channel_key_for_server(
                        recovery_envelope
                    )
                except InvalidTag as exc:
                    raise ApiError(409, "conversation_key_recovery_failed") from exc

            device_envelope = CryptoEngine.encrypt_channel_key_for_user(
                raw_channel_key,
                device_row["public_key_pem"],
            )
            device_ciphertext = base64.b64encode(device_envelope.ciphertext).decode("utf-8")

            conn.execute(
                """
                INSERT INTO conversation_channel_keys (
                    id,
                    tenant_id,
                    conversation_id,
                    key_id,
                    encrypted_key,
                    recipient_type,
                    recipient_id,
                    version,
                    is_active,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, 'device', ?, 1, 1, ?)
                ON CONFLICT (tenant_id, conversation_id, recipient_type, recipient_id, version)
                DO UPDATE SET encrypted_key = excluded.encrypted_key, key_id = excluded.key_id, is_active = 1
                """,
                (
                    f"cck_{secrets.token_hex(16)}",
                    ctx.tenant_id,
                    conversation_id,
                    channel_key_id,
                    device_ciphertext,
                    device_key_id,
                    now_iso,
                ),
            )

            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="conversation_key_bootstrap",
                resource_type="conversation",
                resource_id=conversation_id,
                occurred_at=now_iso,
                metadata={"deviceKeyId": device_key_id, "keyId": channel_key_id},
            )

            return {
                "keyId": channel_key_id,
                "encryptedKey": device_ciphertext,
                "recipientType": "device",
                "recipientId": device_key_id,
                "version": 1,
                "createdAt": now_iso,
            }

        return self._run_write_operation(_operation)

    def repair_conversation_encryption(
        self,
        ctx: RequestContext,
        conversation_id: str,
        device_key_id: str,
        raw_key_base64: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        validate_context(ctx)
        assert_role(ctx, {ROLE_PRACTITIONER, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_DPO_AUDITOR})
        assert_purpose(ctx, {PURPOSE_TREATMENT, PURPOSE_COMPLIANCE, PURPOSE_DSAR})
        validate_identifier(conversation_id, "conversation_id")
        validate_identifier(device_key_id, "device_key_id")
        if not isinstance(raw_key_base64, str) or not raw_key_base64.strip():
            raise ApiError(400, "invalid_raw_key")

        raw_channel_key = base64.b64decode(raw_key_base64)
        now_iso = self._to_iso(self._utc_now(now))

        def _operation(conn: Any) -> dict[str, Any]:
            self._get_accessible_conversation_row(conn, ctx, conversation_id)

            device_row = conn.execute(
                """
                SELECT key_id, public_key_pem
                FROM user_encryption_keys
                WHERE tenant_id = ? AND actor_id = ? AND key_id = ? AND is_active = 1
                LIMIT 1
                """,
                (ctx.tenant_id, ctx.actor_id, device_key_id),
            ).fetchone()
            if device_row is None:
                raise ApiError(404, "device_key_not_found")

            latest_key = conn.execute(
                """
                SELECT key_id
                FROM conversation_channel_keys
                WHERE tenant_id = ? AND conversation_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (ctx.tenant_id, conversation_id),
            ).fetchone()
            channel_key_id = (
                latest_key["key_id"] if latest_key is not None else f"ck_{secrets.token_hex(16)}"
            )

            recovery_envelope = get_server_key_manager().encrypt_channel_key_for_server(
                raw_channel_key
            )
            conn.execute(
                """
                INSERT INTO conversation_channel_keys (
                    id,
                    tenant_id,
                    conversation_id,
                    key_id,
                    encrypted_key,
                    recipient_type,
                    recipient_id,
                    version,
                    is_active,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, 'recovery', 'server', 1, 1, ?)
                ON CONFLICT (tenant_id, conversation_id, recipient_type, recipient_id, version)
                DO UPDATE SET encrypted_key = excluded.encrypted_key, key_id = excluded.key_id, is_active = 1
                """,
                (
                    f"cck_{secrets.token_hex(16)}",
                    ctx.tenant_id,
                    conversation_id,
                    channel_key_id,
                    base64.b64encode(recovery_envelope.to_bytes()).decode("utf-8"),
                    now_iso,
                ),
            )

            device_envelope = CryptoEngine.encrypt_channel_key_for_user(
                raw_channel_key,
                device_row["public_key_pem"],
            )
            conn.execute(
                """
                INSERT INTO conversation_channel_keys (
                    id,
                    tenant_id,
                    conversation_id,
                    key_id,
                    encrypted_key,
                    recipient_type,
                    recipient_id,
                    version,
                    is_active,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, 'device', ?, 1, 1, ?)
                ON CONFLICT (tenant_id, conversation_id, recipient_type, recipient_id, version)
                DO UPDATE SET encrypted_key = excluded.encrypted_key, key_id = excluded.key_id, is_active = 1
                """,
                (
                    f"cck_{secrets.token_hex(16)}",
                    ctx.tenant_id,
                    conversation_id,
                    channel_key_id,
                    base64.b64encode(device_envelope.ciphertext).decode("utf-8"),
                    device_key_id,
                    now_iso,
                ),
            )

            append_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                action="conversation_key_repair",
                resource_type="conversation",
                resource_id=conversation_id,
                occurred_at=now_iso,
                metadata={"deviceKeyId": device_key_id, "keyId": channel_key_id},
            )

            return {
                "keyId": channel_key_id,
                "recipientType": "device",
                "recipientId": device_key_id,
                "createdAt": now_iso,
            }

        return self._run_write_operation(_operation)

    def get_channel_keys_for_conversation(
        self,
        ctx: RequestContext,
        conversation_id: str,
    ) -> list[dict[str, Any]]:
        validate_context(ctx)
        validate_identifier(conversation_id, "conversation_id")

        with self.db.connect() as conn:
            rows = conn.execute(
                """SELECT key_id, encrypted_key, recipient_type, recipient_id, version, created_at
                   FROM conversation_channel_keys
                   WHERE tenant_id = ? AND conversation_id = ? AND is_active = 1
                   ORDER BY version DESC, created_at DESC""",
                (ctx.tenant_id, conversation_id),
            ).fetchall()

            return [
                {
                    "keyId": row["key_id"],
                    "encryptedKey": row["encrypted_key"],
                    "recipientType": row["recipient_type"],
                    "recipientId": row["recipient_id"],
                    "version": row["version"],
                    "createdAt": row["created_at"],
                }
                for row in rows
            ]

    def deactivate_channel_keys(self, ctx: RequestContext, conversation_id: str) -> int:
        validate_context(ctx)
        validate_identifier(conversation_id, "conversation_id")

        def _operation(conn: Any) -> int:
            result = conn.execute(
                "UPDATE conversation_channel_keys SET is_active = 0 WHERE tenant_id = ? AND conversation_id = ?",
                (ctx.tenant_id, conversation_id),
            )
            return result.rowcount

        return self._run_write_operation(_operation)
