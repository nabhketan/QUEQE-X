import math


ACTIVE_ORDER_STATUSES = ("Order Placed", "Order Accepted", "Preparing", "Ready for Pickup")
WAITING_STATUSES = ("Order Placed", "Order Accepted", "Preparing")


def get_canteen_settings(db):
    row = db.execute("SELECT * FROM Canteen_Settings WHERE id = 1").fetchone()
    if not row:
        return {
            "id": 1,
            "canteen_name": "QUEQE X Central Canteen",
            "is_open": 1,
            "is_paused": 0,
            "operating_hours": "08:00 AM - 08:00 PM",
            "avg_prep_time_minutes": 8,
            "active_counters": 3,
            "notify_on_ready": 1,
        }
    return row


def recalculate_queue(db):
    """Synchronize Queue table positions and estimated wait times across all active orders."""
    settings = get_canteen_settings(db)
    avg_prep = max(1, int(settings["avg_prep_time_minutes"] or 8))
    counters = max(1, int(settings["active_counters"] or 1))

    active_orders = db.execute(
        """SELECT id, token_number, status
           FROM Orders
           WHERE status IN ('Order Placed', 'Order Accepted', 'Preparing', 'Ready for Pickup')
           ORDER BY
             CASE status
               WHEN 'Ready for Pickup' THEN 0
               WHEN 'Preparing' THEN 1
               WHEN 'Order Accepted' THEN 2
               WHEN 'Order Placed' THEN 3
             END,
             id ASC"""
    ).fetchall()

    # Remove non-active orders from Queue
    db.execute(
        """DELETE FROM Queue
           WHERE order_id NOT IN (
               SELECT id FROM Orders
               WHERE status IN ('Order Placed', 'Order Accepted', 'Preparing', 'Ready for Pickup')
           )"""
    )

    waiting_index = 0
    for order in active_orders:
        oid = order["id"]
        status = order["status"]
        if status == "Ready for Pickup":
            pos = 0
            est_wait = 0
            q_status = "Ready"
        else:
            waiting_index += 1
            pos = waiting_index
            ahead = waiting_index - 1
            if status == "Preparing":
                est_wait = max(2, math.ceil(avg_prep * 0.5))
            else:
                batches_ahead = math.ceil((ahead + 1) / counters)
                est_wait = batches_ahead * avg_prep
            q_status = "Preparing" if status == "Preparing" else "Waiting"

        db.execute(
            "UPDATE Orders SET estimated_wait_minutes = ? WHERE id = ?",
            (est_wait, oid),
        )
        existing = db.execute("SELECT id FROM Queue WHERE order_id = ?", (oid,)).fetchone()
        if existing:
            db.execute(
                """UPDATE Queue
                   SET queue_position = ?, status = ?, estimated_wait_minutes = ?, updated_at = datetime('now', 'localtime')
                   WHERE order_id = ?""",
                (pos, q_status, est_wait, oid),
            )
        else:
            db.execute(
                """INSERT INTO Queue (order_id, token_number, queue_position, status, estimated_wait_minutes)
                   VALUES (?, ?, ?, ?, ?)""",
                (oid, order["token_number"], pos, q_status, est_wait),
            )

    db.commit()


def get_canteen_status_summary(db):
    settings = get_canteen_settings(db)
    counts = db.execute(
        """SELECT
             SUM(CASE WHEN status IN ('Order Placed', 'Order Accepted') THEN 1 ELSE 0 END) AS pending_count,
             SUM(CASE WHEN status = 'Preparing' THEN 1 ELSE 0 END) AS preparing_count,
             SUM(CASE WHEN status = 'Ready for Pickup' THEN 1 ELSE 0 END) AS ready_count,
             SUM(CASE WHEN status IN ('Order Placed', 'Order Accepted', 'Preparing') THEN 1 ELSE 0 END) AS active_queue_count
           FROM Orders"""
    ).fetchone()

    pending_count = counts["pending_count"] or 0
    preparing_count = counts["preparing_count"] or 0
    ready_count = counts["ready_count"] or 0
    active_queue_count = counts["active_queue_count"] or 0

    avg_prep = max(1, int(settings["avg_prep_time_minutes"] or 8))
    counters = max(1, int(settings["active_counters"] or 1))
    est_new_order_wait = math.ceil((active_queue_count + 1) / counters) * avg_prep

    return {
        "canteen_name": settings["canteen_name"],
        "is_open": bool(settings["is_open"]),
        "is_paused": bool(settings["is_paused"]),
        "operating_hours": settings["operating_hours"],
        "avg_prep_time_minutes": avg_prep,
        "active_counters": counters,
        "notify_on_ready": bool(settings["notify_on_ready"]),
        "pending_count": pending_count,
        "preparing_count": preparing_count,
        "ready_count": ready_count,
        "active_queue_count": active_queue_count,
        "estimated_wait_minutes": est_new_order_wait,
    }
