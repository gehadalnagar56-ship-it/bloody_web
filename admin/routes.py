"""The admin part: the console a System_Admin uses.

Endpoints owned here:

    GET  /admin                                 the page
    GET  /api/admin/dashboard                   organizations, pending accounts, requests, donors
    POST /api/admin/users/<user_id>/<action>    approve or reject a pending account
"""
from pathlib import Path

from flask import Blueprint, jsonify, send_from_directory

from data.db import get_db
from login.auth import ADMIN_ROLE, api_role, page_role

PAGES_DIR = Path(__file__).resolve().parent / "pages"

bp = Blueprint("admin", __name__, static_folder="static", static_url_path="/static/admin")


@bp.get("/admin")
@page_role(ADMIN_ROLE)
def admin_page():
    return send_from_directory(PAGES_DIR, "admin.html")


@bp.get("/api/admin/dashboard")
@api_role(ADMIN_ROLE, message="Administrator access required.")
def admin_dashboard():
    connection = get_db()
    try:
        organizations = connection.execute(
            """
            SELECT 'Hospital' AS type, hospital_id AS id, hospital_name AS name, city, address
            FROM Hospitals
            UNION ALL
            SELECT 'Donation Center' AS type, bank_id AS id, bank_name AS name, city, address
            FROM Banks
            """
        ).fetchall()
        pending_users = connection.execute(
            """
            SELECT u.user_id, u.username, u.role, u.account_status, u.created_at,
                   COALESCE(h.hospital_name, b.bank_name) AS organization_name,
                   COALESCE(h.phone, b.phone) AS phone
            FROM Users u
            LEFT JOIN Hospitals h ON h.hospital_id = u.hospital_id
            LEFT JOIN Banks b ON b.bank_id = u.bank_id
            WHERE u.account_status = 'Pending'
            ORDER BY u.created_at DESC
            """
        ).fetchall()
        requests = connection.execute(
            """
            SELECT r.request_id, h.hospital_name, bt.type_name, r.quantity,
                   r.urgency, r.request_date, r.status
            FROM Requests r
            JOIN Hospitals h ON h.hospital_id = r.hospital_id
            JOIN Blood_Types bt ON bt.type_id = r.type_id
            ORDER BY r.request_date DESC
            """
        ).fetchall()
        donors = connection.execute(
            "SELECT donor_id, donor_name, phone FROM Donors ORDER BY donor_id DESC"
        ).fetchall()
    finally:
        connection.close()

    return jsonify({
        "organizations": [dict(row) for row in organizations],
        "pendingUsers": [dict(row) for row in pending_users],
        "requests": [dict(row) for row in requests],
        "donors": [dict(row) for row in donors],
    })


@bp.post("/api/admin/users/<int:user_id>/<action>")
@api_role(ADMIN_ROLE, message="Administrator access required.")
def review_user(user_id, action):
    if action not in ("approve", "reject"):
        return jsonify({"ok": False, "message": "Invalid action."}), 400

    status = "Approved" if action == "approve" else "Rejected"
    connection = get_db()
    try:
        cursor = connection.execute(
            """
            UPDATE Users SET account_status = ?
            WHERE user_id = ? AND role IN ('Bank_Staff', 'Hospital_Staff')
              AND account_status = 'Pending'
            """,
            (status, user_id),
        )
        connection.commit()
    finally:
        connection.close()
    if cursor.rowcount == 0:
        return jsonify({"ok": False, "message": "User not found."}), 404
    return jsonify({"ok": True, "account_status": status})
