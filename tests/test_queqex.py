import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app


@pytest.fixture
def client(tmp_path):
    db_file = tmp_path / "test_queqex.db"
    app = create_app({"TESTING": True, "SQLITE_PATH": str(db_file)})
    app.config["TEST_DB_PATH"] = str(db_file)
    with app.test_client() as test_client:
        yield test_client


def _capture_otp_sender(captured_list):
    def fake_send(to_email, subject, html_body, text_body):
        import re
        m = re.search(r"\b(\d{6})\b", text_body)
        captured_list.append({"to": to_email, "subject": subject, "otp": m.group(1) if m else None})
    return fake_send


def test_admin_new_and_old_credentials(client):
    # Old password must fail
    old_res = client.post("/api/auth/admin/login", json={"identifier": "admin", "password": "Admin@123"})
    assert old_res.status_code == 401

    # New default credentials must succeed
    new_res = client.post("/api/auth/admin/login", json={"identifier": "admin", "password": "admin@123"})
    assert new_res.status_code == 200
    assert new_res.get_json()["admin"]["username"] == "admin"
    assert new_res.get_json()["admin"]["is_default_password"] is True


def test_landing_and_rbac_protection(client):
    assert client.get("/").status_code == 200
    assert client.get("/student/app").status_code == 302
    assert client.get("/admin/dashboard").status_code == 302
    assert client.get("/api/admin/orders").status_code == 403
    assert client.get("/api/admin/security/status").status_code == 403


def test_student_cannot_access_admin_api(client):
    res = client.post(
        "/api/auth/student/login",
        json={"identifier": "aarav@college.edu", "password": "Student@123"},
    )
    assert res.status_code == 200
    assert client.get("/api/admin/orders").status_code == 403
    assert client.get("/api/admin/security/status").status_code == 403
    assert client.get("/admin/dashboard").status_code == 302


