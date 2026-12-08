"""Minimal API adapter implementing the planned endpoints."""

from __future__ import annotations

import hmac
import os
import re
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs, urlparse

from heilkom.auth import JwtAuthVerifier
from heilkom.errors import ApiError
from heilkom.service import HeilKomService

_CONVERSATION_ID_RE = re.compile(r"^/v1/conversations/([A-Za-z0-9_-]{1,64})$")
_CONVERSATION_MESSAGES_RE = re.compile(r"^/v1/conversations/([A-Za-z0-9_-]{1,64})/messages$")
_CONVERSATION_LEGAL_HOLD_RE = re.compile(r"^/v1/conversations/([A-Za-z0-9_-]{1,64})/legal-hold$")
_CONVERSATION_READ_RE = re.compile(r"^/v1/conversations/([A-Za-z0-9_-]{1,64})/read$")
_MESSAGE_PROMOTE_RE = re.compile(r"^/v1/messages/([A-Za-z0-9_-]{1,64})/promote-to-record$")
_INVITATION_REVOKE_RE = re.compile(r"^/v1/invitations/([A-Za-z0-9_-]{1,64})/revoke$")
_INVITATION_ISSUE_LINK_RE = re.compile(r"^/v1/invitations/([A-Za-z0-9_-]{1,64})/issue-link$")


