"""Regression tests for flows the mobile app relies on (found by an end-to-end endpoint sweep)."""
import datetime
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.firestore_db import FirestoreDB
from app.firebase import get_current_business_id
from app.services.seed_data import seed_demo_data

BIZ = "flows_test_biz"


@pytest.fixture(autouse=True)
def isolated_env():
    app.dependency_overrides[get_current_business_id] = lambda: BIZ
    FirestoreDB._mock_mode = True
    FirestoreDB._local_store.clear()
    seed_demo_data(BIZ, reset=True)
    yield
    FirestoreDB._local_store.clear()
    FirestoreDB._mock_mode = False
    app.dependency_overrides.pop(get_current_business_id, None)


@pytest.fixture
def client():
    return TestClient(app)


def deadline(days=3):
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=days)).isoformat()


def new_order(client, name="Fatima Noor", product_id=1, qty=2, price=4500, advance=0):
    resp = client.post("/orders", json={
        "customer_name": name, "deadline": deadline(),
        "items": [{"product_id": product_id, "quantity": qty, "unit_price": price, "estimated_unit_cost": 2200}],
        "advance_payment": advance,
    })
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_repeat_customer_is_not_duplicated(client):
    before = len(client.get("/customers").json())
    new_order(client, "Fatima Noor")
    new_order(client, "  fatima noor ")  # same customer, different casing/spacing
    customers = client.get("/customers").json()
    assert len(customers) == before + 1
    assert [c["name"] for c in customers].count("Fatima Noor") == 1


def test_expenses_can_be_added_and_listed(client):
    resp = client.post("/finance/expenses", json={"title": "Gas cylinder", "category": "Utilities", "amount": 800, "notes": "n"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["title"] == "Gas cylinder"
    listing = client.get("/finance/expenses")
    assert listing.status_code == 200 and len(listing.json()) == 1
    summary = client.get("/finance/summary").json()
    assert summary["total_expenses"] == 800 and summary["expense_by_category"]["Utilities"] == 800


def test_finance_summary_is_consistent_and_never_negative(client):
    order = new_order(client, qty=1, price=9000, advance=1000)
    client.post(f"/orders/{order['id']}/status", json={"status": "Cancelled"})
    s = client.get("/finance/summary").json()
    d = client.get("/business/dashboard").json()
    assert s["cash_received"] >= 0 and s["outstanding_balance"] >= 0
    assert s["outstanding_balance"] == d["unpaid_amount"]
    # Demo data: HN-0001 owes 2,500 and HN-0003 owes 2,600; the cancelled order owes nothing
    assert d["unpaid_amount"] == 5100


def test_cancelled_order_advance_does_not_hide_other_balances(client):
    base = client.get("/business/dashboard").json()["unpaid_amount"]
    order = new_order(client, qty=1, price=5000, advance=5000)
    client.post(f"/orders/{order['id']}/status", json={"status": "Cancelled"})
    assert client.get("/business/dashboard").json()["unpaid_amount"] == base


def test_capacity_check_endpoint_works(client):
    resp = client.post("/schedule/capacity-check", json={"deadline": deadline(), "duration_minutes": 120})
    assert resp.status_code == 200, resp.text
    assert "has_conflict" in resp.json()


def test_stock_adjustment_rejects_unknown_movement_type(client):
    assert client.post("/inventory/adjustments", json={"inventory_item_id": 1, "movement_type": "BOGUS", "quantity": 1}).status_code == 400
    ok = client.post("/inventory/adjustments", json={"inventory_item_id": 1, "movement_type": "PURCHASE", "quantity": 5})
    assert ok.status_code == 200 and ok.json()["quantity"] == 30.0


def test_order_lifecycle_reserves_then_consumes_stock(client):
    flour = lambda: next(i for i in client.get("/inventory").json() if i["name"] == "All-Purpose Flour")
    start = flour()
    order = new_order(client, qty=2)  # recipe uses 0.5 kg flour per unit
    assert flour()["reserved_quantity"] == pytest.approx(start["reserved_quantity"] + 1.0)
    for status in ("In Progress", "Ready"):
        assert client.post(f"/orders/{order['id']}/status", json={"status": status}).status_code == 200
    after = flour()
    assert after["quantity"] == pytest.approx(start["quantity"] - 1.0)
    assert after["reserved_quantity"] == pytest.approx(start["reserved_quantity"])
    client.post(f"/orders/{order['id']}/status", json={"status": "Delivered"})
    assert flour()["quantity"] == pytest.approx(start["quantity"] - 1.0)  # not consumed twice


def test_payments_validation(client):
    order = client.get("/orders", params={"search": "Ayesha"}).json()[0]
    assert client.post("/finance/payments", json={"order_id": order["id"], "amount": 500, "method": "Cash"}).status_code == 200
    assert client.post("/finance/payments", json={"order_id": order["id"], "amount": 0, "method": "Cash"}).status_code == 400
    assert client.post("/finance/payments", json={"order_id": order["id"], "amount": 99999, "method": "Cash"}).status_code == 400
    refreshed = client.get(f"/orders/{order['id']}").json()
    assert refreshed["remaining_balance"] == 2000
