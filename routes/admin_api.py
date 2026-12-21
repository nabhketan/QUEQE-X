import os
import uuid
from flask import Blueprint, jsonify, request
from werkzeug.utils import secure_filename
from config import Config
from database.db import get_db
from routes.auth import admin_required
from routes.queue_helpers import get_canteen_settings, get_canteen_status_summary, recalculate_queue

admin_api_bp = Blueprint("admin_api", __name__)

VALID_STATUSES = {
    "Order Placed",
    "Order Accepted",
    "Preparing",
    "Ready for Pickup",
    "Completed",
    "Cancelled",
}


def _allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_EXTENSIONS


def _attach_admin_order_details(db, orders):
    if not orders:
        return []
    order_ids = [o["id"] for o in orders]
    placeholders = ",".join("?" for _ in order_ids)
    items = db.execute(
        f"SELECT * FROM Order_Items WHERE order_id IN ({placeholders}) ORDER BY id",
        order_ids,
    ).fetchall()
    queue_rows = db.execute(
        f"SELECT * FROM Queue WHERE order_id IN ({placeholders})",
        order_ids,
    ).fetchall()

    items_by_order = {}
    for it in items:
        items_by_order.setdefault(it["order_id"], []).append(it)
    queue_by_order = {q["order_id"]: q for q in queue_rows}

    res = []
    for o in orders:
        od = dict(o)
        od["items"] = items_by_order.get(o["id"], [])
        q = queue_by_order.get(o["id"])
        od["queue_position"] = q["queue_position"] if q else 0
        res.append(od)
    return res


@admin_api_bp.route("/api/admin/dashboard", methods=["GET"])
@admin_required
def admin_dashboard():
    db = get_db()
    summary = db.execute(
        """SELECT
             COUNT(*) AS total_orders_today,
             SUM(CASE WHEN status IN ('Order Placed', 'Order Accepted') THEN 1 ELSE 0 END) AS pending_orders,
             SUM(CASE WHEN status = 'Preparing' THEN 1 ELSE 0 END) AS preparing_orders,
             SUM(CASE WHEN status = 'Ready for Pickup' THEN 1 ELSE 0 END) AS ready_orders,
             SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END) AS completed_orders,
             SUM(CASE WHEN status != 'Cancelled' THEN total_amount ELSE 0 END) AS total_sales_today
           FROM Orders
           WHERE date(created_at) = date('now', 'localtime')"""
    ).fetchone()

    avg_prep_row = db.execute(
        """SELECT AVG((julianday(ready_at) - julianday(created_at)) * 1440.0) AS avg_mins
           FROM Orders
           WHERE ready_at IS NOT NULL"""
    ).fetchone()
    canteen = get_canteen_status_summary(db)
    avg_prep = round(avg_prep_row["avg_mins"], 1) if avg_prep_row and avg_prep_row["avg_mins"] else canteen["avg_prep_time_minutes"]

    # Charts from DB
    hourly = db.execute(
        """SELECT strftime('%H:00', created_at) AS hour_label, COUNT(*) AS order_count
           FROM Orders
           WHERE date(created_at) = date('now', 'localtime')
           GROUP BY strftime('%H', created_at)
           ORDER BY hour_label"""
    ).fetchall()

    daily_trends = db.execute(
        """SELECT date(created_at) AS day, COUNT(*) AS orders,
                  ROUND(SUM(CASE WHEN status != 'Cancelled' THEN total_amount ELSE 0 END), 2) AS revenue
           FROM Orders
           WHERE created_at >= datetime('now', 'localtime', '-6 days')
           GROUP BY date(created_at)
           ORDER BY day"""
    ).fetchall()

    popular_items = db.execute(
        """SELECT oi.item_name, SUM(oi.quantity) AS total_qty
           FROM Order_Items oi
           JOIN Orders o ON oi.order_id = o.id
           WHERE o.status != 'Cancelled'
           GROUP BY oi.item_name
           ORDER BY total_qty DESC
           LIMIT 6"""
    ).fetchall()

    return jsonify({
        "stats": {
            "total_orders_today": summary["total_orders_today"] or 0,
            "pending_orders": summary["pending_orders"] or 0,
            "preparing_orders": summary["preparing_orders"] or 0,
            "ready_orders": summary["ready_orders"] or 0,
            "completed_orders": summary["completed_orders"] or 0,
            "avg_prep_time": avg_prep,
            "current_queue_length": canteen["active_queue_count"],
            "total_sales_today": round(summary["total_sales_today"] or 0, 2),
        },
        "canteen": canteen,
        "charts": {
            "orders_per_hour": hourly,
            "daily_trends": daily_trends,
            "popular_items": popular_items,
        },
    })


