from services.gateway.app.refund_agent import process_refund

test_orders = [
    "ORD1001",
    "ORD1002",
    "ORD1003",
    "ORD9999"
]

for order_id in test_orders:
    result = process_refund(order_id)

    print("\nOrder:", order_id)
    print("Decision:", result["decision"])
    print("Reason:", result["reason"])
    print("Result:", result)