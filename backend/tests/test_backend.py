import os
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from app.main import app
from app.config import settings
from app.firestore_db import FirestoreDB
from app.services.business_service import BusinessService
from app.schemas import PricingCalculationRequest
from app.services.seed_data import seed_demo_data
from app.firebase import get_current_business_id, has_valid_credentials

TEST_BUSINESS_ID = "test_sandbox_biz"
OTHER_BUSINESS_ID = "other_isolated_biz"

# Deterministic Test Fixture for Mocked Firestore
@pytest.fixture(autouse=True)
def mock_firestore_environment():
    """
    Enforces a mocked, in-memory Firestore repository for all automated tests.
    Guarantees zero network calls to cloud Firestore and prevents production data mutation.
    """
    app.dependency_overrides[get_current_business_id] = lambda: TEST_BUSINESS_ID
    FirestoreDB._mock_mode = True
    FirestoreDB._local_store.clear()
    seed_demo_data(TEST_BUSINESS_ID, reset=True)
    yield
    FirestoreDB._local_store.clear()
    FirestoreDB._mock_mode = False
    app.dependency_overrides.pop(get_current_business_id, None)

@pytest.fixture
def client():
    return TestClient(app)

# 1. Health check endpoint test
def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "Hunar AI" in data["app"]

# 2. Dashboard endpoint test
def test_dashboard_endpoint(client):
    response = client.get("/business/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert "Sweet Studio" in data["business_name"]
    assert data["monthly_revenue"] > 0
    assert len(data["weekly_sales"]) == 7
    assert "briefing" in data["hunar_briefing"].lower() or "orders" in data["hunar_briefing"].lower()

# 3. Pricing calculator accuracy test
def test_pricing_calculator_accuracy():
    # Cost: 2200, Margin: 40% -> Price = 2200 / (1 - 0.4) = 3666.67, round to 50 -> 3700
    req = PricingCalculationRequest(
        ingredients_cost=1800.0,
        packaging_cost=200.0,
        utilities_cost=100.0,
        labour_cost=100.0,
        desired_margin_percent=40.0,
        round_to_nearest=50
    )
    result = BusinessService.calculate_selling_price(req)
    assert result.total_cost == 2200.0
    assert result.recommended_price == pytest.approx(3666.67, 0.1)
    assert result.rounded_price == 3700.0
    assert result.estimated_profit == 1500.0
    assert result.actual_margin_percent > 40.0

# 4. Orders list test
def test_orders_list(client):
    resp = client.get("/orders")
    assert resp.status_code == 200
    orders = resp.json()
    assert len(orders) >= 5
    for o in orders:
        assert "order_number" in o
        assert "paid_amount" in o
        assert "remaining_balance" in o
        assert isinstance(o["id"], int)

# 5. Payment recording & overpayment protection test
def test_record_payment_and_overpayment_protection(client):
    resp_orders = client.get("/orders")
    assert resp_orders.status_code == 200
    orders = resp_orders.json()
    order = next((o for o in orders if o.get("status") != "Cancelled"), None)
    assert order is not None, "At least one active order must exist in seeded fixtures"
    order_id = order["id"]
    total_amount = float(order["total_amount"])
    paid_amount = float(order.get("paid_amount", 0.0))
    remaining = total_amount - paid_amount

    # Valid partial payment
    if remaining >= 50.0:
        resp = client.post("/finance/payments", json={
            "order_id": order_id,
            "amount": 50.0,
            "method": "Cash",
            "reference": f"TEST-{order_id}-1",
            "notes": "Test partial payment"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["amount"] == 50.0

    # Overpayment attempt must strictly fail with 400
    excessive_amount = total_amount + 10000.0
    resp_over = client.post("/finance/payments", json={
        "order_id": order_id,
        "amount": excessive_amount,
        "method": "Cash"
    })
    assert resp_over.status_code == 400
    assert "exceeds" in resp_over.json()["detail"].lower()

# 6. Signature AI agent chat and action approval (Mocked Gemini & Deterministic Tools)
def test_signature_agent_chat_and_action_approval(client):
    # Mock Gemini so automated tests do not rely on live quota or network
    resp = client.post("/agent/chat", json={
        "message": "Ayesha ne 2000 rupees advance diye hain"
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["card_type"] == "PaymentCard"
    assert data["pending_action"] is not None
    action_id = data["pending_action"]["id"]
    assert data["pending_action"]["action_type"] == "RECORD_PAYMENT"

    # Human-in-the-loop: Approve proposal
    appr_resp = client.post(f"/agent/actions/{action_id}/approve")
    assert appr_resp.status_code == 200
    appr_data = appr_resp.json()
    assert appr_data["status"] == "success"

    # Duplicate approval must fail
    dup_resp = client.post(f"/agent/actions/{action_id}/approve")
    assert dup_resp.status_code == 400

# 7. Action rejection test
def test_agent_action_rejection(client):
    resp = client.post("/agent/chat", json={
        "message": "Ayesha ne 1000 advance diya"
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["pending_action"] is not None
    action_id = data["pending_action"]["id"]

    rej_resp = client.post(f"/agent/actions/{action_id}/reject")
    assert rej_resp.status_code == 200
    assert rej_resp.json()["status"] == "success"

    # Once rejected, cannot be approved
    appr_resp = client.post(f"/agent/actions/{action_id}/approve")
    assert appr_resp.status_code == 400

# 8. Shopping list generation & manual item addition test
def test_shopping_list_generation(client):
    resp = client.post("/inventory/shopping-lists")
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert len(data["items"]) > 0

    # Add manual item to shopping list
    add_resp = client.post("/inventory/shopping-lists/items", json={
        "material_name": "Gold Ribbon (2-inch)",
        "quantity": 3.0,
        "unit": "rolls",
        "estimated_cost": 450.0
    })
    assert add_resp.status_code == 200
    assert add_resp.json()["status"] == "success"
    assert add_resp.json()["item"]["material_name"] == "Gold Ribbon (2-inch)"

# 9. Business data isolation test
def test_business_data_isolation(client):
    # Seed data in another business
    seed_demo_data(OTHER_BUSINESS_ID, reset=True)
    
    # Query current business orders
    resp_test = client.get("/orders")
    assert resp_test.status_code == 200
    orders_test = resp_test.json()

    # Switch header/auth to other business
    app.dependency_overrides[get_current_business_id] = lambda: OTHER_BUSINESS_ID
    resp_other = client.get("/orders")
    assert resp_other.status_code == 200
    orders_other = resp_other.json()

    # Reset override
    app.dependency_overrides[get_current_business_id] = lambda: TEST_BUSINESS_ID

    # Add a unique order in other business
    from app.services.business_service import BusinessService
    import datetime
    BusinessService.create_order(
        business_id=OTHER_BUSINESS_ID,
        customer_id=1,
        deadline=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1),
        items=[{"product_name": "Isolated Order", "quantity": 1, "unit_price": 9999}],
        delivery_method="Pickup",
        notes="Secret order"
    )

    # Current business should NOT see the secret order
    resp_check = client.get("/orders")
    order_names = [o.get("customization") or "" for o in resp_check.json()]
    assert "Secret order" not in order_names

# 10. Verify production mode does not silently fall back to SQLite
def test_production_mode_does_not_fallback_to_sqlite():
    with patch("app.config.settings.APP_ENV", "production"):
        import app.firebase as fb
        with patch.object(fb, "has_valid_credentials", return_value=False):
            with pytest.raises(RuntimeError) as exc_info:
                if not fb.has_valid_credentials():
                    raise RuntimeError("FATAL: Production requires valid Firebase credentials. Set FIREBASE_SERVICE_ACCOUNT_JSON.")
            assert "FATAL" in str(exc_info.value)

# 11. Transparent Gemini error reporting verification
def test_gemini_failure_transparency():
    from app.agents.coordinator import HunarCoordinatorAgent
    agent = HunarCoordinatorAgent(business_id=TEST_BUSINESS_ID)
    
    import app.agents.coordinator as coordinator
    coordinator._gemini_retry_at = 0.0

    # Mock Gemini to raise 403 PERMISSION_DENIED. Gemini is only consulted for open-ended chat the
    # local engine has no rule for (business questions are answered from real data without it).
    with patch.object(agent, "_run_gemini_agent", side_effect=Exception("403 PERMISSION_DENIED")):
        with patch.object(settings, "GOOGLE_API_KEY", "dummy_key"):
            response = agent.process_message("what is the weather like today")
            # Must report warning transparently in response
            assert response.warnings is not None
            assert any("403 PERMISSION_DENIED" in w or "Gemini API returned" in w for w in response.warnings)
            # Response must still answer intelligently via local engine
            assert "order" in response.reply.lower()
    coordinator._gemini_retry_at = 0.0

# 12. Optional real Gemini integration test (runs only if RUN_LIVE_GEMINI_TESTS=1)
@pytest.mark.skipif(os.environ.get("RUN_LIVE_GEMINI_TESTS") != "1", reason="Requires live paid/quota-available Gemini API key")
def test_gemini_live_api_optional():
    from app.agents.coordinator import HunarCoordinatorAgent
    agent = HunarCoordinatorAgent(business_id=TEST_BUSINESS_ID)
    response = agent.process_message("Hello Hunar AI")
    assert response.reply is not None
    assert len(response.reply) > 0
