from flask import Blueprint, redirect, render_template, session, url_for
from routes.auth import admin_required, student_required

pages_bp = Blueprint("pages", __name__)


@pages_bp.route("/")
def landing():
    return render_template("landing.html")


@pages_bp.route("/student/login")
def student_login():
    if session.get("user_type") == "student" and session.get("student_db_id"):
        return redirect(url_for("pages.student_app"))
    return render_template("student/login.html")


@pages_bp.route("/student")
@pages_bp.route("/student/app")
@student_required
def student_app():
    return render_template("student/app.html")


@pages_bp.route("/admin/login")
def admin_login():
    if session.get("user_type") == "admin" and session.get("admin_db_id"):
        return redirect(url_for("pages.admin_dashboard"))
    return render_template("admin/login.html")


@pages_bp.route("/admin")
@pages_bp.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    return render_template("admin/dashboard.html")
