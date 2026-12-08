from __future__ import annotations

import base64
import os
import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from heilkom.api import HeilKomAPI
from heilkom.auth import AuthSettings, JwtAuthVerifier, mint_hs256_token
from heilkom.db import Database
from heilkom.encryption import CryptoEngine, EncryptedData
from heilkom.errors import ApiError
from heilkom.service import HeilKomService
from heilkom.storage import LocalStorageBackend
from heilkom.types import RequestContext


class ApiEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = Database(f"{self.temp_dir.name}/heilkom.sqlite")
        self.service = HeilKomService(self.db)
        self.service._send_invitation_mail = lambda **_kwargs: None  # type: ignore[method-assign]
        self.now = datetime(2026, 2, 9, 12, 0, tzinfo=timezone.utc)

        self.jwt_secret = "test-secret-with-minimum-length-32!"
        self.jwt_issuer = "heilkom"
        self.jwt_audience = "heilkom-api"

        auth = JwtAuthVerifier(
            AuthSettings(
                secret=self.jwt_secret,
                issuer=self.jwt_issuer,
                audience=self.jwt_audience,
            )
        )
        self.api = HeilKomAPI(self.service, auth)

        self.hp_headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )
        self.admin_headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="adminA",
            role="PRACTICE_ADMIN",
            purpose="compliance",
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _token_headers(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        role: str,
        purpose: str,
        expires_delta: timedelta = timedelta(hours=1),
        secret: str | None = None,
    ) -> dict[str, str]:
        token = mint_hs256_token(
            secret=secret or self.jwt_secret,
            claims={
                "tid": tenant_id,
                "sub": actor_id,
                "role": role,
                "purpose": purpose,
                "iss": self.jwt_issuer,
                "aud": self.jwt_audience,
                "exp": int((self.now + expires_delta).timestamp()),
            },
        )
        return {"authorization": f"Bearer {token}"}

    def _create_conversation_with_messages(
        self,
        *,
        ctx: RequestContext,
        conversation_id: str,
        patient_id: str,
        base_time: datetime,
        message_count: int = 0,
    ) -> None:
        self.service.create_conversation(
            ctx,
            conversation_id,
            patient_id,
            now=base_time,
        )
        for index in range(message_count):
            self.service.add_message(
                ctx,
                conversation_id,
                f"{conversation_id}-msg-{index}",
                f"nachricht-{index}",
                now=base_time + timedelta(minutes=index + 1),
            )

    def test_missing_auth_headers_fail_closed(self) -> None:
        status, payload = self.api.handle(
            "GET",
            "/v1/retention/tasks",
            {},
            now=self.now,
        )
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"], "missing_bearer_token")

    def test_expired_token_is_rejected(self) -> None:
        headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
            expires_delta=timedelta(seconds=-1),
        )
        status, payload = self.api.handle(
            "POST",
            "/v1/conversations",
            headers,
            {"conversationId": "conv-exp-1", "patientId": "patient1"},
            now=self.now,
        )
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"], "token_expired")

    def test_invalid_signature_is_rejected(self) -> None:
        headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
            secret="wrong-secret-with-minimum-length-32",
        )
        status, payload = self.api.handle(
            "POST",
            "/v1/conversations",
            headers,
            {"conversationId": "conv-sig-1", "patientId": "patient1"},
            now=self.now,
        )
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"], "invalid_token_signature")

    def test_encryption_bootstrap_recovers_same_channel_key_for_new_device(self) -> None:
        ctx = RequestContext(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )
        self.service.create_conversation(ctx, "conv-e2e-1", "patient1", now=self.now)

        first_pair = CryptoEngine.generate_identity_key_pair()
        status, payload = self.api.handle(
            "POST",
            "/v1/encryption/keys",
            self.hp_headers,
            {"keyId": "dev-first", "publicKeyPem": first_pair.public_key_pem},
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["keyId"], "dev-first")

        status, payload = self.api.handle(
            "POST",
            "/v1/conversations/conv-e2e-1/encryption/bootstrap",
            self.hp_headers,
            {"deviceKeyId": "dev-first"},
            now=self.now,
        )
        self.assertEqual(status, 200)
        first_bootstrap = payload["data"]
        first_key = CryptoEngine.decrypt_channel_key_for_user(
            EncryptedData(ciphertext=base64.b64decode(first_bootstrap["encryptedKey"]), iv=b""),
            first_pair.private_key_pem,
        )

        second_pair = CryptoEngine.generate_identity_key_pair()
        status, payload = self.api.handle(
            "POST",
            "/v1/encryption/keys",
            self.hp_headers,
            {"keyId": "dev-second", "publicKeyPem": second_pair.public_key_pem},
            now=self.now,
        )
        self.assertEqual(status, 200)

        status, payload = self.api.handle(
            "POST",
            "/v1/conversations/conv-e2e-1/encryption/bootstrap",
            self.hp_headers,
            {"deviceKeyId": "dev-second"},
            now=self.now,
        )
        self.assertEqual(status, 200)
        second_bootstrap = payload["data"]
        second_key = CryptoEngine.decrypt_channel_key_for_user(
            EncryptedData(ciphertext=base64.b64decode(second_bootstrap["encryptedKey"]), iv=b""),
            second_pair.private_key_pem,
        )

        self.assertEqual(first_bootstrap["keyId"], second_bootstrap["keyId"])
        self.assertEqual(first_key, second_key)

    def test_health_endpoint_is_public(self) -> None:
        status, payload = self.api.handle("GET", "/health", {}, now=self.now)
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["status"], "ok")
        self.assertEqual(payload["data"]["checks"]["db"], "ok")

    def test_health_endpoint_returns_503_when_unhealthy(self) -> None:
        original = self.service.health_check
        self.service.health_check = lambda: {
            "status": "degraded",
            "checks": {"db": "error", "storage": "ok"},
        }  # type: ignore[assignment]
        try:
            status, payload = self.api.handle("GET", "/health", {}, now=self.now)
        finally:
            self.service.health_check = original  # type: ignore[assignment]

        self.assertEqual(status, 503)
        self.assertEqual(payload["error"], "unhealthy")
        self.assertEqual(payload["data"]["status"], "degraded")

    def test_tenant_logo_rejects_svg_mime_type(self) -> None:
        self.service.storage = LocalStorageBackend(f"{self.temp_dir.name}/uploads")
        ctx = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        with self.assertRaises(ApiError) as exc:
            self.service.set_tenant_logo(
                ctx,
                filename="logo.svg",
                content_type="image/svg+xml",
                payload=b"<svg></svg>",
                now=self.now,
            )
        self.assertEqual(exc.exception.message, "invalid_file_type")

    def test_patient_self_privacy_export_succeeds_and_practitioner_is_forbidden(self) -> None:
        patient_headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="patientA",
            role="PATIENT",
            purpose="treatment",
        )
        status, payload = self.api.handle(
            "GET",
            "/v1/users/me/privacy-export",
            patient_headers,
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["tenantId"], "tenantA")
        self.assertEqual(payload["data"]["patientId"], "patientA")

        status, payload = self.api.handle(
            "GET",
            "/v1/users/me/privacy-export",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"], "forbidden_role")

    def test_patient_cannot_edit_profile_or_avatar(self) -> None:
        self.service.upsert_local_user(
            tenant_id="tenantA",
            actor_id="patientA",
            display_name="Patient Alt",
            email="patient@example.org",
            password="Secret12345",
            role="PATIENT",
            purpose="treatment",
            active=True,
        )

        patient_headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="patientA",
            role="PATIENT",
            purpose="treatment",
        )
        status, payload = self.api.handle(
            "PATCH",
            "/v1/users/me",
            patient_headers,
            {"displayName": "Patient Neu"},
            now=self.now,
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"], "forbidden_role")

        patient_ctx = RequestContext(
            tenant_id="tenantA",
            actor_id="patientA",
            role="PATIENT",
            purpose="treatment",
        )
        with self.assertRaises(ApiError) as avatar_update:
            self.service.set_user_avatar(
                patient_ctx,
                filename="avatar.png",
                content_type="image/png",
                payload=b"binary",
                now=self.now,
            )
        self.assertEqual(avatar_update.exception.message, "forbidden_role")

        with self.assertRaises(ApiError) as avatar_delete:
            self.service.delete_user_avatar(patient_ctx, now=self.now)
        self.assertEqual(avatar_delete.exception.message, "forbidden_role")

    def test_patient_conversation_list_prefers_practitioner_full_name(self) -> None:
        self.service.upsert_local_user(
            tenant_id="tenantA",
            actor_id="hpA",
            display_name="hpA",
            email="hp@example.org",
            password="Secret12345",
            role="PRACTITIONER",
            purpose="treatment",
            active=True,
        )
        hp_ctx = RequestContext(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )
        self.service.patch_user_me(
            hp_ctx,
            display_name="hpA",
            first_name="Kim",
            last_name="Becker",
            now=self.now,
        )
        self.service.create_conversation(hp_ctx, "conv-name-1", "patientA", now=self.now)
        self.service.add_message(
            hp_ctx,
            "conv-name-1",
            "msg-name-1",
            "Willkommen",
            now=self.now + timedelta(minutes=1),
        )

        patient_ctx = RequestContext(
            tenant_id="tenantA",
            actor_id="patientA",
            role="PATIENT",
            purpose="treatment",
        )
        result = self.service.list_conversations(patient_ctx, limit=20)
        self.assertEqual(result["items"][0]["patientDisplayName"], "Kim Becker")

    def test_patient_conversation_detail_falls_back_to_practitioner_identity(self) -> None:
        self.service.upsert_local_user(
            tenant_id="tenantA",
            actor_id="hpA",
            display_name="hpA",
            email="hp@example.org",
            password="Secret12345",
            role="PRACTITIONER",
            purpose="treatment",
            active=True,
        )
        hp_ctx = RequestContext(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )
        self.service.patch_user_me(
            hp_ctx,
            display_name="hpA",
            first_name="Kim",
            last_name="Becker",
            now=self.now,
        )
        self.service.create_conversation(hp_ctx, "conv-name-2", "patientA", now=self.now)

        patient_ctx = RequestContext(
            tenant_id="tenantA",
            actor_id="patientA",
            role="PATIENT",
            purpose="treatment",
        )
        detail = self.service.get_conversation_detail(patient_ctx, "conv-name-2")
        self.assertEqual(detail["counterpartActorId"], "hpA")
        self.assertEqual(detail["counterpartDisplayName"], "Kim Becker")

    def test_unexpected_errors_return_internal_error(self) -> None:
        original = self.service.create_conversation

        def _boom(*_args: object, **_kwargs: object) -> object:
            raise RuntimeError("boom")

        self.service.create_conversation = _boom  # type: ignore[assignment]
        try:
            status, payload = self.api.handle(
                "POST",
                "/v1/conversations",
                self.hp_headers,
                {"conversationId": "conv-crash-1", "patientId": "patient1"},
                now=self.now,
            )
        finally:
            self.service.create_conversation = original  # type: ignore[assignment]

        self.assertEqual(status, 500)
        self.assertEqual(payload["error"], "internal_error")

    def test_retention_run_allows_practitioner_for_mvp(self) -> None:
        status, payload = self.api.handle(
            "POST",
            "/v1/retention/run",
            self.hp_headers,
            {},
            now=self.now,
        )

        self.assertEqual(status, 200)
        self.assertIn("deletedConversations", payload["data"])

    def test_retention_run_blocks_practitioner_when_override_disabled(self) -> None:
        previous = os.getenv("HEILKOM_PRACTITIONER_PURPOSE_OVERRIDE")
        os.environ["HEILKOM_PRACTITIONER_PURPOSE_OVERRIDE"] = "false"
        try:
            status, payload = self.api.handle(
                "POST",
                "/v1/retention/run",
                self.hp_headers,
                {},
                now=self.now,
            )
        finally:
            if previous is None:
                os.environ.pop("HEILKOM_PRACTITIONER_PURPOSE_OVERRIDE", None)
            else:
                os.environ["HEILKOM_PRACTITIONER_PURPOSE_OVERRIDE"] = previous

        self.assertEqual(status, 403)
        self.assertEqual(payload["error"], "forbidden_purpose")

    def test_retention_run_is_scoped_to_request_tenant(self) -> None:
        old = self.now - timedelta(days=4000)
        ctx_a = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        ctx_b = RequestContext("tenantB", "hpB", "PRACTITIONER", "treatment")

        self.service.create_conversation(ctx_a, "conv-ret-a", "patientA", now=old)
        self.service.add_message(ctx_a, "conv-ret-a", "msg-ret-a", "a", now=old)

        self.service.create_conversation(ctx_b, "conv-ret-b", "patientB", now=old)
        self.service.add_message(ctx_b, "conv-ret-b", "msg-ret-b", "b", now=old)

        with self.service.db.connect() as conn:
            conn.execute(
                "UPDATE conversations SET retention_until = ? WHERE id = ?",
                (self._iso(self.now - timedelta(days=1)), "conv-ret-a"),
            )
            conn.execute(
                "UPDATE conversations SET retention_until = ? WHERE id = ?",
                (self._iso(self.now - timedelta(days=1)), "conv-ret-b"),
            )

        status, payload = self.api.handle(
            "POST",
            "/v1/retention/run",
            self.admin_headers,
            {},
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["deletedConversations"], 1)
        self.assertEqual(payload["data"]["scopeTenantId"], "tenantA")

        self.assertIsNone(self.service.get_conversation("tenantA", "conv-ret-a"))
        self.assertIsNotNone(self.service.get_conversation("tenantB", "conv-ret-b"))

    def _iso(self, dt: datetime) -> str:
        return dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")

    def test_legal_hold_active_must_be_boolean(self) -> None:
        status, _ = self.api.handle(
            "POST",
            "/v1/conversations",
            self.hp_headers,
            {"conversationId": "conv-hold-type-1", "patientId": "patient1"},
            now=self.now,
        )
        self.assertEqual(status, 201)

        status, payload = self.api.handle(
            "POST",
            "/v1/conversations/conv-hold-type-1/legal-hold",
            self.admin_headers,
            {"active": "false", "reason": "x"},
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "invalid_active")

    def test_invalid_identifier_type_returns_400(self) -> None:
        status, payload = self.api.handle(
            "POST",
            "/v1/conversations",
            self.hp_headers,
            {"conversationId": 123, "patientId": "patient1"},
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "invalid_conversation_id")

    def test_message_body_must_be_string(self) -> None:
        status, _ = self.api.handle(
            "POST",
            "/v1/conversations",
            self.hp_headers,
            {"conversationId": "conv-body-type-1", "patientId": "patient1"},
            now=self.now,
        )
        self.assertEqual(status, 201)

        status, payload = self.api.handle(
            "POST",
            "/v1/conversations/conv-body-type-1/messages",
            self.hp_headers,
            {"messageId": "msg-body-type-1", "body": 7},
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "invalid_message_body")

    def test_message_body_too_long(self) -> None:
        status, _ = self.api.handle(
            "POST",
            "/v1/conversations",
            self.hp_headers,
            {"conversationId": "conv-body-too-long-1", "patientId": "patient1"},
            now=self.now,
        )
        self.assertEqual(status, 201)

        status, payload = self.api.handle(
            "POST",
            "/v1/conversations/conv-body-too-long-1/messages",
            self.hp_headers,
            {"messageId": "msg-body-too-long-1", "body": "x" * 50_001},
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "message_body_too_long")

    def test_message_body_can_be_empty_if_allow_empty_body_true(self) -> None:
        status, _ = self.api.handle(
            "POST",
            "/v1/conversations",
            self.hp_headers,
            {"conversationId": "conv-empty-body-1", "patientId": "patient1"},
            now=self.now,
        )
        self.assertEqual(status, 201)

        status, payload = self.api.handle(
            "POST",
            "/v1/conversations/conv-empty-body-1/messages",
            self.hp_headers,
            {"messageId": "msg-empty-body-1", "body": "", "allowEmptyBody": True},
            now=self.now,
        )
        self.assertEqual(status, 201)
        self.assertEqual(payload["data"]["id"], "msg-empty-body-1")

    def test_allow_empty_body_must_be_boolean(self) -> None:
        status, _ = self.api.handle(
            "POST",
            "/v1/conversations",
            self.hp_headers,
            {"conversationId": "conv-empty-body-2", "patientId": "patient1"},
            now=self.now,
        )
        self.assertEqual(status, 201)

        status, payload = self.api.handle(
            "POST",
            "/v1/conversations/conv-empty-body-2/messages",
            self.hp_headers,
            {"messageId": "msg-empty-body-2", "body": "", "allowEmptyBody": "yes"},
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "invalid_allow_empty_body")

    def test_storage_keys_must_be_string_list(self) -> None:
        status, _ = self.api.handle(
            "POST",
            "/v1/conversations",
            self.hp_headers,
            {"conversationId": "conv-storage-1", "patientId": "patient1"},
            now=self.now,
        )
        self.assertEqual(status, 201)

        status, payload = self.api.handle(
            "POST",
            "/v1/conversations/conv-storage-1/messages",
            self.hp_headers,
            {"messageId": "msg-storage-1", "body": "ok", "storageKeys": "not-a-list"},
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "invalid_storage_keys")

    def test_storage_keys_must_match_tenant_prefix(self) -> None:
        status, _ = self.api.handle(
            "POST",
            "/v1/conversations",
            self.hp_headers,
            {"conversationId": "conv-storage-2", "patientId": "patient1"},
            now=self.now,
        )
        self.assertEqual(status, 201)

        status, payload = self.api.handle(
            "POST",
            "/v1/conversations/conv-storage-2/messages",
            self.hp_headers,
            {
                "messageId": "msg-storage-2",
                "body": "ok",
                "storageKeys": ["tenantB/files/wrong.pdf"],
            },
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "storage_key_tenant_mismatch")

    def test_invalid_request_body_type_returns_400(self) -> None:
        status, payload = self.api.handle(
            "POST",
            "/v1/conversations",
            self.hp_headers,
            ["not", "an", "object"],  # type: ignore[arg-type]
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "invalid_request_body")

    def test_list_conversations_is_tenant_scoped_with_cursor(self) -> None:
        ctx_a = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        ctx_b = RequestContext("tenantB", "hpB", "PRACTITIONER", "treatment")
        self._create_conversation_with_messages(
            ctx=ctx_a,
            conversation_id="conv-list-a1",
            patient_id="patientA1",
            base_time=self.now - timedelta(minutes=3),
        )
        self._create_conversation_with_messages(
            ctx=ctx_a,
            conversation_id="conv-list-a2",
            patient_id="patientA2",
            base_time=self.now - timedelta(minutes=2),
        )
        self._create_conversation_with_messages(
            ctx=ctx_b,
            conversation_id="conv-list-b1",
            patient_id="patientB1",
            base_time=self.now - timedelta(minutes=1),
        )

        status, payload = self.api.handle(
            "GET",
            "/v1/conversations?limit=1",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status, 200)
        items = payload["data"]["items"]
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0]["id"].startswith("conv-list-a"))
        self.assertNotEqual(items[0]["tenantId"], "tenantB")
        self.assertIn("nextCursor", payload["data"])

        cursor = payload["data"]["nextCursor"]
        status2, payload2 = self.api.handle(
            "GET",
            f"/v1/conversations?limit=1&cursor={cursor}",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status2, 200)
        self.assertEqual(len(payload2["data"]["items"]), 1)

    def test_list_conversations_filters_by_patient(self) -> None:
        ctx_a = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        self._create_conversation_with_messages(
            ctx=ctx_a,
            conversation_id="conv-filter-1",
            patient_id="patient1",
            base_time=self.now - timedelta(minutes=4),
        )
        self._create_conversation_with_messages(
            ctx=ctx_a,
            conversation_id="conv-filter-2",
            patient_id="patient2",
            base_time=self.now - timedelta(minutes=3),
        )

        status_b, payload_b = self.api.handle(
            "GET",
            "/v1/conversations?patientId=patient2",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status_b, 200)
        self.assertEqual([item["id"] for item in payload_b["data"]["items"]], ["conv-filter-2"])

    def test_list_conversations_includes_unread_count_and_last_message_preview(self) -> None:
        hp_ctx = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        patient_ctx = RequestContext("tenantA", "patient-unread", "PATIENT", "treatment")
        other_tenant_ctx = RequestContext("tenantB", "patient-unread", "PATIENT", "treatment")

        self.service.create_conversation(
            hp_ctx,
            "conv-unread-1",
            "patient-unread",
            now=self.now - timedelta(minutes=5),
        )
        self.service.add_message(
            hp_ctx,
            "conv-unread-1",
            "msg-unread-hp",
            "Bitte melden Sie sich kurz zurück.",
            now=self.now - timedelta(minutes=4),
        )
        self.service.add_message(
            patient_ctx,
            "conv-unread-1",
            "msg-unread-patient",
            "A" * 160,
            now=self.now - timedelta(minutes=3),
        )
        self.service.mark_message_read(
            hp_ctx,
            "conv-unread-1",
            "msg-unread-hp",
            now=self.now - timedelta(minutes=2),
        )

        # Cross-tenant data with same patient id must not leak into counts.
        self.service.create_conversation(
            RequestContext("tenantB", "hpB", "PRACTITIONER", "treatment"),
            "conv-unread-foreign",
            "patient-unread",
            now=self.now - timedelta(minutes=5),
        )
        self.service.add_message(
            other_tenant_ctx,
            "conv-unread-foreign",
            "msg-unread-foreign",
            "fremde tenant nachricht",
            now=self.now - timedelta(minutes=3),
        )

        status, payload = self.api.handle(
            "GET",
            "/v1/conversations?patientId=patient-unread",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["data"]["items"]), 1)
        item = payload["data"]["items"][0]
        self.assertEqual(item["id"], "conv-unread-1")
        self.assertEqual(item["unreadCount"], 1)
        self.assertTrue(item["lastMessagePreview"].endswith("..."))
        self.assertLessEqual(len(item["lastMessagePreview"]), 120)

    def test_list_conversations_orders_by_last_message_at_desc(self) -> None:
        hp_ctx = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")

        self.service.create_conversation(
            hp_ctx,
            "conv-order-old",
            "patient-order-1",
            now=self.now - timedelta(minutes=20),
        )
        self.service.add_message(
            hp_ctx,
            "conv-order-old",
            "msg-order-old-latest",
            "neueste Aktivität",
            now=self.now - timedelta(minutes=1),
        )
        self.service.create_conversation(
            hp_ctx,
            "conv-order-newer",
            "patient-order-2",
            now=self.now - timedelta(minutes=5),
        )

        status, payload = self.api.handle(
            "GET",
            "/v1/conversations?limit=10",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status, 200)
        ids = [item["id"] for item in payload["data"]["items"]]
        self.assertGreaterEqual(len(ids), 2)
        self.assertEqual(ids[0], "conv-order-old")

    def test_conversation_resolves_patient_display_name_from_invitation(self) -> None:
        status_inv, payload_inv = self.api.handle(
            "POST",
            "/v1/invitations",
            self.hp_headers,
            {
                "patientEmail": "anna.weber@example.org",
                "patientId": "patient-display-1",
                "firstName": "Anna",
                "lastName": "Weber",
                "birthDate": "1990-01-10",
            },
            now=self.now,
        )
        self.assertEqual(status_inv, 201)

        status_create, _ = self.api.handle(
            "POST",
            "/v1/conversations",
            self.hp_headers,
            {"conversationId": "conv-display-name-1", "patientId": "patient-display-1"},
            now=self.now,
        )
        self.assertEqual(status_create, 201)

        status_list, payload_list = self.api.handle(
            "GET",
            "/v1/conversations",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status_list, 200)
        target = next(
            (item for item in payload_list["data"]["items"] if item["id"] == "conv-display-name-1"),
            None,
        )
        self.assertIsNotNone(target)
        self.assertEqual(target["patientDisplayName"], "Anna Weber")

        status_detail, payload_detail = self.api.handle(
            "GET",
            "/v1/conversations/conv-display-name-1",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status_detail, 200)
        self.assertEqual(payload_detail["data"]["patientDisplayName"], "Anna Weber")

    def test_list_conversations_invalid_query_returns_400(self) -> None:
        status, payload = self.api.handle(
            "GET",
            "/v1/conversations?limit=0",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "invalid_limit")

    def test_get_conversation_detail_denies_cross_tenant(self) -> None:
        ctx_a = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        self._create_conversation_with_messages(
            ctx=ctx_a,
            conversation_id="conv-detail-1",
            patient_id="patient1",
            base_time=self.now,
        )

        other_tenant_headers = self._token_headers(
            tenant_id="tenantB",
            actor_id="hpB",
            role="PRACTITIONER",
            purpose="treatment",
        )
        status, payload = self.api.handle(
            "GET",
            "/v1/conversations/conv-detail-1",
            other_tenant_headers,
            now=self.now,
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"], "forbidden_conversation")

    def test_list_messages_with_pagination(self) -> None:
        ctx_a = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        self._create_conversation_with_messages(
            ctx=ctx_a,
            conversation_id="conv-msg-page-1",
            patient_id="patient1",
            base_time=self.now - timedelta(minutes=10),
            message_count=3,
        )

        status, payload = self.api.handle(
            "GET",
            "/v1/conversations/conv-msg-page-1/messages?limit=2",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            [item["id"] for item in payload["data"]["items"]],
            ["conv-msg-page-1-msg-0", "conv-msg-page-1-msg-1"],
        )
        self.assertIn("nextCursor", payload["data"])

        cursor = payload["data"]["nextCursor"]
        status2, payload2 = self.api.handle(
            "GET",
            f"/v1/conversations/conv-msg-page-1/messages?limit=2&cursor={cursor}",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status2, 200)
        self.assertEqual(
            [item["id"] for item in payload2["data"]["items"]], ["conv-msg-page-1-msg-2"]
        )

    def test_list_messages_invalid_cursor_returns_400(self) -> None:
        ctx_a = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        self._create_conversation_with_messages(
            ctx=ctx_a,
            conversation_id="conv-msg-cursor-1",
            patient_id="patient1",
            base_time=self.now - timedelta(minutes=5),
            message_count=1,
        )

        status, payload = self.api.handle(
            "GET",
            "/v1/conversations/conv-msg-cursor-1/messages?cursor=invalid",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "invalid_cursor")

    def test_patient_cannot_read_other_patient_conversation(self) -> None:
        ctx_a = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        self._create_conversation_with_messages(
            ctx=ctx_a,
            conversation_id="conv-patient-guard-1",
            patient_id="patient1",
            base_time=self.now,
            message_count=1,
        )

        patient_headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="patient2",
            role="PATIENT",
            purpose="treatment",
        )
        status, payload = self.api.handle(
            "GET",
            "/v1/conversations/conv-patient-guard-1/messages",
            patient_headers,
            now=self.now,
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"], "forbidden_patient_actor")

    def test_service_returns_encrypted_attachment_metadata_without_plaintext_filename(self) -> None:
        ctx = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        self.service.create_conversation(ctx, "conv-att-enc-1", "patient1", now=self.now)
        self.service.add_message(
            ctx,
            "conv-att-enc-1",
            "msg-att-enc-1",
            "ciphertext-body",
            now=self.now,
        )

        created = self.service.add_message_attachments(
            ctx,
            "conv-att-enc-1",
            "msg-att-enc-1",
            [
                {
                    "id": "att-enc-1",
                    "storageKey": "tenantA/conv-att-enc-1/msg-att-enc-1/att-enc-1-attachment.enc",
                    "filename": "Verschluesselter Anhang",
                    "mimeType": "application/octet-stream",
                    "sizeBytes": 321,
                    "sha256": "a" * 64,
                    "encrypted": True,
                    "encryptedMetadata": '{"encrypted":true,"payload":"abc"}',
                }
            ],
            now=self.now,
        )

        self.assertEqual(len(created), 1)
        self.assertTrue(created[0]["encrypted"])
        self.assertEqual(created[0]["filename"], "Verschluesselter Anhang")
        self.assertEqual(created[0]["encryptedMetadata"], '{"encrypted":true,"payload":"abc"}')

        page = self.service.list_messages(ctx, "conv-att-enc-1")
        attachment = page["items"][0]["attachments"][0]
        self.assertTrue(attachment["encrypted"])
        self.assertEqual(attachment["filename"], "Verschluesselter Anhang")
        self.assertEqual(attachment["mimeType"], "application/octet-stream")
        self.assertEqual(attachment["encryptedMetadata"], '{"encrypted":true,"payload":"abc"}')

        metadata = self.service.get_attachment_for_actor(ctx, "att-enc-1")
        self.assertTrue(metadata["encrypted"])
        self.assertEqual(metadata["filename"], "Verschluesselter Anhang")
        self.assertEqual(metadata["encryptedMetadata"], '{"encrypted":true,"payload":"abc"}')

    def test_conversation_preview_hides_encrypted_message_body(self) -> None:
        ctx = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        self.service.create_conversation(ctx, "conv-preview-enc-1", "patient1", now=self.now)
        self.service.add_message(
            ctx,
            "conv-preview-enc-1",
            "msg-preview-enc-1",
            '{"encrypted":true,"payload":"abcdef"}',
            now=self.now,
        )

        result = self.service.list_conversations(ctx)
        preview = next(
            item["lastMessagePreview"]
            for item in result["items"]
            if item["id"] == "conv-preview-enc-1"
        )
        self.assertEqual(preview, "Verschluesselte Nachricht")

    def test_ws_session_requires_authentication(self) -> None:
        status, payload = self.api.handle(
            "POST",
            "/v1/ws/session",
            {},
            {},
            now=self.now,
        )
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"], "missing_bearer_token")

    def test_ws_session_returns_ticket_for_authenticated_user(self) -> None:
        status, payload = self.api.handle(
            "POST",
            "/v1/ws/session",
            self.hp_headers,
            {},
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertIn("ticket", payload["data"])
        self.assertIn("expiresAt", payload["data"])

    def test_invitations_invalid_status_query_returns_400(self) -> None:
        status, payload = self.api.handle(
            "GET",
            "/v1/invitations?status=UNKNOWN",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "invalid_status")

    def test_invitations_create_validates_email_and_expiry(self) -> None:
        status_email, payload_email = self.api.handle(
            "POST",
            "/v1/invitations",
            self.hp_headers,
            {"patientEmail": "not-an-email"},
            now=self.now,
        )
        self.assertEqual(status_email, 400)
        self.assertEqual(payload_email["error"], "invalid_patient_email")

        status_expiry, payload_expiry = self.api.handle(
            "POST",
            "/v1/invitations",
            self.hp_headers,
            {"patientEmail": "patient@example.org", "expiresInDays": 31},
            now=self.now,
        )
        self.assertEqual(status_expiry, 400)
        self.assertEqual(payload_expiry["error"], "invalid_expires_in_days")

    def test_invitations_list_maps_open_to_expired_after_deadline(self) -> None:
        created_at = self.now - timedelta(days=8)
        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            self.hp_headers,
            {"patientEmail": "expired@example.org", "expiresInDays": 7},
            now=created_at,
        )
        self.assertEqual(status, 201)
        invitation_id = payload["data"]["id"]

        status_open, payload_open = self.api.handle(
            "GET",
            "/v1/invitations?status=OPEN",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status_open, 200)
        self.assertEqual(payload_open["data"], [])

        status_expired, payload_expired = self.api.handle(
            "GET",
            "/v1/invitations?status=EXPIRED",
            self.hp_headers,
            now=self.now,
        )
        self.assertEqual(status_expired, 200)
        self.assertEqual(len(payload_expired["data"]), 1)
        self.assertEqual(payload_expired["data"][0]["id"], invitation_id)
        self.assertEqual(payload_expired["data"][0]["status"], "EXPIRED")

    def test_invitation_revoke_is_idempotent(self) -> None:
        status_create, payload_create = self.api.handle(
            "POST",
            "/v1/invitations",
            self.hp_headers,
            {"patientEmail": "revokable@example.org"},
            now=self.now,
        )
        self.assertEqual(status_create, 201)
        invitation_id = payload_create["data"]["id"]

        status_first, payload_first = self.api.handle(
            "POST",
            f"/v1/invitations/{invitation_id}/revoke",
            self.hp_headers,
            {},
            now=self.now,
        )
        self.assertEqual(status_first, 200)
        self.assertFalse(payload_first["data"]["idempotent"])

        status_second, payload_second = self.api.handle(
            "POST",
            f"/v1/invitations/{invitation_id}/revoke",
            self.hp_headers,
            {},
            now=self.now + timedelta(minutes=1),
        )
        self.assertEqual(status_second, 200)
        self.assertTrue(payload_second["data"]["idempotent"])


if __name__ == "__main__":
    unittest.main()
