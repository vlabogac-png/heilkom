from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from heilkom.db import Database, _translate_sqlite_to_postgres_query


class DatabaseTranslationTests(unittest.TestCase):
    def test_backend_detection(self) -> None:
        self.assertEqual(Database._detect_backend("heilkom.db"), "sqlite")
        self.assertEqual(Database._detect_backend("postgresql://user:pass@db/heilkom"), "postgres")

    def test_placeholder_translation(self) -> None:
        query = "SELECT * FROM conversations WHERE id = ? AND tenant_id = ?"
        translated = _translate_sqlite_to_postgres_query(query)
        self.assertEqual(
            translated,
            "SELECT * FROM conversations WHERE id = %s AND tenant_id = %s",
        )

    def test_insert_or_ignore_translation(self) -> None:
        query = "INSERT OR IGNORE INTO retention_tasks (id, tenant_id) VALUES (?, ?)"
        translated = _translate_sqlite_to_postgres_query(query)
        self.assertEqual(
            translated,
            "INSERT INTO retention_tasks (id, tenant_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
        )


if __name__ == "__main__":
    unittest.main()
