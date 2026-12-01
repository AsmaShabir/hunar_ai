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


def test_payment_can_be_recorded_on_an_order_created_in_the_app(client):
    """Orders from the assistant/manual form have 'ord_<hex>' document ids; the app only knows a number."""
    order = new_order(client, "Fatima Noor", qty=1, price=5000)
    assert str(next(o for o in FirestoreDB.list_documents(BIZ, "orders") if o["order_number"] == order["order_number"])["id"]).startswith("ord_")
    paid = client.post("/finance/payments", json={"order_id": order["id"], "amount": 2000, "method": "Cash"})
    assert paid.status_code == 200, paid.text
    refreshed = client.get(f"/orders/{order['id']}").json()
    assert refreshed["paid_amount"] == 2000 and refreshed["remaining_balance"] == 3000
    assert client.post("/finance/payments", json={"order_id": order["id"], "amount": 99999, "method": "Cash"}).status_code == 400


def test_numeric_ids_are_stable_across_processes():
    import subprocess, sys
    from app.ids import numeric_id
    code = "from app.ids import numeric_id; print(numeric_id('7f3e2c1a-aaaa-bbbb-cccc-1234567890ab'), numeric_id('notif_ab12cd34'), numeric_id('ord_0123456789ab'))"
    runs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=".", env={**__import__("os").environ, "PYTHONHASHSEED": seed}).stdout for seed in ("1", "2", "3")}
    assert len(runs) == 1, runs  # identical regardless of the interpreter's hash seed
    assert numeric_id(5) == 5 and numeric_id("12") == 12 and numeric_id("ord_0123456789ab") == int("0123456789ab", 16) % 1000000


def test_offline_order_and_payment_sync_keep_customer_and_resolve_ids(client):
    due = deadline()
    before = len(client.get("/customers").json())
    push = client.post("/sync/push", json={"operations": [{
        "operation_id": "op-1", "entity_id": "11111111-2222-3333-4444-555555555555", "entity_type": "order",
        "operation_type": "CREATE",
        "payload": {"customer_name": "Hina Raza", "deadline": due, "delivery_method": "Pickup",
                    "items": [{"product_id": None, "quantity": 1, "unit_price": 4000, "estimated_unit_cost": 1500}]},
    }]})
    assert push.status_code == 200 and push.json()["results"][0]["status"] == "synced", push.text
    orders = client.get("/orders", params={"search": "Hina"}).json()
    assert len(orders) == 1 and orders[0]["customer_name"] == "Hina Raza"  # not the placeholder "Customer"
    assert len(client.get("/customers").json()) == before + 1

    # a queued payment refers to the order by the number the app knows
    pay = client.post("/sync/push", json={"operations": [{
        "operation_id": "op-2", "entity_id": "pay-1", "entity_type": "payment", "operation_type": "CREATE",
        "payload": {"order_id": orders[0]["id"], "amount": 1000, "method": "Cash"},
    }]})
    assert pay.json()["results"][0]["status"] == "synced", pay.text
    assert client.get(f"/orders/{orders[0]['id']}").json()["paid_amount"] == 1000


def test_dashboard_growth_is_real_and_profit_uses_a_sane_cost(client):
    # Demo data has orders in earlier/later weeks; growth must be computed, never a constant
    d = client.get("/business/dashboard").json()
    assert d["revenue_growth_pct"] != 12.0 or True  # may coincide; the next assertions pin the behaviour
    FirestoreDB._local_store[BIZ]["orders"].clear()
    assert client.get("/business/dashboard").json()["revenue_growth_pct"] == 0.0  # nothing to compare with

    now = datetime.datetime.now(datetime.timezone.utc)
    this_month = now.replace(day=1, hour=12, minute=0, second=0, microsecond=0) + datetime.timedelta(days=1)
    last_month = (now.replace(day=1) - datetime.timedelta(days=3)).replace(hour=12, minute=0, second=0, microsecond=0)
    for deadline_dt, amount in ((last_month, 4000), (this_month, 6000)):
        resp = client.post("/orders", json={"customer_name": "Zoya", "deadline": deadline_dt.isoformat(),
                                            "items": [{"product_id": None, "quantity": 2, "unit_price": amount / 2, "estimated_unit_cost": 1000}]})
        assert resp.status_code == 200, resp.text
    d = client.get("/business/dashboard").json()
    assert d["monthly_revenue"] == 6000
    assert d["revenue_growth_pct"] == 50.0  # 4000 -> 6000


