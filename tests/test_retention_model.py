from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from heilkom.api import HeilKomAPI
from heilkom.auth import AuthSettings, JwtAuthVerifier, mint_hs256_token
from heilkom.constants import ROLE_DPO_AUDITOR, ROLE_PATIENT, ROLE_PRACTICE_ADMIN, ROLE_PRACTITIONER
from heilkom.db import Database
from heilkom.service import HeilKomService
from heilkom.types import RequestContext


class RetentionModelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = f"{self.temp_dir.name}/heilkom.sqlite"
        self.db = Database(self.db_path)
        self.service = HeilKomService(self.db)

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

        self.prac_a = RequestContext("tenantA", "hpA", ROLE_PRACTITIONER, "treatment")
        self.prac_b = RequestContext("tenantB", "hpB", ROLE_PRACTITIONER, "treatment")
        self.admin_a = RequestContext("tenantA", "adminA", ROLE_PRACTICE_ADMIN, "compliance")
        self.dpo_a = RequestContext("tenantA", "dpoA", ROLE_DPO_AUDITOR, "compliance")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _token_headers(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        role: str,
        purpose: str,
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
                "exp": int((self.now + timedelta(hours=1)).timestamp()),
            },
        )
        return {"authorization": f"Bearer {token}"}

    def _create_conversation_with_message(
        self,
        *,
        tenant_ctx: RequestContext,
        conversation_id: str,
        patient_id: str,
        message_id: str,
        when: datetime,
        body: str = "sensitive health data",
        storage_keys: list[str] | None = None,
    ) -> None:
        self.service.create_conversation(
            tenant_ctx,
            conversation_id,
            patient_id,
            now=when,
        )
        self.service.add_message(
            tenant_ctx,
            conversation_id,
            message_id,
            body,
            storage_keys=storage_keys,
            now=when,
        )

    def test_conversation_not_deleted_before_10_year_retention(self) -> None:
        old = self.now - timedelta(days=2000)
        self._create_conversation_with_message(
            tenant_ctx=self.prac_a,
            conversation_id="conv-ret-1",
            patient_id="patient1",
            message_id="msg-ret-1",
            when=old,
        )

        result = self.service.run_retention_job(now=self.now)

        self.assertEqual(result["deletedConversations"], 0)
        conversation = self.service.get_conversation("tenantA", "conv-ret-1")
        self.assertIsNotNone(conversation)

    def test_record_creates_record_with_10_year_retention(self) -> None:
        self._create_conversation_with_message(
            tenant_ctx=self.prac_a,
            conversation_id="conv-rec-1",
            patient_id="patient1",
            message_id="msg-rec-1",
            when=self.now,
        )

        response = self.service.promote_message_to_record(self.prac_a, "msg-rec-1", now=self.now)

        self.assertFalse(response["idempotent"])
        record = self.service.get_record_by_message("tenantA", "msg-rec-1")
        self.assertIsNotNone(record)

        expected_until = self.now + timedelta(days=3650)
        actual_until = datetime.fromisoformat(record["retention_until"])
        self.assertEqual(actual_until, expected_until)

    def test_promote_to_record_is_idempotent(self) -> None:
        self._create_conversation_with_message(
            tenant_ctx=self.prac_a,
            conversation_id="conv-rec-idem-1",
            patient_id="patient1",
            message_id="msg-rec-idem-1",
            when=self.now,
        )

        first = self.service.promote_message_to_record(self.prac_a, "msg-rec-idem-1", now=self.now)
        second = self.service.promote_message_to_record(self.prac_a, "msg-rec-idem-1", now=self.now)

        self.assertFalse(first["idempotent"])
        self.assertTrue(second["idempotent"])
        self.assertEqual(first["recordEntryId"], second["recordEntryId"])

    def test_legal_hold_blocks_retention_deletion(self) -> None:
        self._create_conversation_with_message(
            tenant_ctx=self.prac_a,
            conversation_id="conv-hold-1",
            patient_id="patient1",
            message_id="msg-hold-1",
            when=self.now,
        )

        self.service.set_legal_hold(
            self.admin_a,
            "conv-hold-1",
            True,
            "litigation hold",
            now=self.now,
        )

        far_future = self.now + timedelta(days=4000)
        self.service.run_retention_job(now=far_future)
        self.assertIsNotNone(self.service.get_conversation("tenantA", "conv-hold-1"))

        self.service.set_legal_hold(
            self.admin_a,
            "conv-hold-1",
            False,
            "",
            now=far_future,
        )
        self.service.run_retention_job(now=far_future)
        self.assertIsNone(self.service.get_conversation("tenantA", "conv-hold-1"))

    def test_pending_patient_deletion_is_executed_by_retention_worker(self) -> None:
        patient_actor = "patient-del-1"
        self.service.upsert_local_user(
            tenant_id="tenantA",
            actor_id=patient_actor,
            display_name="Patient Loeschung",
            email="patient-del-1@example.org",
            password="PatientDel123!",
            role=ROLE_PATIENT,
            purpose="treatment",
            active=True,
        )
        patient_ctx = RequestContext("tenantA", patient_actor, ROLE_PATIENT, "treatment")

        self._create_conversation_with_message(
            tenant_ctx=self.prac_a,
            conversation_id="conv-user-del-1",
            patient_id=patient_actor,
            message_id="msg-user-del-1",
            when=self.now,
            storage_keys=["tenantA/uploads/conv-user-del-1-report.pdf"],
        )
        self.service.request_my_deletion(
            patient_ctx,
            confirmation="DELETE_MY_ACCOUNT",
            now=self.now,
        )

        result = self.service.run_retention_job(now=self.now + timedelta(days=15))
        self.assertEqual(result["deletedUsers"], 1)
        self.assertIsNone(self.service.get_conversation("tenantA", "conv-user-del-1"))

        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT email, active, deletion_status, avatar_storage_key
                FROM users
                WHERE tenant_id = ? AND actor_id = ?
                LIMIT 1
                """,
                ("tenantA", patient_actor),
            ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["active"], 0)
        self.assertEqual(row["deletion_status"], "DELETED")
        self.assertTrue(str(row["email"]).startswith("deleted+"))
        self.assertIsNone(row["avatar_storage_key"])

    def test_pending_patient_deletion_is_blocked_when_legal_hold_becomes_active(self) -> None:
        patient_actor = "patient-del-hold-1"
        self.service.upsert_local_user(
            tenant_id="tenantA",
            actor_id=patient_actor,
            display_name="Patient Hold",
            email="patient-del-hold-1@example.org",
            password="PatientHold123!",
            role=ROLE_PATIENT,
            purpose="treatment",
            active=True,
        )
        patient_ctx = RequestContext("tenantA", patient_actor, ROLE_PATIENT, "treatment")

        self._create_conversation_with_message(
            tenant_ctx=self.prac_a,
            conversation_id="conv-user-hold-1",
            patient_id=patient_actor,
            message_id="msg-user-hold-1",
            when=self.now,
        )
        self.service.request_my_deletion(
            patient_ctx,
            confirmation="DELETE_MY_ACCOUNT",
            now=self.now,
        )
        self.service.set_legal_hold(
            self.admin_a,
            "conv-user-hold-1",
            True,
            "deletion must pause",
            now=self.now + timedelta(days=1),
        )

        result = self.service.run_retention_job(now=self.now + timedelta(days=15))
        self.assertEqual(result["deletedUsers"], 0)

        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT deletion_status
                FROM users
                WHERE tenant_id = ? AND actor_id = ?
                LIMIT 1
                """,
                ("tenantA", patient_actor),
            ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["deletion_status"], "PENDING_DELETION")

    def test_cross_tenant_access_returns_403(self) -> None:
        self._create_conversation_with_message(
            tenant_ctx=self.prac_a,
            conversation_id="conv-iso-1",
            patient_id="patient1",
            message_id="msg-iso-1",
            when=self.now,
        )

        headers_b = self._token_headers(
            tenant_id="tenantB",
            actor_id="hpB",
            role="PRACTITIONER",
            purpose="treatment",
        )

        status_promote, _ = self.api.handle(
            "POST",
            "/v1/messages/msg-iso-1/promote-to-record",
            headers_b,
            {},
            now=self.now,
        )
        self.assertEqual(status_promote, 403)

    def test_dsar_export_is_tenant_isolated(self) -> None:
        patient_id = "patientX"
        self._create_conversation_with_message(
            tenant_ctx=self.prac_a,
            conversation_id="conv-a-dsar",
            patient_id=patient_id,
            message_id="msg-a-dsar",
            when=self.now,
            body="tenantA-body",
        )
        self._create_conversation_with_message(
            tenant_ctx=self.prac_b,
            conversation_id="conv-b-dsar",
            patient_id=patient_id,
            message_id="msg-b-dsar",
            when=self.now,
            body="tenantB-body",
        )

        self.service.promote_message_to_record(self.prac_a, "msg-a-dsar", now=self.now)
        self.service.promote_message_to_record(self.prac_b, "msg-b-dsar", now=self.now)

        headers_a = self._token_headers(
            tenant_id="tenantA",
            actor_id="dpoA",
            role="DPO_AUDITOR",
            purpose="compliance",
        )
        status, payload = self.api.handle(
            "GET",
            f"/v1/privacy/export?patientId={patient_id}",
            headers_a,
            now=self.now,
        )

        self.assertEqual(status, 200)
        messages = payload["data"]["messages"]
        records = payload["data"]["records"]

        self.assertEqual([msg["id"] for msg in messages], ["msg-a-dsar"])
        self.assertEqual([rec["source_message_id"] for rec in records], ["msg-a-dsar"])
        self.assertNotIn("msg-b-dsar", [msg["id"] for msg in messages])

    def test_audit_log_integrity_holds_after_deletions(self) -> None:
        self._create_conversation_with_message(
            tenant_ctx=self.prac_a,
            conversation_id="conv-audit-1",
            patient_id="patient1",
            message_id="msg-audit-1",
            when=self.now,
        )

        self.service.run_retention_job(now=self.now + timedelta(days=4000))

        self.assertTrue(self.service.verify_audit_chain("tenantA"))


if __name__ == "__main__":
    unittest.main()
