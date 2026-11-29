import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from app.main import app
from app.database import Base, get_db
from app.models import Order, Customer, InventoryItem, Payment, AgentAction
from app.services.business_service import BusinessService
from app.schemas import PricingCalculationRequest
from app.services.seed_data import seed_demo_data

# Use isolated test database so production hunar.db is never touched
TEST_DATABASE_URL = "sqlite:///./test_hunar.db"
test_engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db
from app.firebase import get_current_business_id

TEST_BUSINESS_ID = "test_sandbox_biz"

def override_get_current_business_id():
    return TEST_BUSINESS_ID

app.dependency_overrides[get_current_business_id] = override_get_current_business_id
client = TestClient(app)

@pytest.fixture(scope="module", autouse=True)
def setup_test_data():
    seed_demo_data(TEST_BUSINESS_ID, reset=True)
    yield
    from app.firestore_db import FirestoreDB
    FirestoreDB.clear_business_data(TEST_BUSINESS_ID)

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "Hunar AI" in data["app"]

def test_dashboard_endpoint():
    response = client.get("/business/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert "Sweet Studio" in data["business_name"]
    assert data["monthly_revenue"] > 0
    assert len(data["weekly_sales"]) == 7
    assert "briefing" in data["hunar_briefing"].lower() or "orders" in data["hunar_briefing"].lower()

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

def test_record_payment_and_overpayment_protection():
    resp_orders = client.get("/orders")
    assert resp_orders.status_code == 200
    orders = resp_orders.json()
    order = next((o for o in orders if o.get("status") != "Cancelled"), None)
    assert order is not None
    order_id = order["id"]
    total_amount = float(order["total_amount"])
    paid_amount = float(order.get("paid_amount", 0.0))
    remaining = total_amount - paid_amount

    # Valid partial payment
    if remaining >= 100.0:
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

    # Overpayment attempt should fail
    excessive_amount = total_amount + 10000.0
    resp_over = client.post("/finance/payments", json={
        "order_id": order_id,
        "amount": excessive_amount,
        "method": "Cash"
    })
    assert resp_over.status_code == 400

def test_signature_agent_chat_and_action_approval():
    # Signature Hackathon User message 1: "Ayesha ne 2000 advance diya hai"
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

def test_shopping_list_generation():
    resp = client.post("/inventory/shopping-lists")
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert len(data["items"]) > 0

def test_orders_list():
    resp = client.get("/orders")
    assert resp.status_code == 200
    orders = resp.json()
    assert len(orders) >= 5
    for o in orders:
        assert "order_number" in o
        assert "paid_amount" in o
        assert "remaining_balance" in o
