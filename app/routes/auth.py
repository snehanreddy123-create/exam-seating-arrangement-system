"""Authentication routes and login decorator."""

from __future__ import annotations

from functools import wraps
from typing import Callable

from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from app import db

auth_bp = Blueprint("auth", __name__)


def login_required_page(fn: Callable):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("auth.login"))
        return fn(*args, **kwargs)

    return wrapper


def login_required_api(fn: Callable):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Authentication required."}), 401
        return fn(*args, **kwargs)

    return wrapper


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if "user_id" in session:
            return redirect(url_for("views.dashboard"))
        return render_template("login.html")

    data = request.get_json(silent=True) or request.form
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    user = db.query_one(
        "SELECT id, username, password_hash, full_name, role FROM users WHERE username = %s",
        [username],
    )
    if not user or not check_password_hash(user["password_hash"], password):
        if request.is_json:
            return jsonify({"error": "Invalid username or password."}), 401
        return render_template("login.html", error="Invalid username or password."), 401

    session.clear()
    session["user_id"] = user["id"]
    session["username"] = user["username"]
    session["full_name"] = user["full_name"]
    session["role"] = user["role"]

    if request.is_json:
        return jsonify(
            {
                "ok": True,
                "user": {
                    "id": user["id"],
                    "username": user["username"],
                    "full_name": user["full_name"],
                    "role": user["role"],
                },
            }
        )
    return redirect(url_for("views.dashboard"))


@auth_bp.route("/logout", methods=["POST", "GET"])
def logout():
    session.clear()
    if request.is_json or request.path.startswith("/api"):
        return jsonify({"ok": True})
    return redirect(url_for("auth.login"))