def test_student_registration_requires_otp_and_rejects_bad_or_expired_otp(client):
    # Direct registration without OTP is blocked
    blocked = client.post(
        "/api/auth/student/register",
        json={
            "name": "No OTP",
            "student_id": "STU2026888",
            "email": "nootp@college.edu",
            "phone": "9876543210",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert blocked.status_code == 400

    # Missing SMTP config returns clear error instead of pretending
    with patch.dict("os.environ", {"SMTP_HOST": "", "SMTP_USERNAME": "", "SMTP_PASSWORD": "", "SENDER_EMAIL": ""}):
        no_smtp = client.post(
            "/api/auth/student/send-otp",
            json={
                "name": "No SMTP",
                "student_id": "STU2026888",
                "email": "nosmtp@college.edu",
                "phone": "9876543210",
                "password": "Password123",
                "confirm_password": "Password123",
            },
        )
        assert no_smtp.status_code == 500
        assert "smtp" in no_smtp.get_json()["error"].lower()

    sent = []
    reg_payload = {
        "name": "OTP Student",
        "student_id": "STU2026999",
        "email": "test999@college.edu",
        "phone": "9876500000",
        "password": "Password123",
        "confirm_password": "Password123",
    }
    with patch("routes.otp_service.send_email_smtp", side_effect=_capture_otp_sender(sent)):
        otp_res = client.post("/api/auth/student/send-otp", json=reg_payload)
        assert otp_res.status_code == 200
        assert len(sent) == 1
        valid_otp = sent[0]["otp"]

        # Cooldown rejects immediate resend
        cd_res = client.post("/api/auth/student/send-otp", json=reg_payload)
        assert cd_res.status_code == 429

    # Incorrect OTP is rejected
    bad_verify = client.post("/api/auth/student/verify-register", json={**reg_payload, "otp": "000000"})
    assert bad_verify.status_code == 400
    assert "incorrect" in bad_verify.get_json()["error"].lower()

    # Valid OTP completes registration
    ok_verify = client.post("/api/auth/student/verify-register", json={**reg_payload, "otp": valid_otp})
    assert ok_verify.status_code == 201
    assert ok_verify.get_json()["student"]["email"] == "test999@college.edu"


def test_expired_otp_rejected(client):
    sent = []
    reg_payload = {
        "name": "Expired OTP Student",
        "student_id": "STU2026777",
        "email": "exp777@college.edu",
        "phone": "9876500777",
        "password": "Password123",
        "confirm_password": "Password123",
    }
    with patch("routes.otp_service.send_email_smtp", side_effect=_capture_otp_sender(sent)):
        assert client.post("/api/auth/student/send-otp", json=reg_payload).status_code == 200
        otp_code = sent[0]["otp"]

    # Force expiry in SQLite
    db_path = client.application.config["TEST_DB_PATH"]
    conn = sqlite3.connect(db_path)
    past = (datetime.now() - timedelta(minutes=6)).isoformat()
    conn.execute("UPDATE OTP_Verifications SET expires_at = ?", (past,))
    conn.commit()
    conn.close()

    res = client.post("/api/auth/student/verify-register", json={**reg_payload, "otp": otp_code})
    assert res.status_code == 400
    assert "expired" in res.get_json()["error"].lower()


def test_admin_username_and_password_change_require_otp(client):
    assert client.post("/api/auth/admin/login", json={"identifier": "admin", "password": "admin@123"}).status_code == 200
    sec_status = client.get("/api/admin/security/status").get_json()
    assert sec_status["admin"]["email"] == "queqex@gmail.com"

    # Cannot change username without OTP
    no_otp_user = client.put("/api/admin/security/change-username", json={"new_username": "superadmin", "otp": "123456"})
    assert no_otp_user.status_code == 400

    # Send OTP for username change
    sent = []
    with patch("routes.otp_service.send_email_smtp", side_effect=_capture_otp_sender(sent)):
        r1 = client.post("/api/admin/security/send-otp", json={"action": "change_username", "new_username": "superadmin"})
        assert r1.status_code == 200
        assert sent[0]["to"] == "queqex@gmail.com"
        assert sent[0]["subject"] == "QUEQE X – Admin Account Security"
        user_otp = sent[0]["otp"]

    ok_user = client.put("/api/admin/security/change-username", json={"new_username": "superadmin", "otp": user_otp})
    assert ok_user.status_code == 200
    assert ok_user.get_json()["username"] == "superadmin"

    # Send OTP for password change
    with patch("routes.otp_service.send_email_smtp", side_effect=_capture_otp_sender(sent)):
        r2 = client.post(
            "/api/admin/security/send-otp",
            json={"action": "change_password", "new_password": "NewSecurePassword1!", "confirm_password": "NewSecurePassword1!"},
        )
        assert r2.status_code == 200
        assert sent[1]["to"] == "queqex@gmail.com"
        assert sent[1]["subject"] == "QUEQE X – Password Change Verification"
        pw_otp = sent[1]["otp"]

    ok_pw = client.put(
        "/api/admin/security/change-password",
        json={"new_password": "NewSecurePassword1!", "confirm_password": "NewSecurePassword1!", "otp": pw_otp},
    )
    assert ok_pw.status_code == 200
    assert ok_pw.get_json()["require_relogin"] is True

    # Session cleared -> must re-login with new username & password
    assert client.get("/api/admin/security/status").status_code == 403
    assert client.post("/api/auth/admin/login", json={"identifier": "superadmin", "password": "admin@123"}).status_code == 401
    assert client.post("/api/auth/admin/login", json={"identifier": "superadmin", "password": "NewSecurePassword1!"}).status_code == 200


def test_end_to_end_order_queue_and_admin_sync(client):
    assert client.post("/api/auth/student/login", json={"identifier": "aarav@college.edu", "password": "Student@123"}).status_code == 200
    menu_res = client.get("/api/student/menu")
    avail_item = next(i for i in menu_res.get_json()["items"] if i["effective_available"])

    order_res = client.post(
        "/api/student/orders",
        json={"items": [{"menu_item_id": avail_item["id"], "quantity": 2}], "payment_method": "Simulated UPI"},
    )
    assert order_res.status_code == 201
    order = order_res.get_json()["order"]
    order_id = order["id"]

    client.post("/api/auth/student/logout")
    assert client.post("/api/auth/admin/login", json={"identifier": "admin", "password": "admin@123"}).status_code == 200

    for next_status in ["Order Accepted", "Preparing", "Ready for Pickup", "Completed"]:
        upd = client.put(f"/api/admin/orders/{order_id}/status", json={"status": next_status})
        assert upd.status_code == 200
        assert upd.get_json()["order"]["status"] == next_status

    client.post("/api/auth/admin/logout")
    assert client.post("/api/auth/student/login", json={"identifier": "aarav@college.edu", "password": "Student@123"}).status_code == 200
    detail = client.get(f"/api/student/orders/{order_id}")
    assert detail.status_code == 200
    assert detail.get_json()["order"]["status"] == "Completed"


def test_canteen_pause_and_inventory_sync(client):
    assert client.post("/api/auth/admin/login", json={"identifier": "admin", "password": "admin@123"}).status_code == 200
    inv = client.get("/api/admin/inventory").get_json()["inventory"]
    poha_inv = next(i for i in inv if "Poha" in i["item_name"])
    client.put(f"/api/admin/inventory/{poha_inv['id']}", json={"quantity": 0, "is_out_of_stock": True})
    menu = client.get("/api/admin/menu").get_json()["items"]
    assert next(m for m in menu if m["inventory_id"] == poha_inv["id"])["is_available"] == 0

    assert client.put("/api/admin/queue/settings", json={"is_paused": True}).status_code == 200
    client.post("/api/auth/admin/logout")

    assert client.post("/api/auth/student/login", json={"identifier": "aarav@college.edu", "password": "Student@123"}).status_code == 200
    s_menu = client.get("/api/student/menu").get_json()["items"]
    avail = next(i for i in s_menu if i["effective_available"])
    fail_order = client.post("/api/student/orders", json={"items": [{"menu_item_id": avail["id"], "quantity": 1}]})
    assert fail_order.status_code == 400
    assert "paused" in fail_order.get_json()["error"].lower()


def test_theme_toggle_and_persistence_markup_present(client):
    for route in ["/", "/student/login", "/admin/login"]:
        html = client.get(route).get_data(as_text=True)
        assert "toggleTheme()" in html
        assert "queqex_theme" in html


def test_student_self_delete_blocks_active_order_and_preserves_completed_analytics(client):
    # Login as Aarav (STU2026001) who has an active sample order QX-1005
    assert client.post("/api/auth/student/login", json={"identifier": "aarav@college.edu", "password": "Student@123"}).status_code == 200

    # Active order blocks deletion
    blocked = client.post("/api/student/delete-account/send-otp", json={"password": "Student@123"})
    assert blocked.status_code == 400
    assert "active" in blocked.get_json()["error"].lower()

    # Admin completes Aarav's active order QX-1005
    client.post("/api/auth/student/logout")
    assert client.post("/api/auth/admin/login", json={"identifier": "admin", "password": "admin@123"}).status_code == 200
    orders = client.get("/api/admin/orders").get_json()["orders"]
    aarav_active = next(o for o in orders if o["order_code"] == "QX-1005")
    assert client.put(f"/api/admin/orders/{aarav_active['id']}/status", json={"status": "Completed"}).status_code == 200
    before_revenue = client.get("/api/admin/analytics?range=all").get_json()["summary"]["total_revenue"]
    client.post("/api/auth/admin/logout")

    # Log back in as Aarav and delete account with password + OTP
    assert client.post("/api/auth/student/login", json={"identifier": "aarav@college.edu", "password": "Student@123"}).status_code == 200

    # Wrong password rejected
    assert client.post("/api/student/delete-account/send-otp", json={"password": "WrongPassword"}).status_code == 401

    sent = []
    with patch("routes.otp_service.send_email_smtp", side_effect=_capture_otp_sender(sent)):
        otp_res = client.post("/api/student/delete-account/send-otp", json={"password": "Student@123"})
        assert otp_res.status_code == 200
        assert sent[0]["to"] == "aarav@college.edu"
        del_otp = sent[0]["otp"]

    # Wrong OTP rejected
    assert client.delete("/api/student/delete-account", json={"password": "Student@123", "otp": "000000"}).status_code == 400

    # Valid OTP deletes account & clears session
    ok_del = client.delete("/api/student/delete-account", json={"password": "Student@123", "otp": del_otp})
    assert ok_del.status_code == 200
    assert client.get("/api/student/profile").status_code == 401
    assert client.post("/api/auth/student/login", json={"identifier": "aarav@college.edu", "password": "Student@123"}).status_code == 401

    # Admin analytics & revenue remain completely intact
    assert client.post("/api/auth/admin/login", json={"identifier": "admin", "password": "admin@123"}).status_code == 200
    after_revenue = client.get("/api/admin/analytics?range=all").get_json()["summary"]["total_revenue"]
    assert after_revenue == before_revenue
    admin_orders = client.get("/api/admin/orders").get_json()["orders"]
    assert any(o["order_code"] == "QX-1005" and o["student_name"] == "Deleted Student" for o in admin_orders)


def test_admin_delete_student_requires_otp_and_preserves_orders(client):
    assert client.post("/api/auth/admin/login", json={"identifier": "admin", "password": "admin@123"}).status_code == 200

    # Complete Rohan's (STU2026003) active order QX-1004 first
    orders = client.get("/api/admin/orders").get_json()["orders"]
    rohan_order = next(o for o in orders if o["order_code"] == "QX-1004")
    assert client.put(f"/api/admin/orders/{rohan_order['id']}/status", json={"status": "Completed"}).status_code == 200

    students = client.get("/api/admin/students?q=rohan").get_json()["students"]
    rohan = students[0]

    # Cannot delete without OTP
    assert client.delete(f"/api/admin/students/{rohan['id']}", json={"otp": "123456"}).status_code == 400

    sent = []
    with patch("routes.otp_service.send_email_smtp", side_effect=_capture_otp_sender(sent)):
        otp_res = client.post(f"/api/admin/students/{rohan['id']}/delete-otp")
        assert otp_res.status_code == 200
        assert sent[0]["to"] == "queqex@gmail.com"
        admin_otp = sent[0]["otp"]

    del_res = client.delete(f"/api/admin/students/{rohan['id']}", json={"otp": admin_otp})
    assert del_res.status_code == 200
    assert len(client.get("/api/admin/students?q=rohan").get_json()["students"]) == 0
    assert any(o["order_code"] == "QX-1004" for o in client.get("/api/admin/orders").get_json()["orders"])
