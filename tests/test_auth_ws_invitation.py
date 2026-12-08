from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from heilkom.api import HeilKomAPI
from heilkom.auth import AuthSettings, JwtAuthVerifier, mint_hs256_token
from heilkom.db import Database
from heilkom.errors import ApiError
from heilkom.service import HeilKomService
from heilkom.types import RequestContext


class AuthWsInvitationTests(unittest.TestCase):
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
    ) -> dict[str, str]:
        token = mint_hs256_token(
            secret=self.jwt_secret,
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

    def test_auth_config_is_public(self) -> None:
        status, payload = self.api.handle(
            "GET",
            "/v1/auth/config",
            {},
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertIn("issuer", payload["data"])
        self.assertIn("clientId", payload["data"])

    def test_ws_session_issue_and_single_use(self) -> None:
        hp_headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )
        status, payload = self.api.handle(
            "POST",
            "/v1/ws/session",
            hp_headers,
            {},
            now=self.now,
        )
        self.assertEqual(status, 200)
        ticket = payload["data"]["ticket"]
        self.assertTrue(ticket)

        ws_ctx = self.service.consume_ws_session(ticket, now=self.now)
        self.assertEqual(ws_ctx.tenant_id, "tenantA")
        self.assertEqual(ws_ctx.actor_id, "hpA")

        with self.assertRaises(ApiError) as error:
            self.service.consume_ws_session(ticket, now=self.now)
        self.assertEqual(error.exception.status_code, 401)
        self.assertEqual(error.exception.message, "invalid_ws_ticket")

    def test_invitation_create_list_and_revoke(self) -> None:
        hp_headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )

        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            hp_headers,
            {
                "patientEmail": "patient@example.org",
                "patientDisplayName": "Max Mustermann",
                "expiresInDays": 10,
            },
            now=self.now,
        )
        self.assertEqual(status, 201)
        invitation_id = payload["data"]["id"]
        self.assertEqual(payload["data"]["status"], "OPEN")
        self.assertTrue(payload["data"]["inviteToken"])

        status, payload = self.api.handle(
            "GET",
            "/v1/invitations?status=OPEN",
            hp_headers,
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["data"]), 1)
        self.assertEqual(payload["data"][0]["id"], invitation_id)

        status, payload = self.api.handle(
            "POST",
            f"/v1/invitations/{invitation_id}/revoke",
            hp_headers,
            {},
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["status"], "REVOKED")

        status, payload = self.api.handle(
            "GET",
            "/v1/invitations?status=REVOKED",
            hp_headers,
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["data"]), 1)
        self.assertEqual(payload["data"][0]["status"], "REVOKED")

    def test_invitation_create_with_identity_fields(self) -> None:
        hp_headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )

        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            hp_headers,
            {
                "patientEmail": "patient2@example.org",
                "firstName": "Erika",
                "lastName": "Mustermann",
                "birthDate": "1991-03-21",
                "expiresInDays": 7,
            },
            now=self.now,
        )
        self.assertEqual(status, 201)
        self.assertEqual(payload["data"]["firstName"], "Erika")
        self.assertEqual(payload["data"]["lastName"], "Mustermann")
        self.assertEqual(payload["data"]["birthDate"], "1991-03-21")
        self.assertEqual(payload["data"]["patientDisplayName"], "Erika Mustermann")

        status, list_payload = self.api.handle(
            "GET",
            "/v1/invitations?status=OPEN",
            hp_headers,
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(list_payload["data"]), 1)
        self.assertEqual(list_payload["data"][0]["firstName"], "Erika")
        self.assertEqual(list_payload["data"][0]["lastName"], "Mustermann")
        self.assertEqual(list_payload["data"][0]["birthDate"], "1991-03-21")

    def test_invitation_issue_link_rotates_token(self) -> None:
        hp_headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )

        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            hp_headers,
            {"patientEmail": "rotate@example.org"},
            now=self.now,
        )
        self.assertEqual(status, 201)
        invitation_id = payload["data"]["id"]
        original_token = payload["data"]["inviteToken"]

        status, payload = self.api.handle(
            "POST",
            f"/v1/invitations/{invitation_id}/issue-link",
            hp_headers,
            {},
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["invitationId"], invitation_id)
        self.assertIn("#t=", payload["data"]["inviteUrl"])
        rotated_token = payload["data"]["inviteUrl"].split("#t=", 1)[1]

        status, payload = self.api.handle(
            "POST",
            "/v1/public/invitations/resolve",
            {},
            {"token": original_token},
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "invalid_or_expired_invitation")

        status, payload = self.api.handle(
            "POST",
            "/v1/public/invitations/resolve",
            {},
            {"token": rotated_token},
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["data"]["invitationId"], invitation_id)

    def test_invitation_issue_link_requires_open_status(self) -> None:
        hp_headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )
        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            hp_headers,
            {"patientEmail": "closed@example.org"},
            now=self.now,
        )
        self.assertEqual(status, 201)
        invitation_id = payload["data"]["id"]

        status, _ = self.api.handle(
            "POST",
            f"/v1/invitations/{invitation_id}/revoke",
            hp_headers,
            {},
            now=self.now,
        )
        self.assertEqual(status, 200)

        status, payload = self.api.handle(
            "POST",
            f"/v1/invitations/{invitation_id}/issue-link",
            hp_headers,
            {},
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "invalid_status")

    def test_invitation_identity_fields_must_be_complete(self) -> None:
        hp_headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )

        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            hp_headers,
            {
                "patientEmail": "patient3@example.org",
                "firstName": "Erika",
                "birthDate": "1991-03-21",
            },
            now=self.now,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "incomplete_patient_identity")

    def test_invitation_revoke_is_tenant_scoped(self) -> None:
        headers_a = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )
        headers_b = self._token_headers(
            tenant_id="tenantB",
            actor_id="hpB",
            role="PRACTITIONER",
            purpose="treatment",
        )

        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            headers_a,
            {"patientEmail": "other@example.org"},
            now=self.now,
        )
        self.assertEqual(status, 201)
        invitation_id = payload["data"]["id"]

        status, payload = self.api.handle(
            "POST",
            f"/v1/invitations/{invitation_id}/revoke",
            headers_b,
            {},
            now=self.now,
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"], "forbidden_invitation")

    def test_invitation_open_filter_applies_before_limit(self) -> None:
        ctx = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")

        expired = self.service.create_invitation(
            ctx,
            "expired@example.org",
            expires_in_days=1,
            now=self.now,
        )
        _ = self.service.create_invitation(
            ctx,
            "open1@example.org",
            expires_in_days=10,
            now=self.now - timedelta(minutes=1),
        )
        _ = self.service.create_invitation(
            ctx,
            "open2@example.org",
            expires_in_days=10,
            now=self.now - timedelta(minutes=2),
        )

        # At this time, the newest invitation is effectively EXPIRED, but we still
        # want to receive up to `limit` OPEN invitations.
        items = self.service.list_invitations(
            ctx,
            status="OPEN",
            limit=2,
            now=self.now + timedelta(days=2),
        )
        self.assertEqual(len(items), 2)
        self.assertTrue(all(item["status"] == "OPEN" for item in items))
        self.assertNotIn(expired["id"], {item["id"] for item in items})

    def test_message_reads_are_returned_in_message_listing(self) -> None:
        hp_ctx = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        patient_ctx = RequestContext("tenantA", "patA", "PATIENT", "treatment")
        self.service.create_conversation(hp_ctx, "conv-read-1", "patA", now=self.now)
        self.service.add_message(
            hp_ctx,
            "conv-read-1",
            "msg-read-1",
            "Hallo",
            now=self.now + timedelta(minutes=1),
        )

        self.service.mark_message_read(
            patient_ctx,
            "conv-read-1",
            "msg-read-1",
            now=self.now + timedelta(minutes=2),
        )

        messages = self.service.list_messages(
            hp_ctx,
            "conv-read-1",
            limit=10,
        )
        self.assertEqual(len(messages["items"]), 1)
        self.assertEqual(messages["items"][0]["messageType"], "TEXT")
        self.assertEqual(messages["items"][0]["readBy"], ["patA"])