@admin_api_bp.route("/api/admin/orders", methods=["GET"])
@admin_required
def admin_orders():
    db = get_db()
    status = (request.args.get("status") or "all").strip()
    search = (request.args.get("q") or "").strip().lower()

    sql = """
        SELECT o.*, COALESCE(s.name, 'Deleted Student') AS student_name,
               COALESCE(s.student_id, 'DELETED') AS student_roll,
               COALESCE(s.phone, '') AS student_phone
        FROM Orders o
        LEFT JOIN Students s ON o.student_id = s.id
        WHERE 1=1
    """
    params = []
    if status != "all":
        if status == "Pending":
            sql += " AND o.status IN ('Order Placed', 'Order Accepted')"
        else:
            sql += " AND o.status = ?"
            params.append(status)

    if search:
        sql += " AND (LOWER(o.token_number) LIKE ? OR LOWER(o.order_code) LIKE ? OR LOWER(s.name) LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%", f"%{search}%"])

    sql += """
        ORDER BY
          CASE o.status
            WHEN 'Order Placed' THEN 1
            WHEN 'Order Accepted' THEN 2
            WHEN 'Preparing' THEN 3
            WHEN 'Ready for Pickup' THEN 4
            WHEN 'Completed' THEN 5
            ELSE 6
          END,
          o.id DESC
    """
    orders = db.execute(sql, params).fetchall()
    return jsonify({"orders": _attach_admin_order_details(db, orders)})


@admin_api_bp.route("/api/admin/orders/<int:order_id>/status", methods=["PUT"])
@admin_required
def admin_update_order_status(order_id):
    db = get_db()
    data = request.get_json(silent=True) or {}
    new_status = (data.get("status") or "").strip()
    if new_status not in VALID_STATUSES:
        return jsonify({"error": f"Invalid status '{new_status}'."}), 400

    order = db.execute("SELECT * FROM Orders WHERE id = ?", (order_id,)).fetchone()
    if not order:
        return jsonify({"error": "Order not found."}), 404

    ts_col = {
        "Order Accepted": "accepted_at",
        "Preparing": "preparing_at",
        "Ready for Pickup": "ready_at",
        "Completed": "completed_at",
        "Cancelled": "cancelled_at",
    }.get(new_status)

    if ts_col:
        if new_status == "Completed":
            db.execute(
                f"UPDATE Orders SET status = ?, payment_status = 'Paid', {ts_col} = datetime('now', 'localtime') WHERE id = ?",
                (new_status, order_id),
            )
        else:
            db.execute(
                f"UPDATE Orders SET status = ?, {ts_col} = datetime('now', 'localtime') WHERE id = ?",
                (new_status, order_id),
            )
    else:
        db.execute("UPDATE Orders SET status = ? WHERE id = ?", (new_status, order_id))

    notif_messages = {
        "Order Accepted": ("Order Accepted", f"Your order {order['order_code']} (Token {order['token_number']}) has been accepted."),
        "Preparing": ("Preparing Your Food", f"Your order {order['order_code']} (Token {order['token_number']}) is now being prepared!"),
        "Ready for Pickup": ("Ready for Pickup!", f"Token {order['token_number']} ({order['order_code']}) is READY! Please collect it from the counter."),
        "Completed": ("Order Completed", f"Order {order['order_code']} (Token {order['token_number']}) has been collected. Enjoy your meal!"),
        "Cancelled": ("Order Cancelled", f"Order {order['order_code']} (Token {order['token_number']}) was cancelled."),
    }
    if new_status in notif_messages:
        title, msg = notif_messages[new_status]
        db.execute(
            "INSERT INTO Notifications (student_id, order_id, title, message) VALUES (?, ?, ?, ?)",
            (order["student_id"], order_id, title, msg),
        )

    db.commit()
    recalculate_queue(db)

    updated = db.execute(
        """SELECT o.*, COALESCE(s.name, 'Deleted Student') AS student_name,
                  COALESCE(s.student_id, 'DELETED') AS student_roll
           FROM Orders o LEFT JOIN Students s ON o.student_id = s.id
           WHERE o.id = ?""",
        (order_id,),
    ).fetchone()
    return jsonify({
        "message": f"Order {order['token_number']} updated to '{new_status}'.",
        "order": _attach_admin_order_details(db, [updated])[0],
    })