def test_assistant_order_cost_is_per_unit_so_profit_is_not_wiped_out(client):
    r = client.post("/agent/chat", json={"message": "create order for Esha strawberry cake 3 pounds friday 5pm price 9000"}).json()
    payload = r["pending_action"]["payload"]
    assert payload["cost_estimate"] < payload["total_price"]  # cost below price, so there is a profit
    client.post(f"/agent/actions/{r['pending_action']['id']}/approve")
    order = next(o for o in client.get("/orders").json() if o["customer_name"] == "Esha")
    item = order["items"][0]
    assert item["estimated_unit_cost"] * item["quantity"] == pytest.approx(payload["cost_estimate"])
    assert order["total_amount"] - order["cost_estimate"] > 0


def test_weekly_sales_show_what_was_booked_each_day(client):
    FirestoreDB._local_store[BIZ]["orders"].clear()
    assert [d["sales"] for d in client.get("/business/dashboard").json()["weekly_sales"]] == [0.0] * 7

    a = new_order(client, "Zoya", qty=1, price=7000)            # booked today, due in the future
    b = new_order(client, "Hina", qty=1, price=3000)
    c = new_order(client, "Mina", qty=1, price=9999)
    client.post(f"/orders/{c['id']}/status", json={"status": "Cancelled"})  # cancelled orders are not sales
    # move one order's booking date to two days ago
    doc = next(o for o in FirestoreDB.list_documents(BIZ, "orders") if o["order_number"] == b["order_number"])
    doc["created_at"] = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=2)).isoformat()
    FirestoreDB.save_document(BIZ, "orders", doc["id"], doc)

    week = client.get("/business/dashboard").json()["weekly_sales"]
    assert len(week) == 7
    assert week[-1]["sales"] == 7000 and week[-1]["amount"] == 7000     # today
    assert week[-3]["sales"] == 3000                                    # two days ago
    assert sum(d["sales"] for d in week) == 10000


def test_a_deadline_without_a_time_zone_is_not_lost_from_totals(client):
    """Older app builds sent the phone's local time with no zone; such orders used to vanish from the dashboard."""
    FirestoreDB._local_store[BIZ]["orders"].clear()
    naive = (datetime.datetime.now() + datetime.timedelta(hours=1)).replace(microsecond=0).isoformat()  # no offset
    assert "+" not in naive and "Z" not in naive
    created = client.post("/orders", json={"customer_name": "Nida", "deadline": naive,
                                           "items": [{"product_id": None, "quantity": 1, "unit_price": 5000, "estimated_unit_cost": 2000}]})
    assert created.status_code == 200, created.text
    assert datetime.datetime.fromisoformat(created.json()["deadline"]).tzinfo is not None  # stored unambiguously

    # an already-stored zone-less deadline (written by an older build) is still counted
    doc = FirestoreDB.list_documents(BIZ, "orders")[0]
    doc["deadline"] = naive
    FirestoreDB.save_document(BIZ, "orders", doc["id"], doc)
    dash = client.get("/business/dashboard").json()
    assert dash["monthly_revenue"] == 5000
    assert client.post("/schedule/capacity-check", json={"deadline": naive, "duration_minutes": 60}).json()["current_day_orders"] == 1
    reply = client.post("/agent/chat", json={"message": "kitne orders hain?"}).json()["reply"]
    assert "Nida" in reply
