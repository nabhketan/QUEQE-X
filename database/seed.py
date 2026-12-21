import os
import sqlite3
from pathlib import Path
from werkzeug.security import generate_password_hash
from config import Config

FOOD_SVG_DIR = Path(Config.UPLOAD_FOLDER)

FOOD_SVGS = {
    "poha.svg": ("#FEF3C7", "#D97706", "Masala Poha"),
    "masala-dosa.svg": ("#FFEDD5", "#EA580C", "Masala Dosa"),
    "aloo-paratha.svg": ("#FEF9C3", "#CA8A04", "Aloo Paratha"),
    "samosa.svg": ("#FEE2E2", "#DC2626", "Crispy Samosa"),
    "paneer-puff.svg": ("#FCE7F3", "#DB2777", "Paneer Puff"),
    "veg-sandwich.svg": ("#DCFCE7", "#16A34A", "Grilled Sandwich"),
    "thali.svg": ("#DBEAFE", "#2563EB", "Deluxe Thali"),
    "rajma-chawal.svg": ("#E0E7FF", "#4F46E5", "Rajma Chawal"),
    "chicken-biryani.svg": ("#FFE4E6", "#E11D48", "Chicken Biryani"),
    "cold-coffee.svg": ("#F3E8FF", "#9333EA", "Cold Coffee"),
    "masala-chai.svg": ("#FEF3C7", "#B45309", "Masala Chai"),
    "mango-shake.svg": ("#FEF08A", "#EAB308", "Mango Shake"),
    "veg-burger.svg": ("#DCFCE7", "#15803D", "Cheese Burger"),
    "hakka-noodles.svg": ("#FFEDD5", "#C2410C", "Hakka Noodles"),
    "chicken-roll.svg": ("#FEE2E2", "#B91C1C", "Chicken Roll"),
    "default-food.svg": ("#E2E8F0", "#14213D", "Fresh Meal"),
}


def ensure_food_svgs():
    FOOD_SVG_DIR.mkdir(parents=True, exist_ok=True)
    for filename, (bg, fg, label) in FOOD_SVGS.items():
        path = FOOD_SVG_DIR / filename
        if not path.exists():
            svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="400" height="260" viewBox="0 0 400 260">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{bg}"/>
      <stop offset="100%" stop-color="#FFFFFF"/>
    </linearGradient>
  </defs>
  <rect width="400" height="260" rx="18" fill="url(#g)"/>
  <circle cx="200" cy="112" r="56" fill="{fg}" opacity="0.15"/>
  <circle cx="200" cy="112" r="40" fill="{fg}" opacity="0.25"/>
  <path d="M182 108c0-10 8-18 18-18s18 8 18 18h-36zm-6 8h48c0 13-11 24-24 24s-24-11-24-24z" fill="{fg}"/>
  <text x="200" y="205" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="20" font-weight="700" fill="#14213D">{label}</text>
