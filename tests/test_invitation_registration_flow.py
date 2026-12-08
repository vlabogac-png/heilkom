from __future__ import annotations

import base64
import json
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
from heilkom.service import HeilKomService


class InvitationRegistrationFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = Database(f"{self.temp_dir.name}/heilkom.sqlite")
        self.service = HeilKomService(self.db)
        self.now = datetime(2026, 2, 10, 12, 0, tzinfo=timezone.utc)

        self.jwt_secret = "test-secret-with-minimum-length-32!"
        self.jwt_issuer = "heilkom"
        self.jwt_audience = "heilkom-api"

        self._env_backup: dict[str, str | None] = {}
        for key in (
            "HEILKOM_AUTH_MODE",
            "HEILKOM_JWT_SECRET",
            "HEILKOM_JWT_ISSUER",
            "HEILKOM_JWT_AUDIENCE",
            "HEILKOM_DEV_EXPOSE_OTP",
        ):
            self._env_backup[key] = os.getenv(key)

        os.environ["HEILKOM_AUTH_MODE"] = "HS256"
        os.environ["HEILKOM_JWT_SECRET"] = self.jwt_secret
        os.environ["HEILKOM_JWT_ISSUER"] = self.jwt_issuer
        os.environ["HEILKOM_JWT_AUDIENCE"] = self.jwt_audience

        auth = JwtAuthVerifier(
            AuthSettings(
                secret=self.jwt_secret,
                issuer=self.jwt_issuer,
                audience=self.jwt_audience,
            )
        )
        self.auth = auth
        self.api = HeilKomAPI(self.service, auth)
        self.service._send_invitation_mail = lambda **_kwargs: None  # type: ignore[method-assign]

    def tearDown(self) -> None:
        for key, value in self._env_backup.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.temp_dir.cleanup()

    def _decode_token_claims(self, token: str) -> dict[str, object]:
        parts = token.split(".")
        self.assertEqual(len(parts), 3)
        payload_segment = parts[1]
        padded = payload_segment + "=" * (-len(payload_segment) % 4)
        payload = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        return json.loads(payload)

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

    def test_invitation_creation_returns_502_on_mail_failure(self) -> None:
        self.service._send_invitation_mail = lambda **_kwargs: (_ for _ in ()).throw(
            RuntimeError("smtp down")
        )  # type: ignore[method-assign]
        headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )

        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            headers,
            {"patientEmail": "patient@example.org", "patientId": "patA"},
            now=self.now,
        )
        self.assertEqual(status, 502)
        self.assertEqual(payload["error"], "email_delivery_failed")

        list_status, list_payload = self.api.handle(
            "GET",
            "/v1/invitations?status=REVOKED",
            headers,
            now=self.now,
        )
        self.assertEqual(list_status, 200)
        self.assertEqual(len(list_payload["data"]), 1)
        self.assertEqual(list_payload["data"][0]["deliveryStatus"], "FAILED")
        self.assertEqual(list_payload["data"][0]["statusReason"], "smtp_delivery_failed")

    def test_public_registration_happy_path(self) -> None:
        headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )
        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            headers,
            {
                "patientEmail": "patient@example.org",
                "patientId": "patA",
                "firstName": "Max",
                "lastName": "Mustermann",
                "birthDate": "1990-02-01",
            },
            now=self.now,
        )
        self.assertEqual(status, 201)
        invite_token = payload["data"]["inviteToken"]
        invitation_id = payload["data"]["id"]

        status, resolve_payload = self.api.handle(
            "POST",
            "/v1/public/invitations/resolve",
            {},
            {"token": invite_token},
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertEqual(resolve_payload["data"]["invitationId"], invitation_id)
        self.assertTrue(resolve_payload["data"]["birthDateRequired"])
        self.assertEqual(resolve_payload["data"]["invitedEmail"], "patient@example.org")

        status, start_payload = self.api.handle(
            "POST",
            "/v1/public/invitations/start-registration",
            {},
            {
                "token": invite_token,
                "newPassword": "einSehrSicheresPasswort123!",
                "birthDate": "1990-02-01",
            },
            now=self.now,
        )
        self.assertEqual(status, 200)
        self.assertIn("accessToken", start_payload["data"])
        self.assertIn("refreshToken", start_payload["data"])
        self.assertIn("conversationId", start_payload["data"])
        claims = self._decode_token_claims(start_payload["data"]["accessToken"])
        self.assertEqual(claims.get("name"), "Max Mustermann")

        ctx = self.auth.context_from_headers(
            {"authorization": f"Bearer {start_payload['data']['accessToken']}"},
            now=self.now + timedelta(minutes=1),
        )
        self.assertEqual(ctx.tenant_id, "tenantA")
        self.assertEqual(ctx.role, "PATIENT")

        conv_status, conv_payload = self.api.handle(
            "GET",
            "/v1/conversations",
            {"authorization": f"Bearer {start_payload['data']['accessToken']}"},
            now=self.now + timedelta(minutes=1),
        )
        self.assertEqual(conv_status, 200)
        items = conv_payload["data"]["items"]
        self.assertTrue(items)
        self.assertTrue(
            any(item["id"] == start_payload["data"]["conversationId"] for item in items)
        )

        list_status, list_payload = self.api.handle(
            "GET",
            "/v1/invitations?status=ACCEPTED",
            headers,
            now=self.now + timedelta(minutes=1),
        )
        self.assertEqual(list_status, 200)
        self.assertEqual(len(list_payload["data"]), 1)
        self.assertEqual(list_payload["data"][0]["id"], invitation_id)

    def test_public_registration_rejects_email_override(self) -> None:
        headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )
        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            headers,
            {"patientEmail": "patient-override@example.org", "patientId": "pat-override"},
            now=self.now,
        )
        self.assertEqual(status, 201)
        invite_token = payload["data"]["inviteToken"]

        start_status, start_payload = self.api.handle(
            "POST",
            "/v1/public/invitations/start-registration",
            {},
            {
                "token": invite_token,
                "newPassword": "einSehrSicheresPasswort123!",
                "email": "anderes-ziel@example.org",
            },
            now=self.now,
        )
        self.assertEqual(start_status, 400)
        self.assertEqual(start_payload["error"], "email_change_not_allowed")

    def test_public_registration_requires_matching_birth_date_when_present(self) -> None:
        headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )
        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            headers,
            {
                "patientEmail": "patient-birth@example.org",
                "firstName": "Mara",
                "lastName": "Winter",
                "birthDate": "1994-08-12",
            },
            now=self.now,
        )
        self.assertEqual(status, 201)
        invite_token = payload["data"]["inviteToken"]

        missing_status, missing_payload = self.api.handle(
            "POST",
            "/v1/public/invitations/start-registration",
            {},
            {"token": invite_token, "newPassword": "einSehrSicheresPasswort123!"},
            now=self.now,
        )
        self.assertEqual(missing_status, 400)
        self.assertEqual(missing_payload["error"], "invalid_or_expired_invitation")

        wrong_status, wrong_payload = self.api.handle(
            "POST",
            "/v1/public/invitations/start-registration",
            {},
            {
                "token": invite_token,
                "newPassword": "einSehrSicheresPasswort123!",
                "birthDate": "1994-08-11",
            },
            now=self.now,
        )
        self.assertEqual(wrong_status, 400)
        self.assertEqual(wrong_payload["error"], "invalid_or_expired_invitation")

        ok_status, ok_payload = self.api.handle(
            "POST",
            "/v1/public/invitations/start-registration",
            {},
            {
                "token": invite_token,
                "newPassword": "einSehrSicheresPasswort123!",
                "birthDate": "1994-08-12",
            },
            now=self.now,
        )
        self.assertEqual(ok_status, 200)
        self.assertIn("accessToken", ok_payload["data"])

    def test_cannot_invite_existing_practitioner_email(self) -> None:
        self.service.upsert_local_user(
            tenant_id="tenantA",
            actor_id="hpA",
            display_name="Heilpraktiker",
            email="hp@example.org",
            password="Secret12345!",
            role="PRACTITIONER",
            purpose="treatment",
            active=True,
        )
        headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )

        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            headers,
            {"patientEmail": "hp@example.org"},
            now=self.now,
        )
        self.assertEqual(status, 409)
        self.assertEqual(payload["error"], "email_already_used")

    def test_registration_rejects_existing_non_patient_user_email(self) -> None:
        self.service.upsert_local_user(
            tenant_id="tenantA",
            actor_id="hpA",
            display_name="Heilpraktiker",
            email="hp@example.org",
            password="Secret12345!",
            role="PRACTITIONER",
            purpose="treatment",
            active=True,
        )
        self.service._run_write_operation(
            lambda conn: conn.execute(
                """
                INSERT INTO invitations (
                    id, tenant_id, patient_id, patient_email, first_name, last_name, birth_date,
                    patient_display_name, token_hash, status, created_at, created_by, expires_at,
                    revoked_at, accepted_at, accepted_user_id, consumed_at, delivery_status, delivery_error_code
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, ?, NULL)
                """,
                (
                    "inv-existing-role",
                    "tenantA",
                    None,
                    "hp@example.org",
                    "Kim",
                    "Becker",
                    "1996-03-12",
                    "Kim Becker",
                    self.service._hash_secret("token-existing-role"),
                    "OPEN",
                    self.service._to_iso(self.now),
                    "creatorA",
                    self.service._to_iso(self.now + timedelta(days=7)),
                    "PENDING",
                ),
            )
        )

        start_status, start_payload = self.api.handle(
            "POST",
            "/v1/public/invitations/start-registration",
            {},
            {
                "token": "token-existing-role",
                "newPassword": "einSehrSicheresPasswort123!",
                "birthDate": "1996-03-12",
            },
            now=self.now,
        )
        self.assertEqual(start_status, 409)
        self.assertEqual(start_payload["error"], "email_already_used")

    def test_practitioner_conversation_list_shows_patient_name_without_patient_id(self) -> None:
        headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )
        status, payload = self.api.handle(
            "POST",
            "/v1/invitations",
            headers,
            {
                "patientEmail": "patient-name-only@example.org",
                "firstName": "Lena",
                "lastName": "Zimmermann",
                "birthDate": "1992-04-03",
            },
            now=self.now,
        )
        self.assertEqual(status, 201)
        invite_token = payload["data"]["inviteToken"]

        start_status, start_payload = self.api.handle(
            "POST",
            "/v1/public/invitations/start-registration",
            {},
            {
                "token": invite_token,
                "newPassword": "NochEinSicheresPasswort123!",
                "birthDate": "1992-04-03",
            },
            now=self.now,
        )
        self.assertEqual(start_status, 200)
        conversation_id = start_payload["data"]["conversationId"]

        list_status, list_payload = self.api.handle(
            "GET",
            "/v1/conversations",
            headers,
            now=self.now + timedelta(minutes=1),
        )
        self.assertEqual(list_status, 200)
        item = next(
            (row for row in list_payload["data"]["items"] if row["id"] == conversation_id), None
        )
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item["patientDisplayName"], "Lena Zimmermann")

    def test_local_auth_tokens_include_display_name_on_verify_and_refresh(self) -> None:
        os.environ["HEILKOM_DEV_EXPOSE_OTP"] = "true"
        self.service.upsert_local_user(
            tenant_id="tenantA",
            actor_id="hpA",
            display_name="Praxis Muster",
            email="praxis@example.org",
            password="SehrSicheresPasswort123!",
            role="PRACTITIONER",
            purpose="treatment",
        )

        login_status, login_payload = self.api.handle(
            "POST",
            "/v1/auth/login",
            {},
            {"email": "praxis@example.org", "password": "SehrSicheresPasswort123!"},
            now=self.now,
        )
        self.assertEqual(login_status, 200)
        self.assertEqual(login_payload["data"]["step"], "code_sent")
        dev_code = login_payload["data"].get("devCode")
        self.assertIsInstance(dev_code, str)

        verify_status, verify_payload = self.api.handle(
            "POST",
            "/v1/auth/verify-code",
            {},
            {"email": "praxis@example.org", "code": dev_code},
            now=self.now,
        )
        self.assertEqual(verify_status, 200)
        access_claims = self._decode_token_claims(verify_payload["data"]["accessToken"])
        self.assertEqual(access_claims.get("name"), "Praxis Muster")

        refresh_status, refresh_payload = self.api.handle(
            "POST",
            "/v1/auth/refresh",
            {},
            {"refreshToken": verify_payload["data"]["refreshToken"]},
            now=self.now + timedelta(minutes=5),
        )
        self.assertEqual(refresh_status, 200)
        refreshed_claims = self._decode_token_claims(refresh_payload["data"]["accessToken"])
        self.assertEqual(refreshed_claims.get("name"), "Praxis Muster")


if __name__ == "__main__":
    unittest.main()
