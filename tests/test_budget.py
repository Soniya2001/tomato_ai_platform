
from services.gateway.app.main import (
    check_budget,
    ensure_budget_available,
    team_spending
)
from fastapi import HTTPException

# Temporary test team
test_team = {
    "team_id": "budget-test-001",
    "budget": 10.0
}

# Simulate ₹9.90 already spent
team_spending["budget-test-001"] = 9.90

print("Remaining budget:", check_budget(test_team))

# Simulate a request costing ₹0.50
try:
    ensure_budget_available(test_team, 0.50)
    print("Request allowed")

except HTTPException as e:
    print("Request blocked:", e.status_code, e.detail)

# Clean up test data
del team_spending["budget-test-001"]
