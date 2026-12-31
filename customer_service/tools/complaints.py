"""Tools for the complaints agent: plain functions, no AI involved."""
import uuid

from customer_service.database import clean_id, db_error, execute, fetch_all

COMPLAINT_CATEGORIES = ("late_delivery", "defective", "wrong_item", "lost", "other")


def get_review_by_order_id(order_id: str) -> dict:
    """Return the reviews of an order, with its delivery and value details."""
    oid = clean_id(order_id)
    if oid is None:
        return db_error("invalid_order_id", "order_id must have 32 hexadecimal characters")

    # LEFT JOIN on items: canceled/unavailable orders can have reviews but no items.
    rows = fetch_all(
        """
                SELECT
                    reviews.review_id,
                    reviews.order_id,
                    reviews.review_comment_title,
                    reviews.review_comment_message,
                    reviews.review_score,
                    orders.order_status,
                    DATE_FORMAT(orders.order_estimated_delivery_date, "%Y-%m-%d") as estimated_delivery_date,
                    DATE_FORMAT(orders.order_delivered_customer_date, "%Y-%m-%d") as delivered_customer_date,
                    DATEDIFF(orders.order_delivered_customer_date, orders.order_estimated_delivery_date) as diff_days,
                    customers.customer_state,
                    (items.total_price + items.freight) as total_value
                FROM `order_reviews` as reviews
                INNER JOIN orders ON orders.order_id = reviews.order_id
                INNER JOIN customers ON customers.customer_id = orders.customer_id
                LEFT JOIN (
                    SELECT order_id, SUM(price) as total_price, SUM(freight_value) as freight
                    FROM order_items WHERE order_id = :oid GROUP BY order_id
                    ) as items ON items.order_id = orders.order_id

                WHERE reviews.order_id = :oid;
        """,
        oid=oid,
    )

    # "reviews" fica vazia se o pedido não existir ou não tiver avaliação
    return {
        "ok": True,
        "order_id": oid,
        "reviews": [
            {
                "review_id": row["review_id"],
                "order_id": row["order_id"],
                "status": row["order_status"],
                "data_estimada": row["estimated_delivery_date"],
                "data_entrega": row["delivered_customer_date"],
                "atraso_dias": row["diff_days"],
                "valor_total": None if row["total_value"] is None else round(row["total_value"], 2),
                "uf": row["customer_state"],
                "nota": None if row["review_score"] is None else int(row["review_score"]),
                "titulo": row["review_comment_title"],
                "comentario": row["review_comment_message"],
            }
            for row in rows
        ],
    }


def create_complaint(order_id: str, category: str, description: str) -> dict:
    """Insert one complaint and return its id."""
    oid = clean_id(order_id)
    if oid is None:
        return db_error("invalid_order_id", "order_id must have 32 hexadecimal characters")
    # MySQL is not in strict mode here: it would store an invalid category as ''.
    if category not in COMPLAINT_CATEGORIES:
        return db_error("invalid_category", f"category must be one of: {', '.join(COMPLAINT_CATEGORIES)}")
    if not description or not description.strip():
        return db_error("empty_description", "description must not be empty")
    if not fetch_all("SELECT order_id FROM orders WHERE order_id = :oid", oid=oid):
        return db_error("order_not_found", "No order has this id")

    complaint_id = str(uuid.uuid4())
    execute(
        """INSERT INTO complaints (id, order_id, category, description)
           VALUES (:id, :order_id, :category, :description)""",
        id=complaint_id,
        order_id=oid,
        category=category,
        description=description.strip(),
    )
    return {"ok": True, "complaint_id": complaint_id}
