"""Bloody Web - the composition root.

This file is the only place where the five parts meet. It creates the Flask
application, hands each part its blueprint, serves the shared brand assets and
turns an empty database into a usable one.

The parts themselves live in:

    login/            accounts, sessions and the public landing page
    admin/            the System_Admin console
    hospital/         the hospital desk
    donation_center/  the donation centre desk
    data/             database schema, seed data, migrations, connection layer
"""
import secrets
from datetime import timedelta

from flask import Flask, abort, jsonify, redirect, send_from_directory

import config
from admin import bp as admin_bp
from data import bp as data_bp
from data.db import DATABASE_ERRORS, get_db
from data.init_db import init_db
from donation_center import bp as donation_center_bp
from hospital import bp as hospital_bp
from login import bp as login_bp

STATIC_DIR = config.BASE_DIR / "static"
PUBLIC_DIR = config.BASE_DIR / "public"

# Old links from the single-folder version of the project keep working.
PAGE_ALIASES = {
    "index.html": "/",
    "admin.html": "/admin",
    "hospital.html": "/hospital",
    "donation-center.html": "/donation-center",
}


def create_app():
    app = Flask(__name__, static_folder=None)
    app.secret_key = config.SECRET_KEY or secrets.token_hex(32)
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=config.IS_PRODUCTION,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=config.SESSION_LIFETIME_HOURS),
    )

    # The five parts. Order does not matter: each part owns its own URLs.
    app.register_blueprint(login_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(hospital_bp)
    app.register_blueprint(donation_center_bp)
    app.register_blueprint(data_bp)

    @app.get("/healthz")
    def health_check():
        connection = get_db()
        try:
            connection.execute("SELECT 1")
        except DATABASE_ERRORS:
            connection.close()
            return jsonify({"ok": False}), 503
        connection.close()
        return jsonify({"ok": True})

    @app.get("/vendor/<path:filename>")
    def vendor_files(filename):
        return send_from_directory(STATIC_DIR / "vendor", filename)

    @app.get("/images/<path:filename>")
    def image_files(filename):
        return send_from_directory(PUBLIC_DIR / "images", filename)

    @app.get("/html/<path:filename>")
    def html_pages(filename):
        target = PAGE_ALIASES.get(filename)
        if target is None:
            abort(404)
        return redirect(target)

    with app.app_context():
        init_db()

    return app


app = create_app()


if __name__ == "__main__":
    import os

    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
    )
