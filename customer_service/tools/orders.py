"""Tools for the logistics agent: plain functions, no AI involved."""
import os
from datetime import date

from customer_service.database import clean_id, date_iso, db_error, fetch_all

# The data ends in 2018, so "today" is a fixed date.
REFERENCE_DATE = date.fromisoformat(os.getenv("REFERENCE_DATE", "2018-10-18"))


def get_order(order_id: str) -> dict:
    """Return the status, purchase date and items of an order."""
    oid = clean_id(order_id)
    if oid is None:
        return db_error("invalid_order_id", "order_id must have 32 hexadecimal characters")

    orders = fetch_all(
        """SELECT order_id, order_status, order_purchase_timestamp
           FROM orders WHERE order_id = :oid""",
        oid=oid,
    )
    if not orders:
        return db_error("order_not_found", "No order has this id")

    items = fetch_all(
        """SELECT i.order_item_id, i.product_id, p.product_category_name,
                  i.price, i.freight_value
           FROM order_items i
           LEFT JOIN products p ON p.product_id = i.product_id
           WHERE i.order_id = :oid
           ORDER BY i.order_item_id""",
        oid=oid,
    )
    order = orders[0]
    return {
        "ok": True,
        "order_id": oid,
        "status": order["order_status"],
        "purchase_date": date_iso(order["order_purchase_timestamp"]),
        "items": [
            {
                "item": i["order_item_id"],
                "product_id": i["product_id"],
                "category": i["product_category_name"],
                "price": round(i["price"], 2),
                "freight": round(i["freight_value"], 2),
            }
            for i in items
        ],
        "total": round(sum(i["price"] + i["freight_value"] for i in items), 2),
    }


def track_delivery(order_id: str) -> dict:
    """Return the delivery situation of an order and how many days late it is."""
    oid = clean_id(order_id)
    if oid is None:
        return db_error("invalid_order_id", "order_id must have 32 hexadecimal characters")

    rows = fetch_all(
        """SELECT order_status, order_delivered_carrier_date,
                  order_delivered_customer_date, order_estimated_delivery_date
           FROM orders WHERE order_id = :oid""",
        oid=oid,
    )
    if not rows:
        return db_error("order_not_found", "No order has this id")

    row = rows[0]
    status = row["order_status"]
    shipped = row["order_delivered_carrier_date"]
    delivered = row["order_delivered_customer_date"]
    estimated = row["order_estimated_delivery_date"]

    # Compare dates, not times: the estimate is stored as midnight.
    end = delivered.date() if delivered else REFERENCE_DATE
    days_late = max((end - estimated.date()).days, 0) if estimated else None

    if status in ("canceled", "unavailable"):
        situation, days_late = status, None
    elif delivered:
        situation = "delivered_late" if days_late else "delivered_on_time"
    elif status == "delivered":
        # Marked as delivered but with no date: do not guess.
        situation, days_late = "inconsistent_data", None
    elif shipped:
        situation = "in_transit_late" if days_late else "in_transit"
    else:
        situation = "not_shipped_late" if days_late else "not_shipped"

    return {
        "ok": True,
        "order_id": oid,
        "situation": situation,
        "days_late": days_late,
        "estimated_date": date_iso(estimated),
        "shipped_date": date_iso(shipped),
        "delivered_date": date_iso(delivered),
        "reference_date": REFERENCE_DATE.isoformat(),
    }
