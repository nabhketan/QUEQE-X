import os
import secrets
import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage
from werkzeug.security import check_password_hash, generate_password_hash

OTP_EXPIRY_MINUTES = 5
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60


def get_smtp_config():
    return {
        "host": os.environ.get("SMTP_HOST", "").strip(),
        "port": int(os.environ.get("SMTP_PORT", "587") or 587),
        "username": os.environ.get("SMTP_USERNAME", "").strip(),
        "password": os.environ.get("SMTP_PASSWORD", "").strip(),
        "sender": os.environ.get("SENDER_EMAIL", "").strip(),
    }


def send_email_smtp(to_email: str, subject: str, html_body: str, text_body: str):
    cfg = get_smtp_config()
    if not all([cfg["host"], cfg["port"], cfg["username"], cfg["password"], cfg["sender"]]):
        raise RuntimeError(
            "SMTP configuration is missing. Please configure SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, and SENDER_EMAIL in .env."
        )
    if cfg["password"] == "YOUR_GMAIL_APP_PASSWORD":
        raise RuntimeError(
            "SMTP_PASSWORD in .env is still set to the placeholder 'YOUR_GMAIL_APP_PASSWORD'. Please replace it with your real Gmail App Password."
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"QUEQE X <{cfg['sender']}>"
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        if cfg["port"] == 465:
            with smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=15) as server:
                server.login(cfg["username"], cfg["password"])
                server.send_message(msg)
        else:
            with smtplib.SMTP(cfg["host"], cfg["port"], timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(cfg["username"], cfg["password"])
                server.send_message(msg)
    except smtplib.SMTPAuthenticationError as auth_err:
        err_detail = auth_err.smtp_error.decode(errors="ignore") if isinstance(auth_err.smtp_error, bytes) else str(auth_err.smtp_error)
        raise RuntimeError(f"SMTP authentication failed for {cfg['username']}: {err_detail}") from auth_err
    except smtplib.SMTPException as smtp_err:
        raise RuntimeError(f"SMTP delivery failed: {smtp_err}") from smtp_err


def build_student_otp_email(otp: str, student_name: str = "Student"):
    subject = "QUEQE X – Student Registration Verification"
    text_body = (
        f"QUEQE X – Smart Canteen Queue Management System\n\n"
        f"Hello {student_name},\n\n"
        f"Your 6-digit verification OTP is: {otp}\n\n"
        f"This OTP will expire in 5 minutes.\n"
        f"Security Warning: Never share this OTP with anyone. QUEQE X staff will never ask for your OTP.\n"
    )
    html_body = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:520px;margin:0 auto;background:#F8FAFC;padding:24px;border-radius:12px;">
      <div style="background:#14213D;color:#FFFFFF;padding:18px 22px;border-radius:10px 10px 0 0;">
        <h2 style="margin:0;font-size:20px;">QUEQE X</h2>
        <p style="margin:4px 0 0;color:#FCA311;font-size:12px;font-weight:600;">Skip the Queue, Not the Food.</p>
      </div>
      <div style="background:#FFFFFF;padding:24px;border:1px solid #E2E8F0;border-top:none;border-radius:0 0 10px 10px;">
        <p style="margin-top:0;color:#0F172A;">Hello <strong>{student_name}</strong>,</p>
        <p style="color:#475569;">Use the following 6-digit One-Time Password (OTP) to verify your college email and complete your QUEQE X registration:</p>
        <div style="text-align:center;margin:22px 0;">
          <span style="display:inline-block;background:#EFF6FF;border:2px dashed #2563EB;color:#14213D;font-size:30px;font-weight:800;letter-spacing:8px;padding:12px 24px;border-radius:10px;">{otp}</span>
        </div>
        <p style="color:#0F172A;font-size:14px;"><strong>Expiry Notice:</strong> This OTP is valid for <strong>5 minutes</strong>.</p>
        <p style="color:#DC2626;font-size:13px;background:#FEE2E2;padding:10px 12px;border-radius:8px;margin-bottom:0;">
          <strong>Security Warning:</strong> Do not share this OTP with anyone. QUEQE X staff will never ask you for this code.
        </p>
      </div>
    </div>
    """
    return subject, html_body, text_body


def build_student_delete_otp_email(otp: str, student_name: str = "Student"):
    subject = "QUEQE X – Account Deletion Verification"
    text_body = (
        f"QUEQE X – Account Deletion Verification\n\n"
        f"Hello {student_name},\n\n"
        f"You requested to permanently delete your QUEQE X student account.\n"
        f"Your 6-digit verification OTP is: {otp}\n\n"
        f"This OTP will expire in 5 minutes.\n"
        f"Security Warning: This action is permanent and cannot be undone. Never share this OTP with anyone.\n"
    )
    html_body = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:520px;margin:0 auto;background:#F8FAFC;padding:24px;border-radius:12px;">
      <div style="background:#14213D;color:#FFFFFF;padding:18px 22px;border-radius:10px 10px 0 0;">
        <h2 style="margin:0;font-size:20px;">QUEQE X</h2>
        <p style="margin:4px 0 0;color:#FCA311;font-size:12px;font-weight:600;">Account Deletion Verification</p>
      </div>
      <div style="background:#FFFFFF;padding:24px;border:1px solid #E2E8F0;border-top:none;border-radius:0 0 10px 10px;">
        <p style="margin-top:0;color:#0F172A;">Hello <strong>{student_name}</strong>,</p>
        <p style="color:#475569;">We received a request to <strong>permanently delete</strong> your QUEQE X student account. Enter this 6-digit OTP to confirm:</p>
        <div style="text-align:center;margin:22px 0;">
          <span style="display:inline-block;background:#FEE2E2;border:2px dashed #DC2626;color:#991B1B;font-size:30px;font-weight:800;letter-spacing:8px;padding:12px 24px;border-radius:10px;">{otp}</span>
        </div>
        <p style="color:#0F172A;font-size:14px;"><strong>Expiry Notice:</strong> This OTP expires in <strong>5 minutes</strong>.</p>
        <p style="color:#DC2626;font-size:13px;background:#FEE2E2;padding:10px 12px;border-radius:8px;margin-bottom:0;">
          <strong>Security Warning:</strong> If you did not request account deletion, ignore this email and change your password immediately.
        </p>
      </div>
    </div>
    """
    return subject, html_body, text_body


def build_admin_otp_email(otp: str, action_label: str, purpose: str = "admin_change_username"):
    subject = (
        "QUEQE X – Password Change Verification"
        if purpose == "admin_change_password"
        else "QUEQE X – Admin Account Security"
    )
    text_body = (
        f"QUEQE X – Admin Security Verification\n\n"
        f"Requested Action: {action_label}\n"
        f"Your 6-digit Admin Verification OTP is: {otp}\n\n"
        f"This OTP will expire in 5 minutes.\n"
        f"Security Warning: If you did not initiate this change, secure your admin account immediately and do not share this OTP.\n"
    )
    html_body = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:520px;margin:0 auto;background:#F8FAFC;padding:24px;border-radius:12px;">
      <div style="background:#14213D;color:#FFFFFF;padding:18px 22px;border-radius:10px 10px 0 0;">
        <h2 style="margin:0;font-size:20px;">QUEQE X • Admin Security</h2>
        <p style="margin:4px 0 0;color:#FCA311;font-size:12px;font-weight:600;">Account & Security Verification</p>
      </div>
      <div style="background:#FFFFFF;padding:24px;border:1px solid #E2E8F0;border-top:none;border-radius:0 0 10px 10px;">
        <p style="margin-top:0;color:#0F172A;">A sensitive administrative account change was requested:</p>
        <p style="background:#F1F5F9;padding:10px 14px;border-radius:8px;color:#14213D;font-weight:700;">Action: {action_label}</p>
        <div style="text-align:center;margin:22px 0;">
          <span style="display:inline-block;background:#FEF3C7;border:2px dashed #FCA311;color:#14213D;font-size:30px;font-weight:800;letter-spacing:8px;padding:12px 24px;border-radius:10px;">{otp}</span>
        </div>
        <p style="color:#0F172A;font-size:14px;"><strong>Expiry Notice:</strong> This OTP expires in <strong>5 minutes</strong>.</p>
        <p style="color:#DC2626;font-size:13px;background:#FEE2E2;padding:10px 12px;border-radius:8px;margin-bottom:0;">
          <strong>Security Warning:</strong> Never share this OTP. If you did not request this action, ignore this email and review your admin audit log.
        </p>
      </div>
    </div>
    """
    return subject, html_body, text_body


def create_and_send_otp(db, purpose: str, target_email: str, admin_id=None, student_name: str = "Student", action_label: str = ""):
    now = datetime.now()
    latest = db.execute(
        """SELECT id, last_sent_at FROM OTP_Verifications
           WHERE purpose = ? AND LOWER(target_email) = LOWER(?) AND is_used = 0 AND is_invalidated = 0
           ORDER BY id DESC LIMIT 1""",
        (purpose, target_email),
    ).fetchone()

    if latest:
        last_sent = datetime.fromisoformat(latest["last_sent_at"])
        elapsed = (now - last_sent).total_seconds()
        if elapsed < OTP_RESEND_COOLDOWN_SECONDS:
            wait_sec = int(OTP_RESEND_COOLDOWN_SECONDS - elapsed) + 1
            raise ValueError(f"Please wait {wait_sec} seconds before requesting another OTP.")

    # Generate cryptographically secure 6-digit OTP
    otp_code = f"{secrets.randbelow(900000) + 100000}"
    otp_hash = generate_password_hash(otp_code)
    expires_at = (now + timedelta(minutes=OTP_EXPIRY_MINUTES)).isoformat()
    sent_at = now.isoformat()

    if purpose == "student_register":
        subject, html_body, text_body = build_student_otp_email(otp_code, student_name)
    elif purpose == "student_delete_account":
        subject, html_body, text_body = build_student_delete_otp_email(otp_code, student_name)
    else:
        subject, html_body, text_body = build_admin_otp_email(otp_code, action_label, purpose=purpose)

    # Send email first; if SMTP fails or is unconfigured, do not invalidate or store a broken OTP
    send_email_smtp(target_email, subject, html_body, text_body)

    # Invalidate any previous active OTPs for this purpose & target
    db.execute(
        """UPDATE OTP_Verifications
           SET is_invalidated = 1
           WHERE purpose = ? AND LOWER(target_email) = LOWER(?) AND is_used = 0 AND is_invalidated = 0""",
        (purpose, target_email),
    )

    db.execute(
        """INSERT INTO OTP_Verifications
           (purpose, target_email, admin_id, otp_hash, attempts, max_attempts, expires_at, last_sent_at)
           VALUES (?, ?, ?, ?, 0, ?, ?, ?)""",
        (purpose, target_email.lower(), admin_id, otp_hash, OTP_MAX_ATTEMPTS, expires_at, sent_at),
    )
    db.commit()


def verify_otp_record(db, purpose: str, target_email: str, otp_input: str):
    otp_input = (otp_input or "").strip()
    if not otp_input.isdigit() or len(otp_input) != 6:
        return False, "Please enter a valid 6-digit OTP."

    record = db.execute(
        """SELECT * FROM OTP_Verifications
           WHERE purpose = ? AND LOWER(target_email) = LOWER(?) AND is_used = 0 AND is_invalidated = 0
           ORDER BY id DESC LIMIT 1""",
        (purpose, target_email),
    ).fetchone()

    if not record:
        return False, "No active OTP found. Please request a new OTP."

    if datetime.now() > datetime.fromisoformat(record["expires_at"]):
        db.execute("UPDATE OTP_Verifications SET is_invalidated = 1 WHERE id = ?", (record["id"],))
        db.commit()
        return False, "OTP has expired (5-minute limit). Please request a new OTP."

    if record["attempts"] >= record["max_attempts"]:
        db.execute("UPDATE OTP_Verifications SET is_invalidated = 1 WHERE id = ?", (record["id"],))
        db.commit()
        return False, "Maximum verification attempts exceeded. Please request a new OTP."

    if not check_password_hash(record["otp_hash"], otp_input):
        new_attempts = record["attempts"] + 1
        invalidate = 1 if new_attempts >= record["max_attempts"] else 0
        db.execute(
            "UPDATE OTP_Verifications SET attempts = ?, is_invalidated = ? WHERE id = ?",
            (new_attempts, invalidate, record["id"]),
        )
        db.commit()
        remaining = record["max_attempts"] - new_attempts
        if remaining <= 0:
            return False, "Maximum verification attempts exceeded. Please request a new OTP."
        return False, f"Incorrect OTP. {remaining} attempt(s) remaining."

    db.execute("UPDATE OTP_Verifications SET is_used = 1 WHERE id = ?", (record["id"],))
    db.commit()
    return True, "OTP verified."
