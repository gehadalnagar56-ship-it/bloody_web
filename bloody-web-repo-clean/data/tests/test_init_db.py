import sqlite3
import unittest

import config
from data.init_db import DATABASE_DIR, _import_full_dataset


class ImportFullDatasetTests(unittest.TestCase):
    def setUp(self):
        self.previous_is_postgres = config.IS_POSTGRES
        self.previous_staff_password = config.STAFF_PASSWORD
        config.IS_POSTGRES = False
        config.STAFF_PASSWORD = "test-staff-password"

        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(
            (DATABASE_DIR / "schema.sql").read_text(encoding="utf-8")
        )

    def tearDown(self):
        self.connection.close()
        config.IS_POSTGRES = self.previous_is_postgres
        config.STAFF_PASSWORD = self.previous_staff_password

    def test_defers_transfers_until_system_admin_exists(self):
        with self.assertLogs("data.init_db", level="WARNING") as logs:
            _import_full_dataset(self.connection)
            _import_full_dataset(self.connection)

        self.assertIn("Deferred bundled transfer import", logs.output[0])
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM Banks").fetchone()[0],
            36,
        )
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM Hospitals").fetchone()[0],
            38,
        )
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM Users").fetchone()[0],
            28,
        )
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM Transfers").fetchone()[0],
            0,
        )
        self.connection.execute(
            """
            INSERT INTO Users (username, password_hash, role, account_status)
            VALUES ('test-admin', 'hash', 'System_Admin', 'Approved')
            """
        )
        _import_full_dataset(self.connection)
        _import_full_dataset(self.connection)

        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM Transfers").fetchone()[0],
            12,
        )
        self.assertIsNotNone(
            self.connection.execute(
                "SELECT migration_key FROM App_Migrations "
                "WHERE migration_key = ?",
                ("blood_bank_full_dataset_v2_kaggle_egypt",),
            ).fetchone()
        )


if __name__ == "__main__":
    unittest.main()
