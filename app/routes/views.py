"""HTML page routes."""

from __future__ import annotations

from flask import Blueprint, redirect, render_template, session, url_for

from app.routes.auth import login_required_page

views_bp = Blueprint("views", __name__)


@views_bp.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("views.dashboard"))
    return redirect(url_for("auth.login"))


@views_bp.route("/dashboard")
@login_required_page
def dashboard():
    return render_template("dashboard.html", active_page="dashboard")


@views_bp.route("/halls")
@login_required_page
def halls():
    return render_template("halls.html", active_page="halls")


@views_bp.route("/students")
@login_required_page
def students():
    return render_template("students.html", active_page="students")


@views_bp.route("/exams")
@login_required_page
def exams():
    return render_template("exams.html", active_page="exams")


@views_bp.route("/allocate")
@login_required_page
def allocate():
    return render_template("allocate.html", active_page="allocate")


@views_bp.route("/seating-plan")
@login_required_page
def seating_plan():
    return render_template("seating_plan.html", active_page="seating_plan")


@views_bp.route("/reports")
@login_required_page
def reports():
    return render_template("reports.html", active_page="reports")


@views_bp.route("/lookup")
def lookup():
    """Public student seat lookup portal (no admin login required)."""
    return render_template("lookup.html", active_page="lookup")