</svg>"""
            path.write_text(svg, encoding="utf-8")


def seed_database():
    ensure_food_svgs()
    conn = sqlite3.connect(Config.SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")

    # 1. Canteen_Settings
    if conn.execute("SELECT COUNT(*) FROM Canteen_Settings").fetchone()[0] == 0:
        conn.execute(
            """INSERT INTO Canteen_Settings
               (id, canteen_name, is_open, is_paused, operating_hours, avg_prep_time_minutes, active_counters, notify_on_ready)
               VALUES (1, 'QUEQE X Central Canteen', 1, 0, '08:00 AM - 08:00 PM', 8, 3, 1)"""
        )

    # 2. Default Admin
    if conn.execute("SELECT COUNT(*) FROM Admins").fetchone()[0] == 0:
        conn.execute(
            """INSERT INTO Admins (name, username, email, role, password_hash, is_email_verified, is_default_password)
               VALUES (?, ?, ?, ?, ?, 1, 1)""",
            ("Canteen Manager", "admin", "queqex@gmail.com", "admin", generate_password_hash("admin@123")),
        )
        conn.execute(
            """INSERT INTO Admins (name, username, email, role, password_hash, is_email_verified, is_default_password)
               VALUES (?, ?, ?, ?, ?, 1, 1)""",
            ("Kitchen Staff", "staff", "staff@queqex.edu", "staff", generate_password_hash("Staff@123")),
        )

    # 3. Demo Student
    if conn.execute("SELECT COUNT(*) FROM Students").fetchone()[0] == 0:
        students = [
            ("Aarav Sharma", "STU2026001", "aarav@college.edu", "9876543210", generate_password_hash("Student@123"), 1),
            ("Priya Patel", "STU2026002", "priya@college.edu", "9876543211", generate_password_hash("Student@123"), 1),
            ("Rohan Verma", "STU2026003", "rohan@college.edu", "9876543212", generate_password_hash("Student@123"), 1),
        ]
        conn.executemany(
            "INSERT INTO Students (name, student_id, email, phone, password_hash, is_email_verified) VALUES (?, ?, ?, ?, ?, ?)",
            students,
        )

    # 4. Categories
    if conn.execute("SELECT COUNT(*) FROM Categories").fetchone()[0] == 0:
        cats = [
            ("Breakfast", "breakfast", 1),
            ("Snacks", "snacks", 2),
            ("Main Course", "main-course", 3),
            ("Beverages", "beverages", 4),
            ("Fast Food", "fast-food", 5),
        ]
        conn.executemany("INSERT INTO Categories (name, slug, display_order) VALUES (?, ?, ?)", cats)

    # 5. Inventory
    if conn.execute("SELECT COUNT(*) FROM Inventory").fetchone()[0] == 0:
        inv_items = [
            ("Poha Mix", "plates", 40, 10, 0),
            ("Dosa Batter", "plates", 35, 8, 0),
            ("Paratha Dough", "pcs", 30, 8, 0),
            ("Samosa Stock", "pcs", 60, 15, 0),
            ("Paneer Puff Stock", "pcs", 25, 6, 0),
            ("Sandwich Bread", "loaves", 20, 5, 0),
            ("Thali Portions", "plates", 45, 10, 0),
            ("Rajma Chawal Portions", "plates", 30, 8, 0),
            ("Chicken Biryani Portions", "plates", 22, 6, 0),
            ("Cold Coffee Base", "cups", 50, 12, 0),
            ("Chai Leaves & Milk", "cups", 80, 15, 0),
            ("Mango Pulp", "cups", 0, 5, 1),
            ("Burger Buns & Patties", "pcs", 32, 8, 0),
            ("Noodles Pack", "plates", 28, 6, 0),
            ("Chicken Roll Wraps", "pcs", 18, 5, 0),
        ]
        conn.executemany(
            "INSERT INTO Inventory (item_name, unit, quantity, low_stock_threshold, is_out_of_stock) VALUES (?, ?, ?, ?, ?)",
            inv_items,
        )

    # 6. Menu_Items
    if conn.execute("SELECT COUNT(*) FROM Menu_Items").fetchone()[0] == 0:
        cat_map = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM Categories").fetchall()}
        inv_map = {r["item_name"]: r["id"] for r in conn.execute("SELECT id, item_name FROM Inventory").fetchall()}
        menu = [
            (cat_map["Breakfast"], "Indori Masala Poha", "Flattened rice cooked with mustard seeds, peanuts, curry leaves & sev.", 35.0, "/static/uploads/food/poha.svg", 1, 1, 4, inv_map["Poha Mix"]),
            (cat_map["Breakfast"], "Crispy Masala Dosa", "South Indian crepe stuffed with spiced potato mash, served with sambar & chutney.", 65.0, "/static/uploads/food/masala-dosa.svg", 1, 1, 8, inv_map["Dosa Batter"]),
            (cat_map["Breakfast"], "Aloo Paratha & Curd", "Whole wheat flatbread stuffed with spiced potatoes, served with fresh curd & pickle.", 55.0, "/static/uploads/food/aloo-paratha.svg", 1, 1, 7, inv_map["Paratha Dough"]),
            (cat_map["Snacks"], "Punjabi Samosa (2 pcs)", "Golden crispy pastry filled with spiced potatoes & peas, served with mint chutney.", 30.0, "/static/uploads/food/samosa.svg", 1, 1, 3, inv_map["Samosa Stock"]),
            (cat_map["Snacks"], "Baked Paneer Puff", "Flaky puff pastry filled with tandoori-spiced cottage cheese.", 40.0, "/static/uploads/food/paneer-puff.svg", 1, 1, 4, inv_map["Paneer Puff Stock"]),
            (cat_map["Snacks"], "Bombay Grilled Sandwich", "Triple-layer toasted sandwich with veggies, green chutney & melted cheese.", 60.0, "/static/uploads/food/veg-sandwich.svg", 1, 1, 6, inv_map["Sandwich Bread"]),
            (cat_map["Main Course"], "College Deluxe Thali", "Dal tadka, paneer sabzi, 3 rotis, steamed rice, salad & sweet.", 110.0, "/static/uploads/food/thali.svg", 1, 1, 10, inv_map["Thali Portions"]),
            (cat_map["Main Course"], "Homestyle Rajma Chawal", "Slow-cooked red kidney beans curry served over fragrant basmati rice.", 80.0, "/static/uploads/food/rajma-chawal.svg", 1, 1, 6, inv_map["Rajma Chawal Portions"]),
            (cat_map["Main Course"], "Hyderabadi Chicken Biryani", "Aromatic basmati rice layered with marinated chicken & whole spices, with raita.", 140.0, "/static/uploads/food/chicken-biryani.svg", 0, 1, 12, inv_map["Chicken Biryani Portions"]),
            (cat_map["Beverages"], "Iced Cold Coffee", "Rich espresso blended with chilled milk, ice cream & chocolate drizzle.", 50.0, "/static/uploads/food/cold-coffee.svg", 1, 1, 3, inv_map["Cold Coffee Base"]),
            (cat_map["Beverages"], "Adrak Masala Chai", "Freshly brewed Indian spiced tea with ginger & cardamom.", 20.0, "/static/uploads/food/masala-chai.svg", 1, 1, 3, inv_map["Chai Leaves & Milk"]),
            (cat_map["Beverages"], "Alphonso Mango Shake", "Thick creamy mango milkshake topped with diced mango (Seasonal).", 60.0, "/static/uploads/food/mango-shake.svg", 1, 0, 4, inv_map["Mango Pulp"]),
            (cat_map["Fast Food"], "Crispy Veg Cheese Burger", "Herb-crusted veggie patty with cheddar, lettuce & chipotle mayo.", 75.0, "/static/uploads/food/veg-burger.svg", 1, 1, 7, inv_map["Burger Buns & Patties"]),
            (cat_map["Fast Food"], "Veg Hakka Noodles", "Wok-tossed noodles with crunchy bell peppers, cabbage & soy-garlic sauce.", 85.0, "/static/uploads/food/hakka-noodles.svg", 1, 1, 8, inv_map["Noodles Pack"]),
            (cat_map["Fast Food"], "Peri-Peri Chicken Roll", "Soft paratha wrap stuffed with grilled peri-peri chicken & mint mayo.", 95.0, "/static/uploads/food/chicken-roll.svg", 0, 1, 8, inv_map["Chicken Roll Wraps"]),
        ]
        conn.executemany(
            """INSERT INTO Menu_Items
               (category_id, name, description, price, image_url, is_veg, is_available, prep_time_minutes, inventory_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            menu,
        )

    # 7. Sample Orders & Queue (so both dashboards have realistic live & historical data)
    if conn.execute("SELECT COUNT(*) FROM Orders").fetchone()[0] == 0:
        stu_rows = conn.execute("SELECT id FROM Students ORDER BY id").fetchall()
        menu_rows = {r["name"]: r for r in conn.execute("SELECT id, name, price FROM Menu_Items").fetchall()}

        sample_orders = [
            # Completed orders earlier today
            ("QX-1001", "T-001", stu_rows[0]["id"], "Completed", "Cash at Canteen", "Paid", 85.0, 8, "datetime('now', 'localtime', '-3 hours')", "datetime('now', 'localtime', '-178 minutes')", "datetime('now', 'localtime', '-175 minutes')", "datetime('now', 'localtime', '-168 minutes')", "datetime('now', 'localtime', '-165 minutes')"),
            ("QX-1002", "T-002", stu_rows[1]["id"], "Completed", "Simulated UPI", "Paid", 140.0, 12, "datetime('now', 'localtime', '-2 hours')", "datetime('now', 'localtime', '-118 minutes')", "datetime('now', 'localtime', '-115 minutes')", "datetime('now', 'localtime', '-104 minutes')", "datetime('now', 'localtime', '-100 minutes')"),
            # Active orders in queue right now
            ("QX-1003", "T-003", stu_rows[1]["id"], "Preparing", "Simulated UPI", "Paid", 110.0, 6, "datetime('now', 'localtime', '-10 minutes')", "datetime('now', 'localtime', '-9 minutes')", "datetime('now', 'localtime', '-6 minutes')", None, None),
            ("QX-1004", "T-004", stu_rows[2]["id"], "Order Accepted", "Cash at Canteen", "Pending", 95.0, 10, "datetime('now', 'localtime', '-4 minutes')", "datetime('now', 'localtime', '-3 minutes')", None, None, None),
            ("QX-1005", "T-005", stu_rows[0]["id"], "Order Placed", "Cash at Canteen", "Pending", 80.0, 12, "datetime('now', 'localtime', '-1 minutes')", None, None, None, None),
        ]

        order_items_map = {
            "QX-1001": [("Indori Masala Poha", 1), ("Iced Cold Coffee", 1)],
            "QX-1002": [("Hyderabadi Chicken Biryani", 1)],
            "QX-1003": [("College Deluxe Thali", 1)],
            "QX-1004": [("Peri-Peri Chicken Roll", 1)],
            "QX-1005": [("Homestyle Rajma Chawal", 1)],
        }

        for o in sample_orders:
            code, token, sid, status, pmethod, pstatus, total, wait, c_at, a_at, p_at, r_at, comp_at = o
            sql = f"""INSERT INTO Orders
                (order_code, token_number, student_id, status, payment_method, payment_status, total_amount, estimated_wait_minutes,
                 created_at, accepted_at, preparing_at, ready_at, completed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?,
                 {c_at}, {a_at if a_at else 'NULL'}, {p_at if p_at else 'NULL'}, {r_at if r_at else 'NULL'}, {comp_at if comp_at else 'NULL'})"""
            cur = conn.execute(sql, (code, token, sid, status, pmethod, pstatus, total, wait))
            oid = cur.lastrowid

            for item_name, qty in order_items_map[code]:
                m = menu_rows[item_name]
                conn.execute(
                    """INSERT INTO Order_Items (order_id, menu_item_id, item_name, unit_price, quantity, subtotal)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (oid, m["id"], m["name"], m["price"], qty, m["price"] * qty),
                )

            if status in ("Order Placed", "Order Accepted", "Preparing", "Ready for Pickup"):
                pos = {"Preparing": 1, "Order Accepted": 2, "Order Placed": 3}.get(status, 1)
                q_status = "Preparing" if status == "Preparing" else "Waiting"
                conn.execute(
                    """INSERT INTO Queue (order_id, token_number, queue_position, status, estimated_wait_minutes)
                       VALUES (?, ?, ?, ?, ?)""",
                    (oid, token, pos, q_status, wait),
                )

        conn.execute(
            """INSERT INTO Notifications (student_id, order_id, title, message, is_read)
               VALUES (?, ?, ?, ?, 0)""",
            (stu_rows[0]["id"], 5, "Order Placed", "Your order QX-1005 (Token T-005) has been placed and is in the queue."),
        )

    conn.commit()
    conn.close()
