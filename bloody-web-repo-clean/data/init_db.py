"""Database creation, migrations and seed data.

Owner: the data part. Runs once at startup (see app.py) and turns an empty
database into a usable one: tables, blood types, the bundled network
dataset, the bootstrap admin accounts and the small additive migrations.
"""
import logging
import sqlite3
from pathlib import Path

from werkzeug.security import generate_password_hash

import config
from data.db import _execute_script, _insert_id, get_db

DATABASE_DIR = Path(__file__).resolve().parent / "database"
logger = logging.getLogger(__name__)


def _insert_many(connection, query, rows, column_count, returning=False):
    rows = list(rows)
    if not rows:
        return []

    placeholders = "(" + ", ".join("?" for _ in range(column_count)) + ")"
    query = query.format(", ".join(placeholders for _ in rows))
    parameters = tuple(value for row in rows for value in row)
    cursor = connection.execute(query, parameters)
    return cursor.fetchall() if returning else []


def _existing_id_map(connection, table, id_column, key_column, keys):
    keys = list(dict.fromkeys(keys))
    if not keys:
        return {}

    placeholders = ", ".join("?" for _ in keys)
    rows = connection.execute(
        "SELECT {} AS id, {} AS value FROM {} WHERE {} IN ({})".format(
            id_column, key_column, table, key_column, placeholders
        ),
        keys,
    )
    return {row["value"]: row["id"] for row in rows}


def _sync_production_admin_accounts(connection, accounts):
    for username, password in accounts.items():
        if username == config.ADMIN_USERNAME:
            raise RuntimeError(
                "An additional admin username cannot match ADMIN_USERNAME."
            )

        password_hash = generate_password_hash(password)
        existing = connection.execute(
            "SELECT user_id FROM Users WHERE username = ?",
            (username,),
        ).fetchone()
        if existing is None:
            _insert_id(
                connection,
                """
                INSERT INTO Users
                    (bank_id, hospital_id, username, password_hash,
                     role, account_status)
                VALUES (NULL, NULL, ?, ?, 'System_Admin', 'Approved')
                """,
                (username, password_hash),
                "user_id",
            )
        else:
            connection.execute(
                """
                UPDATE Users
                SET bank_id = NULL, hospital_id = NULL, password_hash = ?,
                    role = 'System_Admin', account_status = 'Approved'
                WHERE user_id = ?
                """,
                (password_hash, existing["user_id"]),
            )