@admin_api_bp.route("/api/admin/queue", methods=["GET"])
@admin_required
def admin_queue():
    db = get_db()
    recalculate_queue(db)
    canteen = get_canteen_status_summary(db)
    active_orders = db.execute(
        """SELECT o.*, q.queue_position, q.status AS queue_status,
                  COALESCE(s.name, 'Deleted Student') AS student_name,
                  COALESCE(s.student_id, 'DELETED') AS student_roll
           FROM Orders o
           JOIN Queue q ON o.id = q.order_id
           LEFT JOIN Students s ON o.student_id = s.id
           ORDER BY q.queue_position ASC, o.id ASC"""
    ).fetchall()
    return jsonify({
        "canteen": canteen,
        "queue": _attach_admin_order_details(db, active_orders),
    })


@admin_api_bp.route("/api/admin/queue/settings", methods=["PUT"])
@admin_required
def admin_queue_settings():
    db = get_db()
    data = request.get_json(silent=True) or {}
    current = get_canteen_settings(db)

    is_open = int(bool(data["is_open"])) if "is_open" in data else current["is_open"]
    is_paused = int(bool(data["is_paused"])) if "is_paused" in data else current["is_paused"]
    avg_prep = int(data.get("avg_prep_time_minutes", current["avg_prep_time_minutes"]))
    active_counters = int(data.get("active_counters", current["active_counters"]))

    avg_prep = max(1, min(120, avg_prep))
    active_counters = max(1, min(20, active_counters))

    db.execute(
        """UPDATE Canteen_Settings
           SET is_open = ?, is_paused = ?, avg_prep_time_minutes = ?, active_counters = ?,
               updated_at = datetime('now', 'localtime')
           WHERE id = 1""",
        (is_open, is_paused, avg_prep, active_counters),
    )
    db.commit()
    recalculate_queue(db)
    return jsonify({
        "message": "Queue settings updated.",
        "canteen": get_canteen_status_summary(db),
    })


