"""The login part: the public landing page and the account API.

Endpoints owned here:

    GET  /                     the landing page (sign in / register / reset)
    POST /api/login
    POST /api/logout
    POST /api/register
    GET  /api/session
    POST /api/password-reset/request
    POST /api/password-reset/confirm
"""
import hashlib
import hmac
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import (
    Blueprint,
    current_app,
    jsonify,
    request,
    send_from_directory,
    session,
)

import config
from data.db import DATABASE_INTEGRITY_ERRORS, _insert_id, get_db
from login import mail
from login.auth import (
    ADMIN_ROLE,
    BANK_ROLE,
    HOSPITAL_ROLE,
    hash_password,
    is_valid_phone,
    verify_password,
)

PAGES_DIR = Path(__file__).resolve().parent / "pages"

bp = Blueprint("login", __name__, static_folder="static", static_url_path="/static/login")

ROLE_PAGES = {
    HOSPITAL_ROLE: "/hospital",
    BANK_ROLE: "/donation-center",
    ADMIN_ROLE: "/admin",
}


@bp.get("/")
def index():
    return send_from_directory(PAGES_DIR, "index.html")


@bp.get("/index.html")
def index_alias():
    return send_from_directory(PAGES_DIR, "index.html")


@bp.post("/api/login")
def login():
    data = request.get_json(silent=True) or request.form
    username = str(
        data.get("username")
        or data.get("email")
        or ""
    ).strip()
    password = str(data.get("password") or "")
    # The tab a person clicked ("Hospital" / "Donation Center") is not used:
    # the account's own role decides where they land.

    connection = get_db()
    user = connection.execute(
        "SELECT * FROM Users WHERE username = ?",
        (username,),
    ).fetchone()
    connection.close()

    password_is_valid = user is not None and verify_password(
        user["password_hash"],
        password,
    )
    if user is None or not password_is_valid:
        return jsonify({"ok": False, "message": "Invalid username or password."}), 401
    if user["account_status"] != "Approved":
        return jsonify({"ok": False, "message": "This account is not approved yet."}), 403

    session.clear()
    session.permanent = True
    session["user_id"] = user["user_id"]
    session["username"] = user["username"]
    session["role"] = user["role"]

    return jsonify({
        "ok": True,
        "role": user["role"],
        "redirect": ROLE_PAGES.get(user["role"], "/"),
    })


