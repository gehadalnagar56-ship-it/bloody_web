"""The donation centre part: the desk a donation centre (blood bank) uses.

Endpoints owned here:

    GET    /donation-center                              the page
    GET    /api/donation-center/requests                 pending requests + the ones this centre took
    POST   /api/donation-center/requests/<id>/<action>   approve or cancel a request
    GET    /api/donation-center/stock                    this centre's stock
    POST   /api/donation-center/stock                    set one blood type's quantity
    GET    /api/donation-center/donors                   donor list
    POST   /api/donation-center/donors                   add a donor
    DELETE /api/donation-center/donors/<donor_id>        remove a donor
    GET    /api/donation-center/profile                  this centre's details
    PUT    /api/donation-center/profile                  edit this centre's details
"""
from pathlib import Path

from flask import Blueprint, jsonify, request, send_from_directory, session

from data.db import DATABASE_ERRORS, _insert_id, get_db
from login.auth import (
    ADMIN_ROLE,
    BANK_ROLE,
    api_role,
    is_valid_phone,
    page_role,
)

PAGES_DIR = Path(__file__).resolve().parent / "pages"

bp = Blueprint(
    "donation_center",
    __name__,
    static_folder="static",
    static_url_path="/static/donation-center",
)

BANK_ONLY = api_role(BANK_ROLE, message="Bank staff access required.")
STAFF = api_role(BANK_ROLE, ADMIN_ROLE, message="Staff access required.")


@bp.get("/donation-center")
@page_role(BANK_ROLE)
def donation_center_page():
    return send_from_directory(PAGES_DIR, "donation-center.html")


def _bank_id_for(connection, user_id):
    row = connection.execute(
        "SELECT bank_id FROM Users WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return None if row is None else row["bank_id"]


@bp.get("/api/donation-center/requests")
@BANK_ONLY
def list_requests():
    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        rows = connection.execute(
            """
            SELECT r.request_id, h.hospital_name, bt.type_name, r.quantity,
                   r.urgency, r.contact_phone, r.notes,
                   r.request_date, r.status, r.accepted_by
            FROM Requests r
            JOIN Hospitals h ON h.hospital_id = r.hospital_id
            JOIN Blood_Types bt ON bt.type_id = r.type_id
            WHERE r.status = 'Pending' OR r.accepted_by = ?
            ORDER BY r.request_date DESC
            """,
            (bank_id,),
        ).fetchall()
    finally:
        connection.close()
    return jsonify({"requests": [dict(row) for row in rows]})


@bp.post("/api/donation-center/requests/<int:request_id>/<action>")
@BANK_ONLY
def review_request(request_id, action):
    if action not in ("approve", "cancel"):
        return jsonify({"ok": False, "message": "Invalid action."}), 400

    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        if bank_id is None:
            return jsonify({"ok": False, "message": "Bank profile not found."}), 400

        if action == "cancel":
            cursor = connection.execute(
                "UPDATE Requests SET status = 'Cancelled', accepted_by = NULL "
                "WHERE request_id = ? AND status = 'Pending'",
                (request_id,),
            )
            connection.commit()
            if cursor.rowcount == 0:
                return jsonify({"ok": False, "message": "Request is not pending."}), 409
            return jsonify({"ok": True, "status": "Cancelled"})

        pending_request = connection.execute(
            """
            SELECT request_id, hospital_id, type_id, quantity, status
            FROM Requests
            WHERE request_id = ? AND status = 'Pending'
            """,
            (request_id,),
        ).fetchone()
        if pending_request is None:
            return jsonify({"ok": False, "message": "Request is not pending."}), 409

        stock = connection.execute(
            """
            SELECT quantity FROM Bank_Stock
            WHERE bank_id = ? AND type_id = ?
            """,
            (bank_id, pending_request["type_id"]),
        ).fetchone()
        available = stock["quantity"] if stock is not None else 0
        if available < pending_request["quantity"]:
            return jsonify({
                "ok": False,
                "message": "Not enough blood in this bank's stock.",
                "available": available,
                "requested": pending_request["quantity"],
            }), 409

        try:
            stock_update = connection.execute(
                """
                UPDATE Bank_Stock
                SET quantity = quantity - ?
                WHERE bank_id = ? AND type_id = ? AND quantity >= ?
                """,
                (
                    pending_request["quantity"],
                    bank_id,
                    pending_request["type_id"],
                    pending_request["quantity"],
                ),
            )
            if stock_update.rowcount == 0:
                connection.rollback()
                return jsonify({"ok": False, "message": "Could not complete the transfer."}), 409
            cursor = connection.execute(
                """
                UPDATE Requests
                SET status = 'Approved', accepted_by = ?
                WHERE request_id = ? AND status = 'Pending'
                """,
                (bank_id, request_id),
            )
            if cursor.rowcount == 0:
                connection.rollback()
                return jsonify({"ok": False, "message": "Request is not pending."}), 409
            connection.execute(
                """
                INSERT INTO Hospital_Stock (hospital_id, type_id, quantity)
                VALUES (?, ?, ?)
                ON CONFLICT(hospital_id, type_id)
                DO UPDATE SET quantity = Hospital_Stock.quantity + excluded.quantity
                """,
                (
                    pending_request["hospital_id"],
                    pending_request["type_id"],
                    pending_request["quantity"],
                ),
            )
            connection.execute(
                """
                INSERT INTO Transfers
                    (request_id, from_bank, to_bank, to_hospital, type_id,
                     created_by, quantity, status)
                VALUES (?, ?, NULL, ?, ?, ?, ?, 'Completed')
                """,
                (
                    request_id,
                    bank_id,
                    pending_request["hospital_id"],
                    pending_request["type_id"],
                    session["user_id"],
                    pending_request["quantity"],
                ),
            )
            connection.commit()
        except DATABASE_ERRORS:
            connection.rollback()
            return jsonify({"ok": False, "message": "Could not complete the transfer."}), 409
    finally:
        connection.close()

    return jsonify({"ok": True, "status": "Approved", "transfer": "Completed"})


@bp.get("/api/donation-center/stock")
@BANK_ONLY
def bank_stock():
    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        if bank_id is None:
            return jsonify({"ok": False, "message": "Bank profile not found."}), 400
        rows = connection.execute(
            """
            SELECT bt.type_name, COALESCE(bs.quantity, 0) AS quantity
            FROM Blood_Types bt
            LEFT JOIN Bank_Stock bs
              ON bs.type_id = bt.type_id AND bs.bank_id = ?
            ORDER BY bt.type_id
            """,
            (bank_id,),
        ).fetchall()
    finally:
        connection.close()
    return jsonify({"stock": [dict(row) for row in rows]})


@bp.post("/api/donation-center/stock")
@BANK_ONLY
def update_bank_stock():
    data = request.get_json(silent=True) or request.form
    blood_type = str(data.get("bloodType") or "").strip()
    quantity_value = data.get("quantity")
    try:
        if isinstance(quantity_value, bool):
            raise ValueError
        quantity = int(quantity_value)
        if str(quantity_value).strip() != str(quantity):
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"ok": False, "message": "Quantity must be a whole number."}), 400
    if quantity < 0:
        return jsonify({"ok": False, "message": "Quantity cannot be negative."}), 400
    if quantity > 1000000:
        return jsonify({"ok": False, "message": "Quantity cannot exceed 1,000,000 units."}), 400

    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        blood = connection.execute(
            "SELECT type_id FROM Blood_Types WHERE type_name = ?",
            (blood_type,),
        ).fetchone()
        if bank_id is None or blood is None:
            return jsonify({"ok": False, "message": "Invalid bank or blood type."}), 400
        connection.execute(
            """
            INSERT INTO Bank_Stock (bank_id, type_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(bank_id, type_id) DO UPDATE SET quantity = excluded.quantity
            """,
            (bank_id, blood["type_id"], quantity),
        )
        connection.commit()
    finally:
        connection.close()
    return jsonify({"ok": True})


