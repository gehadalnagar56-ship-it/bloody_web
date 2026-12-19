"""Read-only reference endpoints. Owner: the data part.

    GET /api/organizations    every hospital and donation centre (public)
"""
from flask import Blueprint, jsonify

from data.db import get_db
from data.queries import list_organizations

bp = Blueprint("data", __name__)


@bp.get("/api/organizations")
def organizations():
    connection = get_db()
    try:
        return jsonify(list_organizations(connection))
    finally:
        connection.close()