def _ensure_app_migrations_table(connection):
    timestamp_default = (
        "CURRENT_TIMESTAMP::text" if config.IS_POSTGRES else "CURRENT_TIMESTAMP"
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS App_Migrations (
            migration_key TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT {}
        )
        """.format(timestamp_default)
    )


def _migrate_database(connection):
    for table in ("Hospitals", "Banks"):
        if config.IS_POSTGRES:
            columns = {
                row["column_name"]
                for row in connection.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = current_schema() AND table_name = ?",
                    (table.lower(),),
                )
            }
        else:
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info({})".format(table))
            }
        if "phone" not in columns:
            connection.execute("ALTER TABLE {} ADD COLUMN phone TEXT".format(table))

    if config.IS_POSTGRES:
        columns = {
            row["column_name"]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = ?",
                ("requests",),
            )
        }
    else:
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(Requests)")
        }
    request_columns = {
        "urgency": "TEXT NOT NULL DEFAULT 'routine'",
        "contact_phone": "TEXT",
        "notes": "TEXT",
    }
    for name, definition in request_columns.items():
        if name not in columns:
            connection.execute(
                "ALTER TABLE Requests ADD COLUMN {} {}".format(name, definition)
            )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_requests_hospital_date "
        "ON Requests (hospital_id, request_date)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_requests_status_date "
        "ON Requests (status, request_date)"
    )
    if config.IS_POSTGRES:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS Password_Reset_Codes (
                reset_id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES Users(user_id) ON DELETE CASCADE,
                code_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                used INTEGER NOT NULL DEFAULT 0
            )
            """
        )
    else:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS Password_Reset_Codes (
                reset_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES Users(user_id) ON DELETE CASCADE,
                code_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                used INTEGER NOT NULL DEFAULT 0
            )
            """
        )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_password_reset_user_created "
        "ON Password_Reset_Codes (user_id, created_at)"
    )
    _ensure_app_migrations_table(connection)
    if config.IS_POSTGRES:
        transfer_status_migration = connection.execute(
            "SELECT migration_key FROM App_Migrations "
            "WHERE migration_key = ?",
            ("transfers_allow_seed_statuses_v1",),
        ).fetchone()
        if transfer_status_migration is None:
            status_constraints = connection.execute(
                """
                SELECT conname
                FROM pg_constraint
                WHERE conrelid = 'transfers'::regclass
                  AND contype = 'c'
                  AND pg_get_constraintdef(oid) ILIKE '%status%'
                """
            )
            for constraint in status_constraints:
                constraint_name = constraint["conname"].replace('"', '""')
                connection.execute(
                    'ALTER TABLE Transfers DROP CONSTRAINT "{}"'.format(
                        constraint_name
                    )
                )
            connection.execute(
                """
                ALTER TABLE Transfers
                ADD CONSTRAINT transfers_status_check
                CHECK (status IN (
                    'Pending', 'Approved', 'Completed', 'Cancelled', 'Rejected'
                ))
                """
            )
            connection.execute(
                "INSERT INTO App_Migrations (migration_key) VALUES (?)",
                ("transfers_allow_seed_statuses_v1",),
            )


def _remove_registered_personal_organizations(connection):
    bank_names = (
        "حبيبة السيد محمد حسان",
        "habiba elsayed mohamed",
        "test center 2026",
        "zero center test",
    )
    personal_name_patterns = ("%hosam%", "%محمد%", "%yo%")

    for hospital in connection.execute(
        "SELECT hospital_id FROM Hospitals "
        "WHERE LOWER(hospital_name) IN (?, ?, ?, ?, ?) "
        "OR LOWER(hospital_name) LIKE ? OR LOWER(hospital_name) LIKE ? "
        "OR LOWER(hospital_name) LIKE ?",
        (
            "habiba fawzy",
            "حبيبة فوزي",
            "habeba fawzy",
            "habiba",
            "habeba",
            *personal_name_patterns,
        ),
    ).fetchall():
        hospital_id = hospital["hospital_id"]
        connection.execute(
            "DELETE FROM Transfers WHERE to_hospital = ?", (hospital_id,)
        )
        connection.execute(
            "DELETE FROM Requests WHERE hospital_id = ?", (hospital_id,)
        )
        connection.execute(
            "DELETE FROM Hospital_Stock WHERE hospital_id = ?", (hospital_id,)
        )
        connection.execute(
            "DELETE FROM Users WHERE hospital_id = ?", (hospital_id,)
        )
        connection.execute(
            "DELETE FROM Hospitals WHERE hospital_id = ?", (hospital_id,)
        )

    for bank in connection.execute(
        "SELECT bank_id FROM Banks "
        "WHERE LOWER(bank_name) IN (?, ?, ?, ?) "
        "OR LOWER(bank_name) LIKE ? OR LOWER(bank_name) LIKE ? "
        "OR LOWER(bank_name) LIKE ?",
        (*bank_names, *personal_name_patterns),
    ).fetchall():
        bank_id = bank["bank_id"]
        connection.execute(
            "DELETE FROM Transfers WHERE from_bank = ? OR to_bank = ?",
            (bank_id, bank_id),
        )
        connection.execute(
            "DELETE FROM Requests WHERE accepted_by = ?", (bank_id,)
        )
        connection.execute(
            "DELETE FROM Bank_Stock WHERE bank_id = ?", (bank_id,)
        )
        connection.execute(
            "DELETE FROM Users WHERE bank_id = ?", (bank_id,)
        )
        connection.execute(
            "DELETE FROM Banks WHERE bank_id = ?", (bank_id,)
        )


def _import_full_dataset(connection):
    _ensure_app_migrations_table(connection)
    migration_key = "blood_bank_full_dataset_v2_kaggle_egypt"
    applied = connection.execute(
        "SELECT migration_key FROM App_Migrations WHERE migration_key = ?",
        (migration_key,),
    ).fetchone()
    if applied is not None:
        return

    source = sqlite3.connect(":memory:")
    source.row_factory = sqlite3.Row
    try:
        source.executescript(
            (DATABASE_DIR / "blood_bank_full.sql").read_text(
                encoding="utf-8"
            )
        )

        bank_rows = list(
            source.execute(
                "SELECT bank_id, bank_name, city, address, phone FROM Banks"
            )
        )
        bank_ids_by_name = _existing_id_map(
            connection,
            "Banks",
            "bank_id",
            "bank_name",
            [bank["bank_name"] for bank in bank_rows],
        )
        missing_banks = {}
        for bank in bank_rows:
            if bank["bank_name"] not in bank_ids_by_name:
                missing_banks.setdefault(bank["bank_name"], bank)
        inserted_banks = _insert_many(
            connection,
            "INSERT INTO Banks (bank_name, city, address, phone) "
            "VALUES {} RETURNING bank_id, bank_name",
            [
                (bank["bank_name"], bank["city"], bank["address"], bank["phone"])
                for bank in missing_banks.values()
            ],
            4,
            returning=True,
        )
        bank_ids_by_name.update(
            {row["bank_name"]: row["bank_id"] for row in inserted_banks}
        )
        bank_ids = {
            bank["bank_id"]: bank_ids_by_name[bank["bank_name"]]
            for bank in bank_rows
        }

        hospital_rows = list(
            source.execute(
                "SELECT hospital_id, hospital_name, city, address, phone FROM Hospitals"
            )
        )
        hospital_ids_by_name = _existing_id_map(
            connection,
            "Hospitals",
            "hospital_id",
            "hospital_name",
            [hospital["hospital_name"] for hospital in hospital_rows],
        )
        missing_hospitals = {}
        for hospital in hospital_rows:
            if hospital["hospital_name"] not in hospital_ids_by_name:
                missing_hospitals.setdefault(hospital["hospital_name"], hospital)
        inserted_hospitals = _insert_many(
            connection,
            "INSERT INTO Hospitals (hospital_name, city, address, phone) "
            "VALUES {} RETURNING hospital_id, hospital_name",
            [
                (
                    hospital["hospital_name"],
                    hospital["city"],
                    hospital["address"],
                    hospital["phone"],
                )
                for hospital in missing_hospitals.values()
            ],
            4,
            returning=True,
        )
        hospital_ids_by_name.update(
            {row["hospital_name"]: row["hospital_id"] for row in inserted_hospitals}
        )
        hospital_ids = {
            hospital["hospital_id"]: hospital_ids_by_name[hospital["hospital_name"]]
            for hospital in hospital_rows
        }

        blood_type_rows = list(
            source.execute("SELECT type_id, type_name FROM Blood_Types")
        )
        blood_type_ids_by_name = _existing_id_map(
            connection,
            "Blood_Types",
            "type_id",
            "type_name",
            [blood_type["type_name"] for blood_type in blood_type_rows],
        )
        missing_blood_types = {
            blood_type["type_name"]: blood_type
            for blood_type in blood_type_rows
            if blood_type["type_name"] not in blood_type_ids_by_name
        }
        inserted_blood_types = _insert_many(
            connection,
            "INSERT INTO Blood_Types (type_name) VALUES {} "
            "RETURNING type_id, type_name",
            [(blood_type["type_name"],) for blood_type in missing_blood_types.values()],
            1,
            returning=True,
        )
        blood_type_ids_by_name.update(
            {row["type_name"]: row["type_id"] for row in inserted_blood_types}
        )
        blood_type_ids = {
            blood_type["type_id"]: blood_type_ids_by_name[blood_type["type_name"]]
            for blood_type in blood_type_rows
        }

        system_admin = connection.execute(
            "SELECT user_id FROM Users WHERE role = 'System_Admin' "
            "ORDER BY user_id LIMIT 1"
        ).fetchone()
        user_ids = {}
        user_rows = list(
            source.execute(
                """
                SELECT user_id, bank_id, hospital_id, username, role,
                       account_status, created_at
                FROM Users
                """
            )
        )
        usernames = [
            user["username"] for user in user_rows if user["role"] != "System_Admin"
        ]
        user_ids_by_username = _existing_id_map(
            connection, "Users", "user_id", "username", usernames
        )
        missing_users = []
        for user in user_rows:
            if user["role"] == "System_Admin":
                if system_admin is not None:
                    user_ids[user["user_id"]] = system_admin["user_id"]
                continue

            if user["username"] not in user_ids_by_username:
                bank_id = bank_ids.get(user["bank_id"])
                hospital_id = hospital_ids.get(user["hospital_id"])
                if user["role"] == "Bank_Staff" and bank_id is None:
                    raise RuntimeError(
                        "A seeded bank account references a missing bank."
                    )
                if user["role"] == "Hospital_Staff" and hospital_id is None:
                    raise RuntimeError(
                        "A seeded hospital account references a missing hospital."
                    )
                missing_users.append(
                    (
                        bank_id,
                        hospital_id,
                        user["username"],
                        generate_password_hash(config.STAFF_PASSWORD),
                        user["role"],
                        user["account_status"],
                        user["created_at"],
                    )
                )
        inserted_users = _insert_many(
            connection,
            """
            INSERT INTO Users
                (bank_id, hospital_id, username, password_hash,
                 role, account_status, created_at)
            VALUES {} RETURNING user_id, username
            """,
            missing_users,
            7,
            returning=True,
        )
        user_ids_by_username.update(
            {row["username"]: row["user_id"] for row in inserted_users}
        )
        for user in user_rows:
            if user["role"] != "System_Admin":
                user_ids[user["user_id"]] = user_ids_by_username[user["username"]]

        for donor in source.execute(
            "SELECT donor_name, phone FROM Donors"
        ):
            if donor["phone"] is None:
                existing = connection.execute(
                    "SELECT donor_id FROM Donors "
                    "WHERE donor_name = ? AND phone IS NULL LIMIT 1",
                    (donor["donor_name"],),
                ).fetchone()
            else:
                existing = connection.execute(
                    "SELECT donor_id FROM Donors "
                    "WHERE donor_name = ? AND phone = ? LIMIT 1",
                    (donor["donor_name"], donor["phone"]),
                ).fetchone()
            if existing is None:
                connection.execute(
                    "INSERT INTO Donors (donor_name, phone) VALUES (?, ?)",
                    (donor["donor_name"], donor["phone"]),
                )

        bank_stock_rows = [
            (
                bank_ids[stock["bank_id"]],
                blood_type_ids[stock["type_id"]],
                stock["quantity"],
            )
            for stock in source.execute(
                "SELECT bank_id, type_id, quantity FROM Bank_Stock"
            )
        ]
        _insert_many(
            connection,
            "INSERT INTO Bank_Stock (bank_id, type_id, quantity) VALUES {} "
            "ON CONFLICT (bank_id, type_id) DO NOTHING",
            bank_stock_rows,
            3,
        )

        hospital_stock_rows = [
            (
                hospital_ids[stock["hospital_id"]],
                blood_type_ids[stock["type_id"]],
                stock["quantity"],
            )
            for stock in source.execute(
                "SELECT hospital_id, type_id, quantity FROM Hospital_Stock"
            )
        ]
        _insert_many(
            connection,
            "INSERT INTO Hospital_Stock (hospital_id, type_id, quantity) VALUES {} "
            "ON CONFLICT (hospital_id, type_id) DO NOTHING",
            hospital_stock_rows,
            3,
        )

        transfer_rows = []
        skipped_transfers = 0
        for transfer in source.execute(
            """
            SELECT request_id, from_bank, to_bank, to_hospital, type_id,
                   created_by, quantity, status, created_at
            FROM Transfers
            """
        ):
            created_by = user_ids.get(transfer["created_by"])
            if created_by is None:
                skipped_transfers += 1
                continue
            transfer_rows.append(
                (
                    transfer["request_id"],
                    bank_ids[transfer["from_bank"]],
                    bank_ids.get(transfer["to_bank"]),
                    hospital_ids.get(transfer["to_hospital"]),
                    blood_type_ids[transfer["type_id"]],
                    created_by,
                    transfer["quantity"],
                    transfer["status"],
                    transfer["created_at"],
                )
            )
        if skipped_transfers:
            logger.warning(
                "Deferred bundled transfer import for %s row(s) because their "
                "creator account is not configured.",
                skipped_transfers,
            )
        else:
            _insert_many(
                connection,
                """
                INSERT INTO Transfers
                    (request_id, from_bank, to_bank, to_hospital, type_id,
                     created_by, quantity, status, created_at)
                VALUES {}
                """,
                transfer_rows,
                9,
            )
            connection.execute(
                "INSERT INTO App_Migrations (migration_key) VALUES (?)",
                (migration_key,),
            )
    finally:
        source.close()


def init_db():
    connection = get_db()
    try:
        schema_path = DATABASE_DIR / (
            "schema_postgres.sql" if config.IS_POSTGRES else "schema.sql"
        )
        full_sql_path = DATABASE_DIR / "blood_bank_full.sql"

        if config.IS_POSTGRES:
            connection.execute("SELECT pg_advisory_xact_lock(1539026741)")
            has_users_table = connection.execute(
                "SELECT to_regclass('users') AS table_name"
            ).fetchone()["table_name"]
        else:
            has_users_table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Users'"
            ).fetchone()
        is_new_database = has_users_table is None

        if is_new_database:
            if not config.IS_PRODUCTION and not config.IS_POSTGRES and full_sql_path.exists():
                _execute_script(
                    connection,
                    full_sql_path.read_text(encoding="utf-8"),
                )
            else:
                _execute_script(
                    connection,
                    schema_path.read_text(encoding="utf-8"),
                )
                seed_path = DATABASE_DIR / (
                    "seed_postgres.sql" if config.IS_POSTGRES else "seed.sql"
                )
                _execute_script(
                    connection,
                    seed_path.read_text(encoding="utf-8"),
                )

        if not config.IS_PRODUCTION:
            admin = connection.execute(
                "SELECT user_id, role FROM Users WHERE username = ?",
                (config.ADMIN_USERNAME,),
            ).fetchone()
            if admin is not None and admin["role"] != "System_Admin":
                raise RuntimeError(
                    "ADMIN_USERNAME is already assigned to a non-admin account."
                )
            if admin is None:
                admin = connection.execute(
                    "SELECT user_id, role FROM Users WHERE role = 'System_Admin' "
                    "ORDER BY user_id LIMIT 1"
                ).fetchone()
                if admin is not None:
                    connection.execute(
                        "UPDATE Users SET username = ? WHERE user_id = ?",
                        (config.ADMIN_USERNAME, admin["user_id"]),
                    )
                else:
                    admin_id = _insert_id(
                        connection,
                        """
                        INSERT INTO Users
                            (bank_id, hospital_id, username, password_hash, role, account_status)
                        VALUES (NULL, NULL, ?, ?, 'System_Admin', 'Approved')
                        """,
                        (config.ADMIN_USERNAME, generate_password_hash(config.ADMIN_PASSWORD)),
                        "user_id",
                    )
                    admin = {"user_id": admin_id}

            connection.execute(
                "UPDATE Users SET password_hash = ? WHERE user_id = ?",
                (generate_password_hash(config.ADMIN_PASSWORD), admin["user_id"]),
            )
        if (
            config.IS_POSTGRES
            and config.IS_PRODUCTION
            and any(config.PRODUCTION_ADMIN_PASSWORDS.values())
        ):
            _sync_production_admin_accounts(connection, config.PRODUCTION_ADMIN_PASSWORDS)
        connection.execute(
            "UPDATE Users SET password_hash = ? "
            "WHERE role IN ('Bank_Staff', 'Hospital_Staff') AND username NOT LIKE ?",
            (generate_password_hash(config.STAFF_PASSWORD), "%@%"),
        )

        if not config.IS_PRODUCTION and not config.IS_POSTGRES:
            first_bank = connection.execute(
                "SELECT bank_id FROM Banks ORDER BY bank_id LIMIT 1"
            ).fetchone()
            first_hospital = connection.execute(
                "SELECT hospital_id FROM Hospitals ORDER BY hospital_id LIMIT 1"
            ).fetchone()
            bank_id = first_bank["bank_id"] if first_bank is not None else None
            hospital_id = (
                first_hospital["hospital_id"] if first_hospital is not None else None
            )
            for username, (password, role) in config.DEMO_ACCOUNTS.items():
                user = connection.execute(
                    "SELECT user_id FROM Users WHERE username = ?",
                    (username,),
                ).fetchone()
                role_bank_id = bank_id if role == "Bank_Staff" else None
                role_hospital_id = hospital_id if role == "Hospital_Staff" else None
                if user is None:
                    connection.execute(
                        """
                        INSERT INTO Users
                            (bank_id, hospital_id, username, password_hash, role, account_status)
                        VALUES (?, ?, ?, ?, ?, 'Approved')
                        """,
                        (
                            role_bank_id,
                            role_hospital_id,
                            username,
                            generate_password_hash(password),
                            role,
                        ),
                    )
                else:
                    connection.execute(
                        """
                        UPDATE Users
                        SET password_hash = ?, role = ?, bank_id = ?, hospital_id = ?,
                            account_status = 'Approved'
                        WHERE user_id = ?
                        """,
                        (
                            generate_password_hash(password),
                            role,
                            role_bank_id,
                            role_hospital_id,
                            user["user_id"],
                        ),
                    )

        _migrate_database(connection)
        _remove_registered_personal_organizations(connection)
        if config.IS_POSTGRES:
            _import_full_dataset(connection)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
