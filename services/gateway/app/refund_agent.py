from datetime import datetime, timedelta
from pydantic import BaseModel


class RefundRequest(BaseModel):
    order_id: str
# Mock order database for demonstration
orders = {
    "ORD1001": {
        "customer": "Soniya",
        "amount": 1500.0,
        "status": "delivered",
        "delivered_at": datetime.now() - timedelta(days=3)
    },
    "ORD1002": {
        "customer": "Rahul",
        "amount": 2500.0,
        "status": "delivered",
        "delivered_at": datetime.now() - timedelta(days=20)
    },
    "ORD1003": {
        "customer": "Priya",
        "amount": 900.0,
        "status": "processing",
        "delivered_at": None
    }
}


def get_order(order_id: str):
    return orders.get(order_id)


def check_refund_eligibility(order: dict):
    if order is None:
        return False, "Order not found"

    if order["status"] != "delivered":
        return False, "Order has not been delivered"

    if order["delivered_at"] is None:
        return False, "Delivery date unavailable"

    days_since_delivery = (
        datetime.now() - order["delivered_at"]
    ).days

    if days_since_delivery > 7:
        return False, "Refund window of 7 days has expired"

    return True, "Order is eligible for refund"


def process_refund(order_id: str):
    order = get_order(order_id)

    if order is None:
        return {
            "order_id": order_id,
            "decision": "rejected",
            "reason": "Order not found"
        }

    eligible, reason = check_refund_eligibility(order)

    if not eligible:
        return {
            "order_id": order_id,
            "decision": "rejected",
            "reason": reason
        }

    return {
        "order_id": order_id,
        "customer": order["customer"],
        "refund_amount": order["amount"],
        "decision": "approved",
        "reason": reason,
        "status": "refund_approved_simulated"
    }



def get_order_status_tool(order_id: str):
    order = get_order(order_id)

    if order is None:
        return {
            "order_id": order_id,
            "found": False,
            "message": "Order not found"
        }

    return {
        "order_id": order_id,
        "found": True,
        "customer": order["customer"],
        "amount": order["amount"],
        "status": order["status"],
        "message": "Order retrieved successfully"
    }


def check_refund_tool(order_id: str):
    return process_refund(order_id)
