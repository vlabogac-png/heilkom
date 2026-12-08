from __future__ import annotations

import json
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
from heilkom.types import RequestContext


class DsarAuditCleanupTests(unittest.TestCase):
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

    def test_invitation_audit_metadata_hashes_email(self) -> None:
        headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )

        status, _payload = self.api.handle(
            "POST",
            "/v1/invitations",
            headers,
            {
                "patientEmail": "patient@example.org",
                "patientId": "patA",
            },
            now=self.now,
        )
        self.assertEqual(status, 201)

        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT metadata_json
                FROM audit_events
                WHERE tenant_id = ? AND action = 'invitation_created'
                ORDER BY seq DESC
                LIMIT 1
                """,
                ("tenantA",),
            ).fetchone()
        self.assertIsNotNone(row)
        metadata = json.loads(row["metadata_json"])
        self.assertNotIn("patient_email", metadata)
        self.assertIn("patient_email_hash", metadata)
        self.assertEqual(len(metadata["patient_email_hash"]), 16)
        self.assertEqual(metadata["patient_id"], "patA")

    def test_dsar_export_includes_conversations_reads_audit_and_invitations(self) -> None:
        hp_ctx = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        patient_ctx = RequestContext("tenantA", "patA", "PATIENT", "treatment")

        self.service.create_conversation(hp_ctx, "conv-dsar-1", "patA", now=self.now)
        self.service.add_message(
            hp_ctx,
            "conv-dsar-1",
            "msg-dsar-1",
            "Hallo",
            storage_keys=["tenantA/uploads/a.txt"],
            now=self.now + timedelta(minutes=1),
        )
        self.service.mark_message_read(
            patient_ctx,
            "conv-dsar-1",
            "msg-dsar-1",
            now=self.now + timedelta(minutes=2),
        )
        self.service.promote_message_to_record(hp_ctx, "msg-dsar-1", now=self.now + timedelta(minutes=3))

        self.service.create_invitation(
            hp_ctx,
            "pat@example.org",
            patient_display_name="Pat",
            patient_id="patA",
            expires_in_days=7,
            now=self.now,
        )

        # Noise in same tenant but different patient: must not show up in DSAR export.
        self.service.create_conversation(hp_ctx, "conv-other", "patB", now=self.now)
        self.service.add_message(
            hp_ctx,
            "conv-other",
            "msg-other",
            "Other",
            now=self.now + timedelta(minutes=1),
        )

        dsar_headers = self._token_headers(
            tenant_id="tenantA",
            actor_id="dpoA",
            role="DPO_AUDITOR",
            purpose="compliance",
        )
        status, payload = self.api.handle(
            "GET",
            "/v1/privacy/export?patientId=patA",
            dsar_headers,
            now=self.now,
        )
        self.assertEqual(status, 200)
        data = payload["data"]

        for key in ("conversations", "messages", "attachments", "messageReads", "records", "invitations", "auditEvents"):
            self.assertIn(key, data)

        self.assertEqual([conv["id"] for conv in data["conversations"]], ["conv-dsar-1"])
        self.assertEqual([msg["id"] for msg in data["messages"]], ["msg-dsar-1"])
        self.assertEqual(len(data["attachments"]), 1)
        self.assertEqual(len(data["messageReads"]), 1)
        self.assertEqual(len(data["invitations"]), 1)
        self.assertNotIn("token_hash", data["invitations"][0])

        audit_resource_ids = {event["resource_id"] for event in data["auditEvents"]}
        self.assertNotIn("conv-other", audit_resource_ids)
        self.assertNotIn("msg-other", audit_resource_ids)
        self.assertIn("metadata", data["auditEvents"][0])

    def test_retention_job_cleans_up_ws_tickets(self) -> None:
        ctx = RequestContext("tenantA", "patA", "PATIENT", "treatment")
        session = self.service.create_ws_session(ctx, now=self.now)
        ticket = session["ticket"]

        _ = self.service.consume_ws_session(ticket, now=self.now + timedelta(seconds=1))

        with self.db.connect() as conn:
            before = conn.execute(
                "SELECT COUNT(*) AS cnt FROM ws_tickets WHERE tenant_id = ?",
                ("tenantA",),
            ).fetchone()
        self.assertEqual(before["cnt"], 1)

        self.service.run_retention_job(now=self.now + timedelta(days=1), tenant_id="tenantA")

        with self.db.connect() as conn:
            after = conn.execute(
                "SELECT COUNT(*) AS cnt FROM ws_tickets WHERE tenant_id = ?",
                ("tenantA",),
            ).fetchone()
        self.assertEqual(after["cnt"], 0)


if __name__ == "__main__":
    unittest.main()
