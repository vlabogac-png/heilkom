from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from heilkom.db import Database
from heilkom.service import HeilKomService
from heilkom.types import RequestContext


class ConversationNotificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = Database(f"{self.temp_dir.name}/heilkom.sqlite")
        self.service = HeilKomService(self.db)
        self.now = datetime(2026, 2, 9, 12, 0, tzinfo=timezone.utc)

        self.hp_ctx = RequestContext("tenantA", "hpA", "PRACTITIONER", "treatment")
        self.patient_ctx = RequestContext("tenantA", "patientA", "PATIENT", "treatment")

        self.service.upsert_local_user(
            tenant_id="tenantA",
            actor_id="hpA",
            display_name="Kim",
            email="test@heilkom.local",
            password="Test12345!abcd",
            role="PRACTITIONER",
            purpose="treatment",
        )
        self.service.upsert_local_user(
            tenant_id="tenantA",
            actor_id="patientA",
            first_name="Test",
            last_name="Patient",
            email="patient@heilkom.local",
            password="TestPasswort123!*",
            role="PATIENT",
            purpose="treatment",
        )
        self.service.create_conversation(self.hp_ctx, "conv-1", "patientA", now=self.now)

        self.sent_notices: list[dict[str, str | None]] = []
        self.sent_reminders: list[dict[str, str | int | None]] = []
        self.service._send_unread_message_notice = lambda **kwargs: self.sent_notices.append(kwargs)  # type: ignore[method-assign]
        self.service._send_unread_message_reminder = lambda **kwargs: self.sent_reminders.append(
            kwargs
        )  # type: ignore[method-assign]

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _state_row(self) -> dict[str, object] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT recipient_actor_id, last_seen_at, first_unseen_at, notification_sent_at, reminder_stage, last_reminder_at
                FROM conversation_notification_states
                WHERE tenant_id = ? AND conversation_id = ?
                ORDER BY recipient_actor_id ASC
                LIMIT 1
                """,
                ("tenantA", "conv-1"),
            ).fetchone()
        return dict(row) if row is not None else None

    def _add_message_and_notify(
        self,
        *,
        ctx: RequestContext,
        message_id: str,
        body: str,
        at: datetime,
        online_actor_ids: set[str] | None = None,
    ) -> None:
        self.service.add_message(ctx, "conv-1", message_id, body, now=at)
        self.service.handle_new_message_notifications(
            tenant_id="tenantA",
            conversation_id="conv-1",
            sender_id=ctx.actor_id,
            created_at=self.service._to_iso(at),
            online_actor_ids=online_actor_ids,
        )

    def test_first_mail_rule_sends_only_one_notice_until_conversation_is_read(self) -> None:
        self._add_message_and_notify(
            ctx=self.hp_ctx,
            message_id="msg-1",
            body="Hallo",
            at=self.now,
        )
        self._add_message_and_notify(
            ctx=self.hp_ctx,
            message_id="msg-2",
            body="Noch eine Nachricht",
            at=self.now + timedelta(minutes=1),
        )

        self.assertEqual(len(self.sent_notices), 1)
        self.assertEqual(self.sent_notices[0]["to_email"], "patient@heilkom.local")

    def test_mark_conversation_read_resets_notification_cycle(self) -> None:
        self._add_message_and_notify(
            ctx=self.hp_ctx,
            message_id="msg-1",
            body="Hallo",
            at=self.now,
        )

        result = self.service.mark_conversation_read(
            self.patient_ctx,
            "conv-1",
            now=self.now + timedelta(minutes=2),
        )
        state = self._state_row()

        self.assertEqual(result["conversationId"], "conv-1")
        self.assertEqual(result["messageIds"], ["msg-1"])
        self.assertIsNotNone(state)
        assert state is not None
        self.assertIsNone(state["first_unseen_at"])
        self.assertIsNone(state["notification_sent_at"])
        self.assertIsNotNone(state["last_seen_at"])

        self._add_message_and_notify(
            ctx=self.hp_ctx,
            message_id="msg-2",
            body="Neue Runde",
            at=self.now + timedelta(minutes=3),
        )
        self.assertEqual(len(self.sent_notices), 2)

    def test_reminders_escalate_after_3_7_7_days(self) -> None:
        self._add_message_and_notify(
            ctx=self.hp_ctx,
            message_id="msg-1",
            body="Hallo",
            at=self.now,
        )

        self.assertEqual(
            self.service.run_notification_reminder_job(now=self.now + timedelta(days=2))["sent"], 0
        )
        self.assertEqual(
            self.service.run_notification_reminder_job(now=self.now + timedelta(days=3))["sent"], 1
        )
        self.assertEqual(
            self.service.run_notification_reminder_job(now=self.now + timedelta(days=10))["sent"], 1
        )
        self.assertEqual(
            self.service.run_notification_reminder_job(now=self.now + timedelta(days=17))["sent"], 1
        )
        self.assertEqual(
            self.service.run_notification_reminder_job(now=self.now + timedelta(days=24))["sent"], 0
        )

        self.assertEqual([item["reminder_number"] for item in self.sent_reminders], [1, 2, 3])

    def test_no_notice_is_sent_while_recipient_is_online(self) -> None:
        self._add_message_and_notify(
            ctx=self.hp_ctx,
            message_id="msg-1",
            body="Hallo",
            at=self.now,
            online_actor_ids={"patientA"},
        )

        self.assertEqual(self.sent_notices, [])

    def test_patient_message_notifies_practitioner(self) -> None:
        self._add_message_and_notify(
            ctx=self.patient_ctx,
            message_id="msg-1",
            body="Ich habe eine Frage",
            at=self.now,
        )

        self.assertEqual(len(self.sent_notices), 1)
        self.assertEqual(self.sent_notices[0]["to_email"], "test@heilkom.local")


if __name__ == "__main__":
    unittest.main()