@bp.post("/api/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@bp.post("/api/register")
def register():
    data = request.get_json(silent=True) or request.form
    name = str(data.get("name") or "").strip()
    username = str(data.get("email") or data.get("username") or "").strip()
    phone = str(data.get("phone") or "").strip()
    password = str(data.get("password") or "")
    role = str(data.get("role") or "")

    if role not in (HOSPITAL_ROLE, BANK_ROLE):
        return jsonify({"ok": False, "message": "Invalid account role."}), 400
    if not name or not username or len(username) > 50 or len(password) < 8:
        return jsonify({"ok": False, "message": "Complete all required fields. Passwords must be at least 8 characters."}), 400
    if not config.EMAIL_PATTERN.fullmatch(username):
        return jsonify({"ok": False, "message": "Enter a valid email address."}), 400
    if not is_valid_phone(phone) or len(phone) > 40:
        return jsonify({"ok": False, "message": "Enter a valid phone number."}), 400

    connection = get_db()
    try:
        if role == HOSPITAL_ROLE:
            hospital_id = _insert_id(
                connection,
                """
                INSERT INTO Hospitals (hospital_name, city, address, phone)
                VALUES (?, ?, ?, ?)
                """,
                (
                    name,
                    str(data.get("city") or "Not set"),
                    str(data.get("address") or ""),
                    phone,
                ),
                "hospital_id",
            )
            bank_id = None
            type_ids = connection.execute(
                "SELECT type_id FROM Blood_Types"
            ).fetchall()
            connection.executemany(
                """
                INSERT INTO Hospital_Stock (hospital_id, type_id, quantity)
                VALUES (?, ?, 0)
                """,
                [(hospital_id, blood_type["type_id"]) for blood_type in type_ids],
            )
        else:
            bank_id = _insert_id(
                connection,
                """
                INSERT INTO Banks (bank_name, city, address, phone)
                VALUES (?, ?, ?, ?)
                """,
                (
                    name,
                    str(data.get("city") or "Not set"),
                    str(data.get("address") or ""),
                    phone,
                ),
                "bank_id",
            )
            hospital_id = None
            type_ids = connection.execute(
                "SELECT type_id FROM Blood_Types"
            ).fetchall()
            connection.executemany(
                """
                INSERT INTO Bank_Stock (bank_id, type_id, quantity)
                VALUES (?, ?, 0)
                """,
                [(bank_id, blood_type["type_id"]) for blood_type in type_ids],
            )

        connection.execute(
            """
            INSERT INTO Users
                (bank_id, hospital_id, username, password_hash, role, account_status)
            VALUES (?, ?, ?, ?, ?, 'Pending')
            """,
            (
                bank_id,
                hospital_id,
                username,
                hash_password(password),
                role,
            ),
        )
        connection.commit()
    except DATABASE_INTEGRITY_ERRORS:
        connection.rollback()
        return jsonify({"ok": False, "message": "This username is already registered."}), 409
    finally:
        connection.close()

    return jsonify({"ok": True, "message": "Account created and waiting for approval."}), 201


@bp.get("/api/session")
def current_session():
    if "user_id" not in session:
        return jsonify({"authenticated": False})
    return jsonify({
        "authenticated": True,
        "user_id": session["user_id"],
        "username": session["username"],
        "role": session["role"],
    })


def _password_reset_code_hash(code):
    return hmac.new(
        str(current_app.secret_key).encode("utf-8"),
        code.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()


def _find_password_reset_user(connection, email):
    if config.ADMIN_RECOVERY_EMAIL and email == config.ADMIN_RECOVERY_EMAIL:
        admin = connection.execute(
            "SELECT user_id FROM Users WHERE role = 'System_Admin' "
            "ORDER BY user_id LIMIT 1"
        ).fetchone()
        if admin is not None:
            return admin
    return connection.execute(
        "SELECT user_id FROM Users WHERE LOWER(username) = ? LIMIT 1",
        (email,),
    ).fetchone()


@bp.post("/api/password-reset/request")
def request_password_reset():
    if not mail.is_configured():
        return jsonify({
            "ok": False,
            "message": "Password recovery is not available until email delivery is configured.",
        }), 503

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = request.form
    email = str(data.get("email") or "").strip().lower()
    if not config.EMAIL_PATTERN.fullmatch(email):
        return jsonify({"ok": False, "message": "Enter a valid email address."}), 400

    connection = get_db()
    try:
        user = _find_password_reset_user(connection, email)
        if user is None:
            return jsonify({
                "ok": True,
                "message": "If an account exists for that email, a reset code has been sent.",
            })

        now = datetime.now(timezone.utc)
        created_at = now.isoformat()
        expires_at = (now + timedelta(minutes=10)).isoformat()
        rate_limit_start = (now - timedelta(hours=1)).isoformat()
        recent_codes = connection.execute(
            "SELECT COUNT(*) AS code_count FROM Password_Reset_Codes "
            "WHERE user_id = ? AND created_at >= ?",
            (user["user_id"], rate_limit_start),
        ).fetchone()["code_count"]
        if recent_codes >= 3:
            return jsonify({
                "ok": True,
                "message": "If an account exists for that email, a reset code has been sent.",
            })

        code = "{:06d}".format(secrets.randbelow(1_000_000))
        connection.execute(
            "UPDATE Password_Reset_Codes SET used = 1 "
            "WHERE user_id = ? AND used = 0",
            (user["user_id"],),
        )
        reset_id = _insert_id(
            connection,
            """
            INSERT INTO Password_Reset_Codes
                (user_id, code_hash, created_at, expires_at, attempts, used)
            VALUES (?, ?, ?, ?, 0, 0)
            """,
            (
                user["user_id"],
                _password_reset_code_hash(code),
                created_at,
                expires_at,
            ),
            "reset_id",
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    try:
        mail.send_reset_code(email, code)
    except (OSError, smtplib.SMTPException):
        current_app.logger.exception(
            "Password reset email delivery failed for user_id=%s",
            user["user_id"],
        )
        connection = get_db()
        try:
            connection.execute(
                "UPDATE Password_Reset_Codes SET used = 1 WHERE reset_id = ?",
                (reset_id,),
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return jsonify({
            "ok": False,
            "message": "We could not send the reset code right now. Try again later.",
        }), 503

    return jsonify({
        "ok": True,
        "message": "If an account exists for that email, a reset code has been sent.",
    })


@bp.post("/api/password-reset/confirm")
def confirm_password_reset():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = request.form
    email = str(data.get("email") or "").strip().lower()
    code = str(data.get("code") or "").strip()
    new_password = str(data.get("new_password") or "")
    if (
        not config.EMAIL_PATTERN.fullmatch(email)
        or not code.isdigit()
        or len(code) != 6
        or len(new_password) < 8
        or len(new_password) > 128
    ):
        return jsonify({
            "ok": False,
            "message": "Enter a valid email, six-digit code, and password of at least 8 characters.",
        }), 400

    connection = get_db()
    try:
        user = _find_password_reset_user(connection, email)
        if user is None:
            return jsonify({
                "ok": False,
                "message": "The reset code is invalid or expired.",
            }), 400

        now = datetime.now(timezone.utc).isoformat()
        lock_clause = " FOR UPDATE" if config.IS_POSTGRES else ""
        reset = connection.execute(
            "SELECT reset_id, code_hash, attempts FROM Password_Reset_Codes "
            "WHERE user_id = ? AND used = 0 AND expires_at > ? "
            "ORDER BY created_at DESC, reset_id DESC LIMIT 1" + lock_clause,
            (user["user_id"], now),
        ).fetchone()
        if reset is None:
            return jsonify({
                "ok": False,
                "message": "The reset code is invalid or expired.",
            }), 400

        if not hmac.compare_digest(
            reset["code_hash"],
            _password_reset_code_hash(code),
        ):
            attempts = reset["attempts"] + 1
            connection.execute(
                "UPDATE Password_Reset_Codes SET attempts = ?, used = ? "
                "WHERE reset_id = ?",
                (attempts, 1 if attempts >= 5 else 0, reset["reset_id"]),
            )
            connection.commit()
            return jsonify({
                "ok": False,
                "message": "The reset code is invalid or expired.",
            }), 400

        connection.execute(
            "UPDATE Users SET password_hash = ? WHERE user_id = ?",
            (hash_password(new_password), user["user_id"]),
        )
        connection.execute(
            "UPDATE Password_Reset_Codes SET used = 1 "
            "WHERE user_id = ? AND used = 0",
            (user["user_id"],),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    return jsonify({"ok": True, "message": "Password reset successfully."})
