from __future__ import annotations

import pathlib
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from heilkom.db import Database


class DbMigrationsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = f"{self.temp_dir.name}/legacy.sqlite"

        # Simulate a legacy DB where invitations exists but lacks patient_id.
        conn = sqlite3.connect(self.db_path)
        try:
            conn.executescript(
                """
                CREATE TABLE invitations (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    patient_email TEXT NOT NULL,
                    patient_display_name TEXT,
                    token_hash TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked_at TEXT
                );
                """
            )
            conn.commit()
        finally:
            conn.close()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_migration_adds_patient_id_and_records_version(self) -> None:
        _ = Database(self.db_path)

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(invitations)").fetchall()}
            self.assertIn("patient_id", cols)

            user_cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
            self.assertIn("display_name", user_cols)

            versions = [int(row["version"]) for row in conn.execute("SELECT version FROM schema_migrations").fetchall()]
            self.assertIn(1, versions)
            self.assertIn(8, versions)
            self.assertGreaterEqual(max(versions, default=0), 8)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
