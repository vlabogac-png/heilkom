from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from heilkom.service import HeilKomService


class _DeadlockError(Exception):
    sqlstate = "40P01"


class _SerializationError(Exception):
    sqlstate = "40001"


class _UniqueViolationError(Exception):
    sqlstate = "23505"


class _FakeConnection:
    def __init__(self, state: dict[str, int]):
        self._state = state

    def __enter__(self) -> "_FakeConnection":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False

    def commit(self) -> None:
        self._state["commits"] += 1


class _FakeDb:
    def __init__(self, backend: str = "postgres"):
        self.backend = backend
        self.state = {"connect_calls": 0, "commits": 0}

    def connect(self) -> _FakeConnection:
        self.state["connect_calls"] += 1
        return _FakeConnection(self.state)


class ServiceWriteRetryTests(unittest.TestCase):
    def test_retries_deadlock_once_then_succeeds(self) -> None:
        db = _FakeDb(backend="postgres")
        service = HeilKomService(db)  # type: ignore[arg-type]

        attempts = {"count": 0}

        def operation(_conn: _FakeConnection) -> str:
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise _DeadlockError("deadlock")
            return "ok"

        result = service._run_write_operation(operation)

        self.assertEqual(result, "ok")
        self.assertEqual(attempts["count"], 2)
        self.assertEqual(db.state["connect_calls"], 2)
        self.assertEqual(db.state["commits"], 1)

    def test_retries_serialization_failure_then_succeeds(self) -> None:
        db = _FakeDb(backend="postgres")
        service = HeilKomService(db)  # type: ignore[arg-type]

        attempts = {"count": 0}

        def operation(_conn: _FakeConnection) -> str:
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise _SerializationError("serialization")
            return "ok"

        result = service._run_write_operation(operation)

        self.assertEqual(result, "ok")
        self.assertEqual(attempts["count"], 2)

    def test_non_retryable_postgres_error_not_retried(self) -> None:
        db = _FakeDb(backend="postgres")
        service = HeilKomService(db)  # type: ignore[arg-type]

        attempts = {"count": 0}

        def operation(_conn: _FakeConnection) -> str:
            attempts["count"] += 1
            raise _UniqueViolationError("unique")

        with self.assertRaises(_UniqueViolationError):
            service._run_write_operation(operation)

        self.assertEqual(attempts["count"], 1)
        self.assertEqual(db.state["connect_calls"], 1)

    def test_sqlite_never_retries_on_sqlstate_errors(self) -> None:
        db = _FakeDb(backend="sqlite")
        service = HeilKomService(db)  # type: ignore[arg-type]

        attempts = {"count": 0}

        def operation(_conn: _FakeConnection) -> str:
            attempts["count"] += 1
            raise _DeadlockError("deadlock")

        with self.assertRaises(_DeadlockError):
            service._run_write_operation(operation)

        self.assertEqual(attempts["count"], 1)
        self.assertEqual(db.state["connect_calls"], 1)


if __name__ == "__main__":
    unittest.main()
