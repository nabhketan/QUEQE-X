import re
from functools import wraps
from flask import Blueprint, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from database.db import get_db, query_db
from routes.otp_service import (
    OTP_EXPIRY_MINUTES,
    OTP_RESEND_COOLDOWN_SECONDS,
    create_and_send_otp,
    verify_otp_record,
)

auth_bp = Blueprint("auth", __name__)


def _log_admin_audit(db, admin_id: int, action: str, details: str = ""):
    ip = request.remote_addr or ""
    db.execute(
        "INSERT INTO Admin_Audit_Logs (admin_id, action, details, ip_address) VALUES (?, ?, ?, ?)",
        (admin_id, action, details, ip),
    )
    db.commit()


def student_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if session.get("user_type") != "student" or not session.get("student_db_id"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required. Please log in as a student."}), 401
            return redirect(url_for("pages.student_login"))

        student = query_db(
            "SELECT id, is_active FROM Students WHERE id = ?",
            (session["student_db_id"],),
            one=True,
        )
        if not student or not student["is_active"]:
            session.clear()
            if request.path.startswith("/api/"):
                return jsonify({"error": "Account is deactivated or not found."}), 403
            return redirect(url_for("pages.student_login"))
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if session.get("user_type") != "admin" or not session.get("admin_db_id"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Admin authorization required."}), 403
            return redirect(url_for("pages.admin_login"))

        admin = query_db(
            "SELECT id FROM Admins WHERE id = ?",
            (session["admin_db_id"],),
            one=True,
        )
        if not admin:
            session.clear()
            if request.path.startswith("/api/"):
                return jsonify({"error": "Admin account not found."}), 403
            return redirect(url_for("pages.admin_login"))
        return fn(*args, **kwargs)

    return wrapper


def _validate_registration_fields(data):
    name = (data.get("name") or "").strip()
    student_id = (data.get("student_id") or "").strip().upper()
    email = (data.get("email") or "").strip().lower()
    phone = (data.get("phone") or "").strip()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""

    if not all([name, student_id, email, phone, password, confirm_password]):
        return None, "All registration fields are required."
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return None, "Please enter a valid college email address."
    if not re.match(r"^[0-9+\-\s]{8,15}$", phone):
        return None, "Please enter a valid phone number."
    if len(password) < 6:
        return None, "Password must be at least 6 characters long."
    if password != confirm_password:
        return None, "Password and Confirm Password do not match."

    return {
        "name": name,
        "student_id": student_id,
        "email": email,
        "phone": phone,
        "password": password,
    }, None


@auth_bp.route("/api/auth/student/send-otp", methods=["POST"])
def student_send_otp():
    data = request.get_json(silent=True) or {}
    parsed, err = _validate_registration_fields(data)
    if err:
        return jsonify({"error": err}), 400

    db = get_db()
    existing = db.execute(
        "SELECT id FROM Students WHERE LOWER(email) = ? OR UPPER(student_id) = ?",
        (parsed["email"], parsed["student_id"]),
    ).fetchone()
    if existing:
        return jsonify({"error": "A student with this Email or Student ID already exists."}), 409

    try:
        create_and_send_otp(
            db,
            purpose="student_register",
            target_email=parsed["email"],
            student_name=parsed["name"],
        )
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 429
    except RuntimeError as re_err:
        return jsonify({"error": str(re_err)}), 500
    except Exception:
        return jsonify({"error": "Failed to send verification email. Please check SMTP settings."}), 500

    return jsonify({
        "message": f"A 6-digit OTP has been sent to {parsed['email']}.",
        "expires_in_seconds": OTP_EXPIRY_MINUTES * 60,
        "cooldown_seconds": OTP_RESEND_COOLDOWN_SECONDS,
    })


@auth_bp.route("/api/auth/student/verify-register", methods=["POST"])
def student_verify_and_register():
    data = request.get_json(silent=True) or {}
    parsed, err = _validate_registration_fields(data)
    if err:
        return jsonify({"error": err}), 400

    otp = (data.get("otp") or "").strip()
    db = get_db()

    existing = db.execute(
        "SELECT id FROM Students WHERE LOWER(email) = ? OR UPPER(student_id) = ?",
        (parsed["email"], parsed["student_id"]),
    ).fetchone()
    if existing:
        return jsonify({"error": "A student with this Email or Student ID already exists."}), 409

    ok, msg = verify_otp_record(db, "student_register", parsed["email"], otp)
    if not ok:
        return jsonify({"error": msg}), 400

    cur = db.execute(
        """INSERT INTO Students (name, student_id, email, phone, password_hash, is_email_verified)
           VALUES (?, ?, ?, ?, ?, 1)""",
        (
            parsed["name"],
            parsed["student_id"],
            parsed["email"],
            parsed["phone"],
            generate_password_hash(parsed["password"]),
        ),
    )
    db.commit()
    new_id = cur.lastrowid

    session.clear()
    session["user_type"] = "student"
    session["student_db_id"] = new_id
    session["student_name"] = parsed["name"]

    return jsonify({
        "message": "Email verified and registration successful! Welcome to QUEQE X.",
        "student": {
            "id": new_id,
            "name": parsed["name"],
            "student_id": parsed["student_id"],
            "email": parsed["email"],
            "phone": parsed["phone"],
        },
    }), 201


@auth_bp.route("/api/auth/student/register", methods=["POST"])
def student_register_blocked():
    return jsonify({"error": "Email OTP verification is required to register."}), 400


@auth_bp.route("/api/auth/student/login", methods=["POST"])
def student_login():
    data = request.get_json(silent=True) or {}
    identifier = (data.get("identifier") or "").strip()
    password = data.get("password") or ""

    if not identifier or not password:
        return jsonify({"error": "Email/Student ID and password are required."}), 400

    student = query_db(
        """SELECT * FROM Students
           WHERE LOWER(email) = LOWER(?) OR UPPER(student_id) = UPPER(?)""",
        (identifier, identifier),
        one=True,
    )
    if not student or not check_password_hash(student["password_hash"], password):
        return jsonify({"error": "Invalid credentials. Please check your ID/email and password."}), 401

    if not student["is_active"]:
        return jsonify({"error": "Your account has been deactivated. Contact canteen admin."}), 403

    session.clear()
    session["user_type"] = "student"
    session["student_db_id"] = student["id"]
    session["student_name"] = student["name"]

    return jsonify({
        "message": "Login successful.",
        "student": {
            "id": student["id"],
            "name": student["name"],
            "student_id": student["student_id"],
            "email": student["email"],
            "phone": student["phone"],
        },
    })


@auth_bp.route("/api/auth/student/forgot-password", methods=["POST"])
def student_forgot_password():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    student_id = (data.get("student_id") or "").strip().upper()
    new_password = data.get("new_password") or ""

    if not email or not student_id or not new_password:
        return jsonify({"error": "Email, Student ID, and new password are required."}), 400
    if len(new_password) < 6:
        return jsonify({"error": "New password must be at least 6 characters."}), 400

    db = get_db()
    student = db.execute(
        "SELECT id FROM Students WHERE LOWER(email) = ? AND UPPER(student_id) = ?",
        (email, student_id),
    ).fetchone()
    if not student:
        return jsonify({"error": "No matching student record found for that Email and Student ID."}), 404

    db.execute(
        "UPDATE Students SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new_password), student["id"]),
    )
    db.commit()
    return jsonify({"message": "Password reset successfully. You can now log in."})


@auth_bp.route("/api/auth/student/logout", methods=["POST"])
def student_logout():
    session.clear()
    return jsonify({"message": "Logged out successfully."})


@auth_bp.route("/api/student/profile", methods=["GET", "PUT"])
@student_required
def student_profile():
    sid = session["student_db_id"]
    db = get_db()
    if request.method == "GET":
        student = db.execute(
            "SELECT id, name, student_id, email, phone, is_email_verified, is_active, created_at FROM Students WHERE id = ?",
            (sid,),
        ).fetchone()
        return jsonify({"student": student})

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    email = (data.get("email") or "").strip().lower()

    if not name or not phone or not email:
        return jsonify({"error": "Name, email, and phone are required."}), 400
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return jsonify({"error": "Invalid email format."}), 400

    conflict = db.execute(
        "SELECT id FROM Students WHERE LOWER(email) = ? AND id != ?",
        (email, sid),
    ).fetchone()
    if conflict:
        return jsonify({"error": "Another student already uses this email."}), 409

    db.execute(
        "UPDATE Students SET name = ?, phone = ?, email = ? WHERE id = ?",
        (name, phone, email, sid),
    )
    db.commit()
    session["student_name"] = name
    updated = db.execute(
        "SELECT id, name, student_id, email, phone, is_email_verified, is_active, created_at FROM Students WHERE id = ?",
        (sid,),
    ).fetchone()
    return jsonify({"message": "Profile updated successfully.", "student": updated})


@auth_bp.route("/api/student/change-password", methods=["PUT"])
@student_required
def student_change_password():
    sid = session["student_db_id"]
    data = request.get_json(silent=True) or {}
    current_pw = data.get("current_password") or ""
    new_pw = data.get("new_password") or ""

    if not current_pw or not new_pw:
        return jsonify({"error": "Both current and new password are required."}), 400
    if len(new_pw) < 6:
        return jsonify({"error": "New password must be at least 6 characters."}), 400

    db = get_db()
    student = db.execute("SELECT password_hash FROM Students WHERE id = ?", (sid,)).fetchone()
    if not check_password_hash(student["password_hash"], current_pw):
        return jsonify({"error": "Current password is incorrect."}), 400

    db.execute(
        "UPDATE Students SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new_pw), sid),
    )
    db.commit()
    return jsonify({"message": "Password changed successfully."})


@auth_bp.route("/api/auth/admin/login", methods=["POST"])
def admin_login():
    data = request.get_json(silent=True) or {}
    identifier = (data.get("identifier") or "").strip()
    password = data.get("password") or ""

    if not identifier or not password:
        return jsonify({"error": "Username/Email and password are required."}), 400

    admin = query_db(
        """SELECT * FROM Admins
           WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)""",
        (identifier, identifier),
        one=True,
    )
    if not admin or not check_password_hash(admin["password_hash"], password):
        return jsonify({"error": "Invalid admin credentials."}), 401

    session.clear()
    session["user_type"] = "admin"
    session["admin_db_id"] = admin["id"]
    session["admin_name"] = admin["name"]
    session["admin_role"] = admin["role"]

    return jsonify({
        "message": "Admin login successful.",
        "admin": {
            "id": admin["id"],
            "name": admin["name"],
            "username": admin["username"],
            "email": admin["email"],
            "role": admin["role"],
            "is_default_password": bool(admin["is_default_password"]),
        },
    })


@auth_bp.route("/api/auth/admin/logout", methods=["POST"])
def admin_logout():
    session.clear()
    return jsonify({"message": "Admin logged out."})


@auth_bp.route("/api/admin/profile", methods=["GET", "PUT"])
@admin_required
def admin_profile():
    aid = session["admin_db_id"]
    db = get_db()
    if request.method == "GET":
        admin = db.execute(
            "SELECT id, name, username, email, role, is_email_verified, is_default_password, created_at FROM Admins WHERE id = ?",
            (aid,),
        ).fetchone()
        return jsonify({"admin": admin})

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Name is required."}), 400

    # Registered email cannot be changed without additional verification
    db.execute("UPDATE Admins SET name = ? WHERE id = ?", (name, aid))
    db.commit()
    session["admin_name"] = name
    admin = db.execute(
        "SELECT id, name, username, email, role, is_email_verified, is_default_password, created_at FROM Admins WHERE id = ?",
        (aid,),
    ).fetchone()
    return jsonify({"message": "Admin display name updated.", "admin": admin})


@auth_bp.route("/api/admin/security/status", methods=["GET"])
@admin_required
def admin_security_status():
    aid = session["admin_db_id"]
    db = get_db()
    admin = db.execute(
        "SELECT id, name, username, email, role, is_email_verified, is_default_password FROM Admins WHERE id = ?",
        (aid,),
    ).fetchone()
    logs = db.execute(
        """SELECT id, action, details, ip_address, created_at
           FROM Admin_Audit_Logs
           WHERE admin_id = ?
           ORDER BY id DESC LIMIT 15""",
        (aid,),
    ).fetchall()
    return jsonify({"admin": admin, "audit_logs": logs})


@auth_bp.route("/api/admin/security/send-otp", methods=["POST"])
@admin_required
def admin_security_send_otp():
    aid = session["admin_db_id"]
    db = get_db()
    admin = db.execute("SELECT * FROM Admins WHERE id = ?", (aid,)).fetchone()
    if not admin or not admin["is_email_verified"]:
        return jsonify({"error": "Admin does not have a verified registered email."}), 400

    data = request.get_json(silent=True) or {}
    action = (data.get("action") or "").strip()

    if action == "change_username":
        new_username = (data.get("new_username") or "").strip()
        if not new_username or len(new_username) < 3:
            return jsonify({"error": "New username must be at least 3 characters."}), 400
        if new_username.lower() == admin["username"].lower():
            return jsonify({"error": "New username must be different from current username."}), 400
        if db.execute("SELECT 1 FROM Admins WHERE LOWER(username) = LOWER(?) AND id != ?", (new_username, aid)).fetchone():
            return jsonify({"error": "This username is already taken."}), 409
        purpose = "admin_change_username"
        action_label = f"Change Admin Username to '{new_username}'"
    elif action == "change_password":
        new_pw = data.get("new_password") or ""
        confirm_pw = data.get("confirm_password") or ""
        if len(new_pw) < 6:
            return jsonify({"error": "New password must be at least 6 characters."}), 400
        if new_pw != confirm_pw:
            return jsonify({"error": "New password and confirmation do not match."}), 400
        purpose = "admin_change_password"
        action_label = "Change Admin Account Password"
    else:
        return jsonify({"error": "Invalid security action."}), 400

    try:
        create_and_send_otp(
            db,
            purpose=purpose,
            target_email=admin["email"],
            admin_id=aid,
            action_label=action_label,
        )
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 429
    except RuntimeError as re_err:
        return jsonify({"error": str(re_err)}), 500
    except Exception:
        return jsonify({"error": "Failed to send OTP email. Check SMTP settings."}), 500

    _log_admin_audit(db, aid, "OTP_SENT", f"OTP sent to {admin['email']} for {action}")
    return jsonify({
        "message": f"Verification OTP sent to {admin['email']}.",
        "expires_in_seconds": OTP_EXPIRY_MINUTES * 60,
        "cooldown_seconds": OTP_RESEND_COOLDOWN_SECONDS,
    })


@auth_bp.route("/api/admin/security/change-username", methods=["PUT"])
@admin_required
def admin_security_change_username():
    aid = session["admin_db_id"]
    db = get_db()
    admin = db.execute("SELECT * FROM Admins WHERE id = ?", (aid,)).fetchone()

    data = request.get_json(silent=True) or {}
    new_username = (data.get("new_username") or "").strip()
    otp = (data.get("otp") or "").strip()

    if not new_username or len(new_username) < 3:
        return jsonify({"error": "New username must be at least 3 characters."}), 400
    if db.execute("SELECT 1 FROM Admins WHERE LOWER(username) = LOWER(?) AND id != ?", (new_username, aid)).fetchone():
        return jsonify({"error": "This username is already taken."}), 409

    ok, msg = verify_otp_record(db, "admin_change_username", admin["email"], otp)
    if not ok:
        _log_admin_audit(db, aid, "OTP_FAILED", f"Username change OTP failed: {msg}")
        return jsonify({"error": msg}), 400

    old_username = admin["username"]
    db.execute("UPDATE Admins SET username = ? WHERE id = ?", (new_username, aid))
    db.commit()
    _log_admin_audit(db, aid, "USERNAME_CHANGED", f"Changed username from '{old_username}' to '{new_username}'")
    return jsonify({
        "message": f"Admin username updated to '{new_username}' successfully.",
        "username": new_username,
    })


@auth_bp.route("/api/admin/security/change-password", methods=["PUT"])
@admin_required
def admin_security_change_password():
    aid = session["admin_db_id"]
    db = get_db()
    admin = db.execute("SELECT * FROM Admins WHERE id = ?", (aid,)).fetchone()

    data = request.get_json(silent=True) or {}
    new_pw = data.get("new_password") or ""
    confirm_pw = data.get("confirm_password") or ""
    otp = (data.get("otp") or "").strip()

    if len(new_pw) < 6:
        return jsonify({"error": "New password must be at least 6 characters."}), 400
    if new_pw != confirm_pw:
        return jsonify({"error": "New password and confirmation do not match."}), 400

    ok, msg = verify_otp_record(db, "admin_change_password", admin["email"], otp)
    if not ok:
        _log_admin_audit(db, aid, "OTP_FAILED", f"Password change OTP failed: {msg}")
        return jsonify({"error": msg}), 400

    db.execute(
        "UPDATE Admins SET password_hash = ?, is_default_password = 0 WHERE id = ?",
        (generate_password_hash(new_pw), aid),
    )
    db.commit()
    _log_admin_audit(db, aid, "PASSWORD_CHANGED", "Admin password updated after OTP verification")
    session.clear()
    return jsonify({
        "message": "Password changed successfully. Please log in again with your new password.",
        "require_relogin": True,
    })


def _check_student_active_orders(db, student_id: int):
    return db.execute(
        """SELECT order_code, token_number, status
           FROM Orders
           WHERE student_id = ?
             AND status IN ('Order Placed', 'Order Accepted', 'Preparing', 'Ready for Pickup')
           LIMIT 1""",
        (student_id,),
    ).fetchone()


def _perform_student_deletion(db, student_id: int):
    """Permanently delete a student account inside a transaction while preserving order/revenue history."""
    active_order = _check_student_active_orders(db, student_id)
    if active_order:
        raise ValueError(
            f"Cannot delete account while order {active_order['order_code']} (Token {active_order['token_number']}, {active_order['status']}) is active. Please complete or resolve it first."
        )

    student = db.execute("SELECT id, email FROM Students WHERE id = ?", (student_id,)).fetchone()
    if not student:
        raise LookupError("Student account not found.")

    try:
        db.execute("BEGIN")
        db.execute("DELETE FROM Notifications WHERE student_id = ?", (student_id,))
        db.execute("DELETE FROM OTP_Verifications WHERE LOWER(target_email) = LOWER(?)", (student["email"],))
        db.execute("UPDATE Orders SET student_id = NULL WHERE student_id = ?", (student_id,))
        db.execute("DELETE FROM Students WHERE id = ?", (student_id,))
        db.commit()
    except Exception:
        db.rollback()
        raise


@auth_bp.route("/api/student/delete-account/send-otp", methods=["POST"])
@student_required
def student_delete_send_otp():
    sid = session["student_db_id"]
    db = get_db()
    student = db.execute("SELECT * FROM Students WHERE id = ?", (sid,)).fetchone()

    data = request.get_json(silent=True) or {}
    password = data.get("password") or ""
    if not password:
        return jsonify({"error": "Current password is required."}), 400
    if not check_password_hash(student["password_hash"], password):
        return jsonify({"error": "Incorrect password."}), 401

    if not student["is_email_verified"]:
        return jsonify({"error": "Your email address is not verified."}), 400

    active_order = _check_student_active_orders(db, sid)
    if active_order:
        return jsonify({
            "error": f"Cannot delete account while order {active_order['order_code']} (Token {active_order['token_number']}, {active_order['status']}) is active. Please complete or resolve it first."
        }), 400

    try:
        create_and_send_otp(
            db,
            purpose="student_delete_account",
            target_email=student["email"],
            student_name=student["name"],
        )
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 429
    except RuntimeError as re_err:
        return jsonify({"error": str(re_err)}), 500
    except Exception:
        return jsonify({"error": "Failed to send verification OTP."}), 500

    return jsonify({
        "message": f"A 6-digit deletion OTP has been sent to {student['email']}.",
        "expires_in_seconds": OTP_EXPIRY_MINUTES * 60,
        "cooldown_seconds": OTP_RESEND_COOLDOWN_SECONDS,
    })


@auth_bp.route("/api/student/delete-account", methods=["DELETE"])
@student_required
def student_delete_account():
    sid = session["student_db_id"]
    db = get_db()
    student = db.execute("SELECT * FROM Students WHERE id = ?", (sid,)).fetchone()

    data = request.get_json(silent=True) or {}
    password = data.get("password") or ""
    otp = (data.get("otp") or "").strip()

    if not password or not otp:
        return jsonify({"error": "Current password and 6-digit OTP are required."}), 400
    if not check_password_hash(student["password_hash"], password):
        return jsonify({"error": "Incorrect password."}), 401

    active_order = _check_student_active_orders(db, sid)
    if active_order:
        return jsonify({
            "error": f"Cannot delete account while order {active_order['order_code']} (Token {active_order['token_number']}, {active_order['status']}) is active. Please complete or resolve it first."
        }), 400

    ok, msg = verify_otp_record(db, "student_delete_account", student["email"], otp)
    if not ok:
        return jsonify({"error": msg}), 400

    try:
        _perform_student_deletion(db, sid)
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400

    session.clear()
    return jsonify({"message": "Your account has been permanently deleted."})


@auth_bp.route("/api/admin/students/<int:student_id>/delete-otp", methods=["POST"])
@admin_required
def admin_delete_student_send_otp(student_id):
    aid = session["admin_db_id"]
    db = get_db()
    admin = db.execute("SELECT * FROM Admins WHERE id = ?", (aid,)).fetchone()
    student = db.execute("SELECT id, name, student_id FROM Students WHERE id = ?", (student_id,)).fetchone()
    if not student:
        return jsonify({"error": "Student not found."}), 404

    active_order = _check_student_active_orders(db, student_id)
    if active_order:
        return jsonify({
            "error": f"Cannot delete student while order {active_order['order_code']} (Token {active_order['token_number']}, {active_order['status']}) is active."
        }), 400

    try:
        create_and_send_otp(
            db,
            purpose="admin_delete_student",
            target_email=admin["email"],
            admin_id=aid,
            action_label=f"Delete Student Account: {student['name']} ({student['student_id']})",
        )
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 429
    except RuntimeError as re_err:
        return jsonify({"error": str(re_err)}), 500
    except Exception:
        return jsonify({"error": "Failed to send OTP email."}), 500

    _log_admin_audit(db, aid, "OTP_SENT", f"Sent OTP to {admin['email']} to delete student {student['student_id']}")
    return jsonify({
        "message": f"6-digit verification OTP sent to {admin['email']}.",
        "expires_in_seconds": OTP_EXPIRY_MINUTES * 60,
        "cooldown_seconds": OTP_RESEND_COOLDOWN_SECONDS,
    })


@auth_bp.route("/api/admin/students/<int:student_id>", methods=["DELETE"])
@admin_required
def admin_delete_student(student_id):
    aid = session["admin_db_id"]
    db = get_db()
    admin = db.execute("SELECT * FROM Admins WHERE id = ?", (aid,)).fetchone()
    student = db.execute("SELECT id, name, student_id FROM Students WHERE id = ?", (student_id,)).fetchone()
    if not student:
        return jsonify({"error": "Student not found."}), 404

    data = request.get_json(silent=True) or {}
    otp = (data.get("otp") or "").strip()
    if not otp:
        return jsonify({"error": "6-digit admin OTP is required."}), 400

    ok, msg = verify_otp_record(db, "admin_delete_student", admin["email"], otp)
    if not ok:
        _log_admin_audit(db, aid, "OTP_FAILED", f"Student deletion OTP failed for {student['student_id']}: {msg}")
        return jsonify({"error": msg}), 400

    try:
        _perform_student_deletion(db, student_id)
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400

    _log_admin_audit(
        db,
        aid,
        "STUDENT_ACCOUNT_DELETED",
        f"Deleted student {student['name']} ({student['student_id']}); order/financial history preserved.",
    )
    return jsonify({
        "message": f"Student account '{student['name']}' ({student['student_id']}) has been permanently deleted."
    })