class HeilKomAPI:
    def __init__(self, service: HeilKomService, auth_verifier: JwtAuthVerifier):
        self.service = service
        self.auth_verifier = auth_verifier

    def handle(
        self,
        method: str,
        raw_path: str,
        headers: dict[str, str] | None,
        body: dict[str, Any] | None = None,
        *,
        now: datetime | None = None,
    ) -> tuple[int, dict[str, Any]]:
        if body is None:
            body = {}
        if not isinstance(body, dict):
            return 400, {"error": "invalid_request_body"}
        headers = headers or {}

        try:
            parsed = urlparse(raw_path)
            path = parsed.path
            query = parse_qs(parsed.query)

            def _single_query_value(name: str) -> str | None:
                values = query.get(name, [])
                if not values:
                    return None
                if len(values) != 1:
                    raise ApiError(400, f"invalid_{name}_query")
                return values[0]

            def _parse_limit(name: str, default: int) -> int:
                raw = _single_query_value(name)
                if raw is None:
                    return default
                try:
                    value = int(raw)
                except ValueError as exc:
                    raise ApiError(400, "invalid_limit") from exc
                if value < 1:
                    raise ApiError(400, "invalid_limit")
                return value

            if method == "GET" and path == "/health":
                result = self.service.health_check()
                if result.get("status") == "ok":
                    return 200, {"data": result}
                return 503, {"error": "unhealthy", "data": result}

            if method == "GET" and path == "/v1/auth/config":
                return 200, {"data": self.service.get_auth_config()}

            if method == "POST" and path == "/v1/auth/login":
                result = self.service.auth_login(
                    body.get("email", ""),
                    body.get("password", ""),
                    now=now,
                )
                return 200, {"data": result}

            if method == "POST" and path == "/v1/auth/verify-code":
                result = self.service.auth_verify_code(
                    body.get("email", ""),
                    body.get("code", ""),
                    now=now,
                )
                return 200, {"data": result}

            if method == "POST" and path == "/v1/auth/refresh":
                result = self.service.auth_refresh(
                    body.get("refreshToken", ""),
                    now=now,
                )
                return 200, {"data": result}

            if method == "POST" and path == "/v1/public/invitations/resolve":
                result = self.service.public_resolve_invitation(
                    body.get("token", ""),
                    now=now,
                )
                return 200, {"data": result}

            if method == "POST" and path == "/v1/public/invitations/start-registration":
                result = self.service.public_start_invitation_registration(
                    token=body.get("token", ""),
                    birth_date=body.get("birthDate"),
                    new_password=body.get("newPassword", ""),
                    email=body.get("email"),
                    now=now,
                )
                return 200, {"data": result}

            if method == "POST" and path == "/v1/webhooks/email/suppressions":
                configured_secret = os.getenv("HEILKOM_EMAIL_WEBHOOK_SECRET", "").strip()
                if not configured_secret:
                    return 404, {"error": "not_found"}
                provided_secret = (headers.get("x-heilkom-webhook-secret") or "").strip()
                if not provided_secret or not hmac.compare_digest(
                    provided_secret, configured_secret
                ):
                    return 401, {"error": "invalid_webhook_secret"}
                result = self.service.ingest_email_suppressions(body.get("events", []), now=now)
                return 200, {"data": result}

            ctx = self.auth_verifier.context_from_headers(headers, now=now)

            if method == "GET" and path == "/v1/users/me":
                result = self.service.get_user_me(ctx)
                return 200, {"data": result}

            if method == "PATCH" and path == "/v1/users/me":
                result = self.service.patch_user_me(
                    ctx,
                    display_name=body.get("displayName"),
                    first_name=body.get("firstName"),
                    last_name=body.get("lastName"),
                    now=now,
                )
                return 200, {"data": result}

            if method == "POST" and path == "/v1/auth/change-password":
                result = self.service.change_password(
                    ctx,
                    current_password=body.get("currentPassword", ""),
                    new_password=body.get("newPassword", ""),
                    now=now,
                )
                return 200, {"data": result}

            if method == "GET" and path == "/v1/users/me/sessions":
                result = self.service.list_user_sessions(ctx, now=now)
                return 200, {"data": result}

            if method == "GET" and path == "/v1/users/me/privacy-export":
                result = self.service.export_my_data(ctx)
                return 200, {"data": result}

            if method == "POST" and path == "/v1/users/me/request-deletion":
                result = self.service.request_my_deletion(
                    ctx,
                    confirmation=body.get("confirmation", ""),
                    now=now,
                )
                return 200, {"data": result}

            if method == "POST" and path == "/v1/users/me/cancel-deletion":
                result = self.service.cancel_my_deletion(ctx, now=now)
                return 200, {"data": result}

            if method == "GET" and path == "/v1/tenants/me/branding":
                result = self.service.get_tenant_branding(ctx)
                return 200, {"data": result}

            if method == "PATCH" and path == "/v1/tenants/me/branding":
                result = self.service.patch_tenant_branding(
                    ctx,
                    primary_color=body.get("primaryColor"),
                    accent_color=body.get("accentColor"),
                    now=now,
                )
                return 200, {"data": result}

            if method == "DELETE" and path == "/v1/users/me/avatar":
                result = self.service.delete_user_avatar(ctx, now=now)
                return 200, {"data": result}

            if method == "DELETE" and path == "/v1/tenants/me/branding/logo":
                result = self.service.delete_tenant_logo(ctx, now=now)
                return 200, {"data": result}

            if method == "POST" and path == "/v1/tenants/me/branding/reset":
                result = self.service.reset_tenant_branding(ctx, now=now)
                return 200, {"data": result}

            if method == "POST" and path == "/v1/ws/session":
                ticket = self.service.create_ws_session(ctx, now=now)
                return 200, {"data": ticket}

            if method == "GET" and path == "/v1/conversations":
                limit = _parse_limit("limit", 50)
                cursor = _single_query_value("cursor")
                patient_id = _single_query_value("patientId")
                result = self.service.list_conversations(
                    ctx,
                    limit=limit,
                    cursor=cursor,
                    patient_id=patient_id,
                )
                return 200, {"data": result}

            conv_match = _CONVERSATION_ID_RE.fullmatch(path)
            if conv_match:
                conversation_id = conv_match.group(1)
                if method == "GET":
                    result = self.service.get_conversation_detail(
                        ctx,
                        conversation_id,
                    )
                    return 200, {"data": result}

            messages_match = _CONVERSATION_MESSAGES_RE.fullmatch(path)
            if messages_match:
                conversation_id = messages_match.group(1)
                if method == "GET":
                    limit = _parse_limit("limit", 100)
                    cursor = _single_query_value("cursor")
                    result = self.service.list_messages(
                        ctx,
                        conversation_id,
                        limit=limit,
                        cursor=cursor,
                    )
                    return 200, {"data": result}
                if method == "POST":
                    allow_empty_body = body.get("allowEmptyBody", False)
                    if not isinstance(allow_empty_body, bool):
                        raise ApiError(400, "invalid_allow_empty_body")
                    result = self.service.add_message(
                        ctx,
                        conversation_id,
                        body.get("messageId", ""),
                        body.get("body", ""),
                        allow_empty_body=allow_empty_body,
                        storage_keys=body.get("storageKeys", []),
                        now=now,
                    )
                    return 201, {"data": result}

            if method == "POST" and path == "/v1/conversations":
                result = self.service.create_conversation(
                    ctx,
                    body.get("conversationId", ""),
                    body.get("patientId", ""),
                    now=now,
                )
                return 201, {"data": result}

            match = _MESSAGE_PROMOTE_RE.fullmatch(path)
            if match and method == "POST":
                result = self.service.promote_message_to_record(
                    ctx,
                    match.group(1),
                    now=now,
                )
                return 200, {"data": result}

            match = _CONVERSATION_LEGAL_HOLD_RE.fullmatch(path)
            if match and method == "POST":
                active = body.get("active", False)
                if not isinstance(active, bool):
                    raise ApiError(400, "invalid_active")
                result = self.service.set_legal_hold(
                    ctx,
                    match.group(1),
                    active,
                    body.get("reason", ""),
                    now=now,
                )
                return 200, {"data": result}

            match = _CONVERSATION_READ_RE.fullmatch(path)
            if match and method == "POST":
                result = self.service.mark_conversation_read(
                    ctx,
                    match.group(1),
                    now=now,
                )
                return 200, {"data": result}

            if method == "GET" and path == "/v1/retention/tasks":
                tasks = self.service.list_retention_tasks(ctx, now=now)
                return 200, {"data": tasks}

            if method == "POST" and path == "/v1/retention/run":
                result = self.service.run_retention_job(ctx=ctx, now=now)
                return 200, {"data": result}

            if method == "GET" and path == "/v1/privacy/export":
                patient_id = query.get("patientId", [""])[0]
                result = self.service.dsar_export(ctx, patient_id)
                return 200, {"data": result}

            if method == "GET" and path == "/v1/invitations":
                status = _single_query_value("status")
                limit = _parse_limit("limit", 100)
                result = self.service.list_invitations(
                    ctx,
                    status=status,
                    limit=limit,
                    now=now,
                )
                return 200, {"data": result}

            if method == "POST" and path == "/v1/invitations":
                result = self.service.create_invitation(
                    ctx,
                    body.get("patientEmail", ""),
                    patient_id=body.get("patientId"),
                    patient_display_name=body.get("patientDisplayName"),
                    first_name=body.get("firstName"),
                    last_name=body.get("lastName"),
                    birth_date=body.get("birthDate"),
                    expires_in_days=body.get("expiresInDays", 7),
                    now=now,
                )
                return 201, {"data": result}

            match = _INVITATION_REVOKE_RE.fullmatch(path)
            if match and method == "POST":
                result = self.service.revoke_invitation(
                    ctx,
                    match.group(1),
                    now=now,
                )
                return 200, {"data": result}

            match = _INVITATION_ISSUE_LINK_RE.fullmatch(path)
            if match and method == "POST":
                result = self.service.issue_invitation_link(
                    ctx,
                    match.group(1),
                    now=now,
                )
                return 200, {"data": result}

            if method == "GET" and path == "/v1/security/events":
                result = self.service.list_security_events(
                    ctx,
                    event_type=_single_query_value("eventType"),
                    severity=_single_query_value("severity"),
                    limit=_parse_limit("limit", 50),
                    cursor=_single_query_value("cursor"),
                    now=now,
                )
                return 200, {"data": result}

            if method == "POST" and path == "/v1/security/events":
                event_type = body.get("eventType", "")
                if not event_type:
                    raise ApiError(400, "invalid_event_type")
                result = self.service.log_security_event(
                    ctx,
                    event_type=event_type,
                    severity=body.get("severity", "LOW"),
                    resource_type=body.get("resourceType"),
                    resource_id=body.get("resourceId"),
                    details=body.get("details"),
                    ip_address=headers.get("x-forwarded-for", headers.get("x-real-ip")),
                    user_agent=headers.get("user-agent"),
                    now=now,
                )
                return 201, {"data": {"eventId": result}}

            if method == "GET" and path == "/v1/security/incidents":
                result = self.service.list_breach_incidents(
                    ctx,
                    status=_single_query_value("status"),
                    limit=_parse_limit("limit", 50),
                    cursor=_single_query_value("cursor"),
                    now=now,
                )
                return 200, {"data": result}

            if method == "POST" and path == "/v1/security/incidents":
                title = body.get("title", "").strip()
                if not title:
                    raise ApiError(400, "invalid_title")
                result = self.service.create_breach_incident(
                    ctx,
                    title=title,
                    description=body.get("description", ""),
                    severity=body.get("severity", "medium"),
                    affected_data_categories=body.get("affectedDataCategories", []),
                    affected_patients_count=body.get("affectedPatientsCount", 0),
                    details=body.get("details"),
                    now=now,
                )
                return 201, {"data": result}

            _INCIDENT_UPDATE_RE = re.compile(r"^/v1/security/incidents/([A-Za-z0-9_-]{1,64})$")
            match = _INCIDENT_UPDATE_RE.fullmatch(path)
            if match and method == "PATCH":
                from datetime import datetime as dt

                notified_at = None
                if body.get("notifiedAt"):
                    notified_at = dt.fromisoformat(body["notifiedAt"])
                resolved_at = None
                if body.get("resolvedAt"):
                    resolved_at = dt.fromisoformat(body["resolvedAt"])
                result = self.service.update_breach_incident(
                    ctx,
                    incident_id=match.group(1),
                    status=body.get("status"),
                    notified_at=notified_at,
                    resolved_at=resolved_at,
                    details=body.get("details"),
                    now=now,
                )
                return 200, {"data": result}

            if method == "POST" and path == "/v1/encryption/keys":
                public_key_pem = body.get("publicKeyPem", "").strip()
                if not public_key_pem:
                    raise ApiError(400, "invalid_public_key")
                result = self.service.get_or_create_user_encryption_key(
                    ctx,
                    public_key_pem=public_key_pem,
                    encrypted_private_key=body.get("encryptedPrivateKey"),
                    salt=body.get("salt"),
                    key_id=body.get("keyId"),
                )
                return 200, {"data": result}

            if method == "GET" and path == "/v1/encryption/keys/me":
                result = self.service.list_my_encryption_keys(ctx)
                return 200, {"data": result}

            _USER_PUBLIC_KEY_RE = re.compile(r"^/v1/encryption/keys/([A-Za-z0-9_-]{1,64})$")
            match = _USER_PUBLIC_KEY_RE.fullmatch(path)
            if match and method == "GET":
                result = self.service.get_user_public_key(ctx, match.group(1))
                if result is None:
                    return 404, {"error": "key_not_found"}
                return 200, {"data": result}

            _CONVERSATION_KEYS_RE = re.compile(
                r"^/v1/conversations/([A-Za-z0-9_-]{1,64})/encryption/keys$"
            )
            match = _CONVERSATION_KEYS_RE.fullmatch(path)
            if match:
                conversation_id = match.group(1)
                if method == "GET":
                    result = self.service.get_channel_keys_for_conversation(ctx, conversation_id)
                    return 200, {"data": result}
                if method == "POST":
                    encrypted_key = body.get("encryptedKey", "").strip()
                    if not encrypted_key:
                        raise ApiError(400, "invalid_encrypted_key")
                    result = self.service.store_channel_key(
                        ctx,
                        conversation_id=conversation_id,
                        encrypted_key=encrypted_key,
                        recipient_type=body.get("recipientType", "user"),
                        recipient_id=body.get("recipientId", ctx.actor_id),
                        key_id=body.get("keyId"),
                    )
                    return 201, {"data": result}

            _CHANNEL_KEY_FOR_RECIPIENT_RE = re.compile(
                r"^/v1/conversations/([A-Za-z0-9_-]{1,64})/encryption/keys/([A-Za-z0-9_-]{1,64})$"
            )
            match = _CHANNEL_KEY_FOR_RECIPIENT_RE.fullmatch(path)
            if match and method == "GET":
                result = self.service.get_channel_key_for_recipient(
                    ctx,
                    conversation_id=match.group(1),
                    recipient_type="user",
                    recipient_id=match.group(2),
                )
                if result is None:
                    return 404, {"error": "key_not_found"}
                return 200, {"data": result}

            _ENCRYPTION_BOOTSTRAP_RE = re.compile(
                r"^/v1/conversations/([A-Za-z0-9_-]{1,64})/encryption/bootstrap$"
            )
            match = _ENCRYPTION_BOOTSTRAP_RE.fullmatch(path)
            if match and method == "POST":
                device_key_id = body.get("deviceKeyId", "").strip()
                if not device_key_id:
                    raise ApiError(400, "invalid_device_key")
                result = self.service.bootstrap_conversation_encryption(
                    ctx,
                    conversation_id=match.group(1),
                    device_key_id=device_key_id,
                    now=now,
                )
                return 200, {"data": result}

            _ENCRYPTION_REPAIR_RE = re.compile(
                r"^/v1/conversations/([A-Za-z0-9_-]{1,64})/encryption/repair$"
            )
            match = _ENCRYPTION_REPAIR_RE.fullmatch(path)
            if match and method == "POST":
                device_key_id = body.get("deviceKeyId", "").strip()
                raw_key = body.get("rawKey", "").strip()
                if not device_key_id:
                    raise ApiError(400, "invalid_device_key")
                if not raw_key:
                    raise ApiError(400, "invalid_raw_key")
                result = self.service.repair_conversation_encryption(
                    ctx,
                    conversation_id=match.group(1),
                    device_key_id=device_key_id,
                    raw_key_base64=raw_key,
                    now=now,
                )
                return 200, {"data": result}

            return 404, {"error": "not_found"}

        except ApiError as error:
            return error.status_code, {"error": error.message}
        except Exception:
            return 500, {"error": "internal_error"}
