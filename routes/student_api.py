from flask import Blueprint, jsonify, request, session
from database.db import get_db
from routes.auth import student_required
from routes.queue_helpers import get_canteen_status_summary, recalculate_queue

student_api_bp = Blueprint("student_api", __name__)


def _attach_order_details(db, orders):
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

    result = []
    for o in orders:
        od = dict(o)
        od["items"] = items_by_order.get(o["id"], [])
        q = queue_by_order.get(o["id"])
        od["queue_position"] = q["queue_position"] if q else 0
        od["orders_ahead"] = max(0, (q["queue_position"] - 1)) if q and q["queue_position"] > 0 else 0
        result.append(od)
    return result


@student_api_bp.route("/api/student/dashboard", methods=["GET"])
@student_required
def student_dashboard():
    db = get_db()
    sid = session["student_db_id"]
    student = db.execute(
        "SELECT id, name, student_id, email, phone FROM Students WHERE id = ?",
        (sid,),
    ).fetchone()
    canteen = get_canteen_status_summary(db)

    active_orders_raw = db.execute(
        """SELECT * FROM Orders
           WHERE student_id = ?
             AND status IN ('Order Placed', 'Order Accepted', 'Preparing', 'Ready for Pickup')
           ORDER BY id DESC""",
        (sid,),
    ).fetchall()
    active_orders = _attach_order_details(db, active_orders_raw)

    recent_orders_raw = db.execute(
        "SELECT * FROM Orders WHERE student_id = ? ORDER BY id DESC LIMIT 5",
        (sid,),
    ).fetchall()
    recent_orders = _attach_order_details(db, recent_orders_raw)

    notifications = db.execute(
        "SELECT * FROM Notifications WHERE student_id = ? ORDER BY id DESC LIMIT 10",
        (sid,),
    ).fetchall()
    unread_count = sum(1 for n in notifications if not n["is_read"])

    return jsonify({
        "student": student,
        "canteen": canteen,
        "active_orders": active_orders,
        "recent_orders": recent_orders,
        "notifications": notifications,
        "unread_count": unread_count,
    })


@student_api_bp.route("/api/student/menu", methods=["GET"])
@student_required
def student_menu():
    db = get_db()
    category = (request.args.get("category") or "all").strip()
    search = (request.args.get("search") or "").strip().lower()
    sort = (request.args.get("sort") or "default").strip()
    veg = (request.args.get("veg") or "all").strip()

    categories = db.execute("SELECT * FROM Categories ORDER BY display_order, id").fetchall()

    sql = """
        SELECT m.*, c.name AS category_name, c.slug AS category_slug,
               inv.quantity AS inventory_qty, inv.is_out_of_stock AS inv_out_of_stock
        FROM Menu_Items m
        JOIN Categories c ON m.category_id = c.id
        LEFT JOIN Inventory inv ON m.inventory_id = inv.id
        WHERE 1=1
    """
    params = []
    if category and category != "all":
        sql += " AND (c.slug = ? OR c.name = ?)"
        params.extend([category, category])
    if search:
        sql += " AND (LOWER(m.name) LIKE ? OR LOWER(m.description) LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    if veg == "veg":
        sql += " AND m.is_veg = 1"
    elif veg == "nonveg":
        sql += " AND m.is_veg = 0"

    if sort == "price_asc":
        sql += " ORDER BY m.price ASC, m.id ASC"
    elif sort == "price_desc":
        sql += " ORDER BY m.price DESC, m.id ASC"
    elif sort == "name":
        sql += " ORDER BY m.name ASC"
    else:
        sql += " ORDER BY c.display_order ASC, m.is_available DESC, m.id ASC"

    items = db.execute(sql, params).fetchall()
    for item in items:
        inv_blocked = bool(item["inv_out_of_stock"]) or (
            item["inventory_id"] is not None and (item["inventory_qty"] or 0) <= 0
        )
        item["effective_available"] = bool(item["is_available"]) and not inv_blocked

    return jsonify({
        "categories": categories,
        "items": items,
        "canteen": get_canteen_status_summary(db),
    })