@bp.get("/api/donation-center/donors")
@STAFF
def list_donors():
    connection = get_db()
    try:
        donors = connection.execute(
            "SELECT donor_id, donor_name, phone FROM Donors ORDER BY donor_id DESC"
        ).fetchall()
    finally:
        connection.close()
    return jsonify({"donors": [dict(row) for row in donors]})


@bp.post("/api/donation-center/donors")
@BANK_ONLY
def add_donor():
    data = request.get_json(silent=True) or request.form
    name = str(data.get("name") or "").strip()
    phone = str(data.get("phone") or "").strip()
    if not name:
        return jsonify({"ok": False, "message": "Donor name is required."}), 400

    connection = get_db()
    try:
        donor_id = _insert_id(
            connection,
            "INSERT INTO Donors (donor_name, phone) VALUES (?, ?)",
            (name, phone or None),
            "donor_id",
        )
        connection.commit()
    finally:
        connection.close()
    return jsonify({"ok": True, "donor_id": donor_id}), 201


@bp.delete("/api/donation-center/donors/<int:donor_id>")
@BANK_ONLY
def delete_donor(donor_id):
    connection = get_db()
    try:
        cursor = connection.execute(
            "DELETE FROM Donors WHERE donor_id = ?",
            (donor_id,),
        )
        connection.commit()
    finally:
        connection.close()
    if cursor.rowcount == 0:
        return jsonify({"ok": False, "message": "Donor not found."}), 404
    return jsonify({"ok": True})


@bp.get("/api/donation-center/profile")
@BANK_ONLY
def get_profile():
    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        profile = None
        if bank_id is not None:
            profile = connection.execute(
                """
                SELECT bank_id AS id, bank_name AS name, city, address, phone
                FROM Banks WHERE bank_id = ?
                """,
                (bank_id,),
            ).fetchone()
    finally:
        connection.close()
    if profile is None:
        return jsonify({"ok": False, "message": "Organization profile not found."}), 404
    return jsonify({"ok": True, "profile": dict(profile), "role": BANK_ROLE})


@bp.put("/api/donation-center/profile")
@BANK_ONLY
def update_profile():
    data = request.get_json(silent=True) or request.form
    name = str(data.get("name") or "").strip()
    city = str(data.get("city") or "").strip()
    address = str(data.get("address") or "").strip()
    phone = str(data.get("phone") or "").strip()
    if not name or not city:
        return jsonify({"ok": False, "message": "Name and city are required."}), 400
    if phone and (not is_valid_phone(phone) or len(phone) > 40):
        return jsonify({"ok": False, "message": "Enter a valid phone number."}), 400

    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        if bank_id is None:
            return jsonify({"ok": False, "message": "Organization profile not found."}), 404
        connection.execute(
            """
            UPDATE Banks SET bank_name = ?, city = ?, address = ?, phone = ?
            WHERE bank_id = ?
            """,
            (name, city, address or None, phone or None, bank_id),
        )
        connection.commit()
    finally:
        connection.close()
    return jsonify({"ok": True})
