from __future__ import annotations

import os
import pathlib
import sys
import unittest
import logging
import json
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import heilkom.worker as worker


class WorkerRuntimeTests(unittest.TestCase):
    def test_json_log_formatter_outputs_structured_payload(self) -> None:
        formatter = worker._JsonLogFormatter()
        record = logging.LogRecord(
            name="heilkom.worker",
            level=logging.INFO,
            pathname=__file__,
            lineno=12,
            msg="retention worker run completed",
            args=(),
            exc_info=None,
        )
        record.event = "retention_worker_run"
        record.deleted_conversations = 1
        record.deleted_record_entries = 2
        record.deleted_users = 3
        record.executed_at = "2026-02-18T12:00:00+00:00"
        parsed = json.loads(formatter.format(record))
        self.assertEqual(parsed["event"], "retention_worker_run")
        self.assertEqual(parsed["deleted_conversations"], 1)
        self.assertEqual(parsed["deleted_record_entries"], 2)
        self.assertEqual(parsed["deleted_users"], 3)

    def test_production_requires_data_at_rest_mode(self) -> None:
        previous_env = os.getenv("HEILKOM_ENV")
        previous_mode = os.getenv("HEILKOM_DATA_AT_REST_MODE")
        os.environ["HEILKOM_ENV"] = "production"
        os.environ.pop("HEILKOM_DATA_AT_REST_MODE", None)
        try:
            with self.assertRaises(RuntimeError):
                worker._ensure_runtime_guards()
        finally:
            if previous_env is None:
                os.environ.pop("HEILKOM_ENV", None)
            else:
                os.environ["HEILKOM_ENV"] = previous_env
            if previous_mode is None:
                os.environ.pop("HEILKOM_DATA_AT_REST_MODE", None)
            else:
                os.environ["HEILKOM_DATA_AT_REST_MODE"] = previous_mode

    def test_run_forever_recovers_after_exception_and_stops_on_signal(self) -> None:
        handlers: dict[int, object] = {}
        run_results = [
            RuntimeError("temporary failure"),
            {"deletedConversations": 0, "deletedRecordEntries": 0, "deletedUsers": 0, "executedAt": "now"},
        ]
        call_count = {"runs": 0}

        def fake_signal(sig: int, handler: object) -> object:
            handlers[sig] = handler
            return handler

        def fake_run_once(_dsn: str) -> dict[str, object]:
            call_count["runs"] += 1
            value = run_results.pop(0)
            if isinstance(value, Exception):
                raise value
            return value

        def fake_sleep(_seconds: int) -> None:
            # Request graceful shutdown after the second loop.
            if call_count["runs"] >= 2:
                sigterm_handler = handlers.get(worker.signal.SIGTERM)
                if callable(sigterm_handler):
                    sigterm_handler(worker.signal.SIGTERM, None)

        with patch.object(worker.signal, "signal", side_effect=fake_signal):
            with patch.object(worker.signal, "getsignal", return_value=worker.signal.SIG_DFL):
                with patch.object(worker, "run_once", side_effect=fake_run_once):
                    with patch.object(worker.time, "sleep", side_effect=fake_sleep):
                        worker.run_forever("db", 1)

        self.assertGreaterEqual(call_count["runs"], 2)


if __name__ == "__main__":
    unittest.main()