@student_api_bp.route("/api/student/orders", methods=["GET", "POST"])
@student_required
def student_orders():
    db = get_db()
    sid = session["student_db_id"]

    if request.method == "GET":
        orders = db.execute(
            "SELECT * FROM Orders WHERE student_id = ? ORDER BY id DESC",
            (sid,),
        ).fetchall()
        return jsonify({"orders": _attach_order_details(db, orders)})

    # POST: Place a new order
    canteen = get_canteen_status_summary(db)
    if not canteen["is_open"]:
        return jsonify({"error": "Canteen is currently closed. Orders cannot be placed right now."}), 400
    if canteen["is_paused"]:
        return jsonify({"error": "Ordering is temporarily paused by canteen staff due to high load."}), 400

    data = request.get_json(silent=True) or {}
    cart_items = data.get("items") or []
    payment_method = (data.get("payment_method") or "Cash at Canteen").strip()
    notes = (data.get("notes") or "").strip()[:250]

    if payment_method not in ("Cash at Canteen", "Simulated UPI", "Campus Wallet"):
        payment_method = "Cash at Canteen"

    if not isinstance(cart_items, list) or len(cart_items) == 0:
        return jsonify({"error": "Your cart is empty."}), 400

    # Prevent accidental duplicate submission within 5 seconds
    recent_dup = db.execute(
        """SELECT id, order_code, token_number FROM Orders
           WHERE student_id = ?
             AND created_at >= datetime('now', 'localtime', '-5 seconds')
           ORDER BY id DESC LIMIT 1""",
        (sid,),
    ).fetchone()
    if recent_dup:
        return jsonify({
            "error": f"Duplicate order prevented. Your order {recent_dup['order_code']} (Token {recent_dup['token_number']}) was just placed."
        }), 429

    # Validate items against DB & inventory
    validated_items = []
    total_amount = 0.0
    for entry in cart_items:
        try:
            menu_id = int(entry.get("menu_item_id"))
            qty = int(entry.get("quantity", 1))
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid item or quantity in cart."}), 400

        if qty < 1 or qty > 20:
            return jsonify({"error": "Item quantity must be between 1 and 20."}), 400

        menu_item = db.execute(
            """SELECT m.*, inv.quantity AS inv_qty, inv.is_out_of_stock AS inv_oos
               FROM Menu_Items m
               LEFT JOIN Inventory inv ON m.inventory_id = inv.id
               WHERE m.id = ?""",
            (menu_id,),
        ).fetchone()
        if not menu_item:
            return jsonify({"error": f"Menu item #{menu_id} does not exist."}), 404
        if not menu_item["is_available"] or menu_item["inv_oos"]:
            return jsonify({"error": f"'{menu_item['name']}' is currently unavailable."}), 400
        if menu_item["inventory_id"] is not None and (menu_item["inv_qty"] or 0) < qty:
            return jsonify({"error": f"Only {menu_item['inv_qty']} left for '{menu_item['name']}'."}), 400

        subtotal = round(float(menu_item["price"]) * qty, 2)
        total_amount += subtotal
        validated_items.append({
            "menu_item": menu_item,
            "quantity": qty,
            "subtotal": subtotal,
        })

    total_amount = round(total_amount, 2)
    payment_status = "Paid" if payment_method != "Cash at Canteen" else "Pending"

    # Generate unique order_code and token_number
    last_order = db.execute("SELECT MAX(id) AS max_id FROM Orders").fetchone()
    next_seq = (last_order["max_id"] or 0) + 1
    order_code = f"QX-{1000 + next_seq}"

    today_count_row = db.execute(
        "SELECT COUNT(*) AS cnt FROM Orders WHERE date(created_at) = date('now', 'localtime')"
    ).fetchone()
    token_seq = (today_count_row["cnt"] or 0) + 1
    token_number = f"T-{token_seq:03d}"
    # Ensure uniqueness even if rows were deleted
    while db.execute("SELECT 1 FROM Orders WHERE token_number = ?", (token_number,)).fetchone():
        token_seq += 1
        token_number = f"T-{token_seq:03d}"

    cur = db.execute(
        """INSERT INTO Orders
           (order_code, token_number, student_id, status, payment_method, payment_status, total_amount, estimated_wait_minutes, notes)
           VALUES (?, ?, ?, 'Order Placed', ?, ?, ?, ?, ?)""",
        (order_code, token_number, sid, payment_method, payment_status, total_amount, canteen["estimated_wait_minutes"], notes),
    )
    order_id = cur.lastrowid

    for vi in validated_items:
        m = vi["menu_item"]
        qty = vi["quantity"]
        db.execute(
            """INSERT INTO Order_Items (order_id, menu_item_id, item_name, unit_price, quantity, subtotal)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (order_id, m["id"], m["name"], m["price"], qty, vi["subtotal"]),
        )
        if m["inventory_id"] is not None:
            new_qty = max(0, (m["inv_qty"] or 0) - qty)
            oos = 1 if new_qty == 0 else 0
            db.execute(
                "UPDATE Inventory SET quantity = ?, is_out_of_stock = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
                (new_qty, oos, m["inventory_id"]),
            )
            if oos:
                db.execute("UPDATE Menu_Items SET is_available = 0 WHERE inventory_id = ?", (m["inventory_id"],))

    db.execute(
        """INSERT INTO Notifications (student_id, order_id, title, message)
           VALUES (?, ?, ?, ?)""",
        (
            sid,
            order_id,
            "Order Placed",
            f"Order {order_code} placed! Your queue token is {token_number}.",
        ),
    )
    db.commit()
    recalculate_queue(db)

    created = db.execute("SELECT * FROM Orders WHERE id = ?", (order_id,)).fetchone()
    return jsonify({
        "message": f"Order placed successfully! Token {token_number} generated.",
        "order": _attach_order_details(db, [created])[0],
    }), 201


@student_api_bp.route("/api/student/orders/<int:order_id>", methods=["GET"])
@student_required
def student_order_detail(order_id):
    db = get_db()
    sid = session["student_db_id"]
    order = db.execute(
        "SELECT * FROM Orders WHERE id = ? AND student_id = ?",
        (order_id, sid),
    ).fetchone()
    if not order:
        return jsonify({"error": "Order not found."}), 404
    return jsonify({"order": _attach_order_details(db, [order])[0]})


@student_api_bp.route("/api/student/active-orders", methods=["GET"])
@student_required
def student_active_orders():
    db = get_db()
    sid = session["student_db_id"]
    orders = db.execute(
        """SELECT * FROM Orders
           WHERE student_id = ?
             AND status IN ('Order Placed', 'Order Accepted', 'Preparing', 'Ready for Pickup')
           ORDER BY id DESC""",
        (sid,),
    ).fetchall()
    notifications = db.execute(
        "SELECT * FROM Notifications WHERE student_id = ? AND is_read = 0 ORDER BY id DESC",
        (sid,),
    ).fetchall()
    return jsonify({
        "active_orders": _attach_order_details(db, orders),
        "canteen": get_canteen_status_summary(db),
        "unread_notifications": notifications,
    })


@student_api_bp.route("/api/student/notifications/read", methods=["POST"])
@student_required
def mark_notifications_read():
    db = get_db()
    sid = session["student_db_id"]
    db.execute("UPDATE Notifications SET is_read = 1 WHERE student_id = ?", (sid,))
    db.commit()
    return jsonify({"message": "Notifications marked as read."})