@admin_api_bp.route("/api/admin/menu", methods=["GET", "POST"])
@admin_required
def admin_menu():
    db = get_db()
    if request.method == "GET":
        categories = db.execute("SELECT * FROM Categories ORDER BY display_order, id").fetchall()
        items = db.execute(
            """SELECT m.*, c.name AS category_name, inv.item_name AS inventory_name, inv.quantity AS inventory_qty
               FROM Menu_Items m
               JOIN Categories c ON m.category_id = c.id
               LEFT JOIN Inventory inv ON m.inventory_id = inv.id
               ORDER BY c.display_order, m.id DESC"""
        ).fetchall()
        inventory = db.execute("SELECT id, item_name, quantity FROM Inventory ORDER BY item_name").fetchall()
        return jsonify({"categories": categories, "items": items, "inventory": inventory})

    # POST: Create menu item (supports multipart/form-data or JSON)
    if request.content_type and "multipart/form-data" in request.content_type:
        form = request.form
        image_file = request.files.get("image")
    else:
        form = request.get_json(silent=True) or {}
        image_file = None

    name = (form.get("name") or "").strip()
    description = (form.get("description") or "").strip()
    try:
        category_id = int(form.get("category_id"))
        price = float(form.get("price"))
        prep_time = int(form.get("prep_time_minutes", 5))
    except (TypeError, ValueError):
        return jsonify({"error": "Valid category, price, and preparation time are required."}), 400

    if not name or price <= 0:
        return jsonify({"error": "Item name and positive price are required."}), 400

    is_veg = 1 if str(form.get("is_veg", "1")).lower() in ("1", "true", "yes", "on") else 0
    is_available = 1 if str(form.get("is_available", "1")).lower() in ("1", "true", "yes", "on") else 0
    inv_id = form.get("inventory_id")
    inventory_id = int(inv_id) if inv_id not in (None, "", "null") else None

    image_url = (form.get("image_url") or "").strip() or "/static/uploads/food/default-food.svg"
    if image_file and image_file.filename:
        if not _allowed_file(image_file.filename):
            return jsonify({"error": "Unsupported image format. Use PNG, JPG, WEBP, GIF, or SVG."}), 400
        os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
        ext = image_file.filename.rsplit(".", 1)[1].lower()
        fname = f"{uuid.uuid4().hex[:12]}_{secure_filename(image_file.filename)}"
        if not fname.endswith(f".{ext}"):
            fname = f"{fname}.{ext}"
        image_file.save(os.path.join(Config.UPLOAD_FOLDER, fname))
        image_url = f"/static/uploads/food/{fname}"

    cur = db.execute(
        """INSERT INTO Menu_Items
           (category_id, name, description, price, image_url, is_veg, is_available, prep_time_minutes, inventory_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (category_id, name, description, round(price, 2), image_url, is_veg, is_available, prep_time, inventory_id),
    )
    db.commit()
    item = db.execute("SELECT * FROM Menu_Items WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify({"message": f"'{name}' added to menu.", "item": item}), 201


@admin_api_bp.route("/api/admin/menu/<int:item_id>", methods=["PUT", "DELETE"])
@admin_required
def admin_menu_item(item_id):
    db = get_db()
    existing = db.execute("SELECT * FROM Menu_Items WHERE id = ?", (item_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Menu item not found."}), 404

    if request.method == "DELETE":
        db.execute("DELETE FROM Menu_Items WHERE id = ?", (item_id,))
        db.commit()
        return jsonify({"message": f"'{existing['name']}' deleted from menu."})

    if request.content_type and "multipart/form-data" in request.content_type:
        form = request.form
        image_file = request.files.get("image")
    else:
        form = request.get_json(silent=True) or {}
        image_file = None

    name = (form.get("name") or existing["name"]).strip()
    description = (form.get("description") if "description" in form else existing["description"]).strip()
    category_id = int(form.get("category_id", existing["category_id"]))
    price = float(form.get("price", existing["price"]))
    prep_time = int(form.get("prep_time_minutes", existing["prep_time_minutes"]))
    is_veg = (
        1 if str(form["is_veg"]).lower() in ("1", "true", "yes", "on") else 0
    ) if "is_veg" in form else existing["is_veg"]
    is_available = (
        1 if str(form["is_available"]).lower() in ("1", "true", "yes", "on") else 0
    ) if "is_available" in form else existing["is_available"]

    inv_id = form.get("inventory_id", existing["inventory_id"])
    inventory_id = int(inv_id) if inv_id not in (None, "", "null") else None

    image_url = existing["image_url"]
    if image_file and image_file.filename:
        if not _allowed_file(image_file.filename):
            return jsonify({"error": "Unsupported image format."}), 400
        os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
        fname = f"{uuid.uuid4().hex[:12]}_{secure_filename(image_file.filename)}"
        image_file.save(os.path.join(Config.UPLOAD_FOLDER, fname))
        image_url = f"/static/uploads/food/{fname}"
    elif form.get("image_url"):
        image_url = form.get("image_url").strip()

    db.execute(
        """UPDATE Menu_Items
           SET category_id = ?, name = ?, description = ?, price = ?, image_url = ?,
               is_veg = ?, is_available = ?, prep_time_minutes = ?, inventory_id = ?
           WHERE id = ?""",
        (category_id, name, description, round(price, 2), image_url, is_veg, is_available, prep_time, inventory_id, item_id),
    )
    db.commit()
    updated = db.execute("SELECT * FROM Menu_Items WHERE id = ?", (item_id,)).fetchone()
    return jsonify({"message": f"'{name}' updated.", "item": updated})


@admin_api_bp.route("/api/admin/inventory", methods=["GET", "POST"])
@admin_required
def admin_inventory():
    db = get_db()
    if request.method == "GET":
        items = db.execute(
            """SELECT inv.*,
                      (SELECT COUNT(*) FROM Menu_Items m WHERE m.inventory_id = inv.id) AS linked_menu_count
               FROM Inventory inv
               ORDER BY inv.is_out_of_stock DESC, (inv.quantity <= inv.low_stock_threshold) DESC, inv.item_name ASC"""
        ).fetchall()
        for it in items:
            it["is_low_stock"] = (not it["is_out_of_stock"]) and (it["quantity"] <= it["low_stock_threshold"])
        return jsonify({"inventory": items})

    data = request.get_json(silent=True) or {}
    item_name = (data.get("item_name") or "").strip()
    unit = (data.get("unit") or "pcs").strip()
    try:
        quantity = max(0, int(data.get("quantity", 0)))
        threshold = max(0, int(data.get("low_stock_threshold", 10)))
    except (TypeError, ValueError):
        return jsonify({"error": "Quantity and threshold must be numbers."}), 400

    if not item_name:
        return jsonify({"error": "Inventory item name is required."}), 400
    if db.execute("SELECT 1 FROM Inventory WHERE LOWER(item_name) = LOWER(?)", (item_name,)).fetchone():
        return jsonify({"error": "An inventory item with this name already exists."}), 409

    is_oos = 1 if (quantity == 0 or bool(data.get("is_out_of_stock", False))) else 0
    cur = db.execute(
        """INSERT INTO Inventory (item_name, unit, quantity, low_stock_threshold, is_out_of_stock)
           VALUES (?, ?, ?, ?, ?)""",
        (item_name, unit, quantity, threshold, is_oos),
    )
    db.commit()
    return jsonify({"message": f"Inventory '{item_name}' added.", "id": cur.lastrowid}), 201


@admin_api_bp.route("/api/admin/inventory/<int:inv_id>", methods=["PUT", "DELETE"])
@admin_required
def admin_inventory_item(inv_id):
    db = get_db()
    existing = db.execute("SELECT * FROM Inventory WHERE id = ?", (inv_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Inventory item not found."}), 404

    if request.method == "DELETE":
        db.execute("DELETE FROM Inventory WHERE id = ?", (inv_id,))
        db.commit()
        return jsonify({"message": f"Inventory '{existing['item_name']}' deleted."})

    data = request.get_json(silent=True) or {}
    item_name = (data.get("item_name") or existing["item_name"]).strip()
    unit = (data.get("unit") or existing["unit"]).strip()
    quantity = max(0, int(data.get("quantity", existing["quantity"])))
    threshold = max(0, int(data.get("low_stock_threshold", existing["low_stock_threshold"])))

    if "is_out_of_stock" in data:
        is_oos = 1 if bool(data["is_out_of_stock"]) else 0
    else:
        is_oos = 1 if quantity == 0 else 0

    db.execute(
        """UPDATE Inventory
           SET item_name = ?, unit = ?, quantity = ?, low_stock_threshold = ?, is_out_of_stock = ?,
               updated_at = datetime('now', 'localtime')
           WHERE id = ?""",
        (item_name, unit, quantity, threshold, is_oos, inv_id),
    )
    # Sync linked Menu_Items availability automatically
    if is_oos or quantity == 0:
        db.execute("UPDATE Menu_Items SET is_available = 0 WHERE inventory_id = ?", (inv_id,))
    elif quantity > 0 and not is_oos:
        db.execute("UPDATE Menu_Items SET is_available = 1 WHERE inventory_id = ?", (inv_id,))

    db.commit()
    return jsonify({"message": f"Inventory '{item_name}' updated and synced with menu."})


@admin_api_bp.route("/api/admin/analytics", methods=["GET"])
@admin_required
def admin_analytics():
    db = get_db()
    date_range = (request.args.get("range") or "week").strip()

    where_clause = "1=1"
    if date_range == "today":
        where_clause = "date(created_at) = date('now', 'localtime')"
    elif date_range == "week":
        where_clause = "created_at >= datetime('now', 'localtime', '-7 days')"
    elif date_range == "month":
        where_clause = "created_at >= datetime('now', 'localtime', '-30 days')"

    totals = db.execute(
        f"""SELECT
              COUNT(*) AS total_orders,
              SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END) AS completed_orders,
              SUM(CASE WHEN status = 'Cancelled' THEN 1 ELSE 0 END) AS cancelled_orders,
              ROUND(SUM(CASE WHEN status != 'Cancelled' THEN total_amount ELSE 0 END), 2) AS total_revenue,
              AVG(CASE WHEN ready_at IS NOT NULL THEN (julianday(ready_at) - julianday(created_at)) * 1440.0 END) AS avg_prep_mins
            FROM Orders
            WHERE {where_clause}"""
    ).fetchone()

    total_orders = totals["total_orders"] or 0
    cancelled = totals["cancelled_orders"] or 0
    cancellation_rate = round((cancelled / total_orders) * 100, 1) if total_orders > 0 else 0.0

    daily_series = db.execute(
        f"""SELECT date(created_at) AS day, COUNT(*) AS orders,
                   ROUND(SUM(CASE WHEN status != 'Cancelled' THEN total_amount ELSE 0 END), 2) AS revenue
            FROM Orders
            WHERE {where_clause}
            GROUP BY date(created_at)
            ORDER BY day"""
    ).fetchall()

    peak_hours = db.execute(
        f"""SELECT strftime('%H:00', created_at) AS hour_label, COUNT(*) AS orders
            FROM Orders
            WHERE {where_clause}
            GROUP BY strftime('%H', created_at)
            ORDER BY hour_label"""
    ).fetchall()

    popular_items = db.execute(
        f"""SELECT oi.item_name, SUM(oi.quantity) AS total_qty, ROUND(SUM(oi.subtotal), 2) AS revenue
            FROM Order_Items oi
            JOIN Orders o ON oi.order_id = o.id
            WHERE o.status != 'Cancelled' AND {where_clause.replace('created_at', 'o.created_at')}
            GROUP BY oi.item_name
            ORDER BY total_qty DESC
            LIMIT 8"""
    ).fetchall()

    status_breakdown = db.execute(
        f"""SELECT status, COUNT(*) AS count
            FROM Orders
            WHERE {where_clause}
            GROUP BY status"""
    ).fetchall()

    return jsonify({
        "summary": {
            "total_orders": total_orders,
            "completed_orders": totals["completed_orders"] or 0,
            "cancelled_orders": cancelled,
            "cancellation_rate": cancellation_rate,
            "total_revenue": totals["total_revenue"] or 0.0,
            "avg_prep_time": round(totals["avg_prep_mins"], 1) if totals["avg_prep_mins"] else 8.0,
        },
        "charts": {
            "daily_series": daily_series,
            "peak_hours": peak_hours,
            "popular_items": popular_items,
            "status_breakdown": status_breakdown,
        },
    })


@admin_api_bp.route("/api/admin/students", methods=["GET"])
@admin_required
def admin_students():
    db = get_db()
    q = (request.args.get("q") or "").strip().lower()
    sql = """
        SELECT s.id, s.name, s.student_id, s.email, s.phone, s.is_active, s.created_at,
               COUNT(o.id) AS order_count,
               ROUND(COALESCE(SUM(CASE WHEN o.status != 'Cancelled' THEN o.total_amount ELSE 0 END), 0), 2) AS total_spent
        FROM Students s
        LEFT JOIN Orders o ON s.id = o.student_id
        WHERE 1=1
    """
    params = []
    if q:
        sql += " AND (LOWER(s.name) LIKE ? OR LOWER(s.student_id) LIKE ? OR LOWER(s.email) LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
    sql += " GROUP BY s.id ORDER BY s.id DESC"
    students = db.execute(sql, params).fetchall()
    return jsonify({"students": students})


@admin_api_bp.route("/api/admin/students/<int:student_id>/orders", methods=["GET"])
@admin_required
def admin_student_orders(student_id):
    db = get_db()
    student = db.execute(
        "SELECT id, name, student_id, email, phone, is_active FROM Students WHERE id = ?",
        (student_id,),
    ).fetchone()
    if not student:
        return jsonify({"error": "Student not found."}), 404
    orders = db.execute(
        "SELECT * FROM Orders WHERE student_id = ? ORDER BY id DESC",
        (student_id,),
    ).fetchall()
    return jsonify({"student": student, "orders": _attach_admin_order_details(db, orders)})


@admin_api_bp.route("/api/admin/students/<int:student_id>/toggle-active", methods=["PUT"])
@admin_required
def admin_toggle_student(student_id):
    db = get_db()
    student = db.execute("SELECT id, name, is_active FROM Students WHERE id = ?", (student_id,)).fetchone()
    if not student:
        return jsonify({"error": "Student not found."}), 404
    new_state = 0 if student["is_active"] else 1
    db.execute("UPDATE Students SET is_active = ? WHERE id = ?", (new_state, student_id))
    db.commit()
    state_label = "activated" if new_state else "deactivated"
    return jsonify({"message": f"Student '{student['name']}' {state_label}.", "is_active": bool(new_state)})


@admin_api_bp.route("/api/admin/settings", methods=["GET", "PUT"])
@admin_required
def admin_settings():
    db = get_db()
    if request.method == "GET":
        return jsonify({"settings": get_canteen_settings(db)})

    data = request.get_json(silent=True) or {}
    cur = get_canteen_settings(db)
    canteen_name = (data.get("canteen_name") or cur["canteen_name"]).strip()
    operating_hours = (data.get("operating_hours") or cur["operating_hours"]).strip()
    avg_prep = max(1, min(120, int(data.get("avg_prep_time_minutes", cur["avg_prep_time_minutes"]))))
    counters = max(1, min(20, int(data.get("active_counters", cur["active_counters"]))))
    notify_on_ready = int(bool(data["notify_on_ready"])) if "notify_on_ready" in data else cur["notify_on_ready"]

    db.execute(
        """UPDATE Canteen_Settings
           SET canteen_name = ?, operating_hours = ?, avg_prep_time_minutes = ?,
               active_counters = ?, notify_on_ready = ?, updated_at = datetime('now', 'localtime')
           WHERE id = 1""",
        (canteen_name, operating_hours, avg_prep, counters, notify_on_ready),
    )
    db.commit()
    recalculate_queue(db)
    return jsonify({"message": "Canteen settings saved.", "settings": get_canteen_settings(db)})
