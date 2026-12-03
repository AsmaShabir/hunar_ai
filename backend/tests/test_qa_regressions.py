"""Regression tests for the bugs found in the QA pass (see QA_REPORT.md). All run on mocked Firestore."""
import datetime
import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("GOOGLE_API_KEY", "")

from app.main import app
from app.firestore_db import FirestoreDB
from app.firebase import get_current_business_id

BIZ = "qa_regression_biz"
OTHER = "qa_regression_other"


@pytest.fixture(autouse=True)
def mock_db():
    app.dependency_overrides[get_current_business_id] = lambda: BIZ
    FirestoreDB._mock_mode = True
    FirestoreDB._local_store.clear()
    yield
    FirestoreDB._local_store.clear()
    FirestoreDB._mock_mode = False
    app.dependency_overrides.pop(get_current_business_id, None)


@pytest.fixture
def client():
    return TestClient(app)


DEADLINE = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=2)).isoformat()


def setup_bakery(client):
    ids = {}
    for name, unit, qty in [("Flour", "g", 5000), ("Eggs", "pcs", 30)]:
        ids[name] = client.post("/inventory", json={"name": name, "unit": unit, "quantity": qty, "cost_per_unit": 1}).json()["id"]
    mats = [
        {"inventory_item_id": ids["Flour"], "required_quantity": 500, "unit": "g"},
        {"inventory_item_id": ids["Eggs"], "required_quantity": 4, "unit": "pcs"},
    ]
    cake = client.post("/products", json={"name": "Chocolate Cake", "category": "Cakes", "selling_price": 2500,
                                          "estimated_cost": 900, "production_minutes": 120, "materials": mats}).json()["id"]
    brownie = client.post("/products", json={"name": "Brownie Box", "category": "Brownies", "selling_price": 1200,
                                             "estimated_cost": 400, "production_minutes": 30, "materials": []}).json()["id"]
    client.post("/customers", json={"name": "Fatima Ali", "phone_optional": "03001234567"})
    return ids, cake, brownie


def make_order(client, cake, qty=2, **extra):
    r = client.post("/orders", json={"customer_name": "Fatima Ali", "deadline": DEADLINE,
                                     "items": [{"product_id": cake, "quantity": qty, "unit_price": 2500}], **extra})
    assert r.status_code == 200, r.text
    return r.json()


def stock(client, name="Flour"):
    item = next(i for i in client.get("/inventory").json() if i["name"] == name)
    return item["quantity"], item["reserved_quantity"]


# ---------------- BUG-01: order input validation ----------------

@pytest.mark.parametrize("items", [
    [{"quantity": 0, "unit_price": 100}],
    [{"quantity": -1, "unit_price": 100}],
    [{"quantity": 1, "unit_price": -5}],
    [],
])
def test_orders_reject_invalid_items(client, items):
    r = client.post("/orders", json={"customer_name": "X", "deadline": DEADLINE, "items": items})
    assert r.status_code in (400, 422)
    assert client.get("/orders").json() == []


def test_orders_reject_negative_advance(client):
    r = client.post("/orders", json={"customer_name": "X", "deadline": DEADLINE, "advance_payment": -10,
                                     "items": [{"quantity": 1, "unit_price": 100}]})
    assert r.status_code in (400, 422)


# ---------------- BUG-02: order status transitions ----------------

def test_delivered_order_cannot_be_cancelled_or_reopened(client):
    _, cake, _ = setup_bakery(client)
    first = make_order(client, cake, qty=2)
    second = make_order(client, cake, qty=1)
    assert client.post(f"/orders/{first['id']}/status", json={"status": "Delivered"}).status_code == 200
    on_hand, reserved = stock(client)
    assert (on_hand, reserved) == (4000.0, 500.0)  # first consumed, second still reserved

    for status in ("Cancelled", "Ready", "Confirmed", "In Progress"):
        r = client.post(f"/orders/{first['id']}/status", json={"status": status})
        assert r.status_code == 400, status
    assert stock(client) == (4000.0, 500.0)  # nothing consumed twice, other order's reservation intact
    assert second["id"]


def test_cancelled_order_cannot_be_revived(client):
    _, cake, _ = setup_bakery(client)
    order = make_order(client, cake, qty=2)
    assert client.post(f"/orders/{order['id']}/status", json={"status": "Cancelled"}).status_code == 200
    assert stock(client) == (5000.0, 0.0)
    for status in ("Confirmed", "Ready", "Delivered"):
        assert client.post(f"/orders/{order['id']}/status", json={"status": status}).status_code == 400
    assert stock(client) == (5000.0, 0.0)


def test_cancelling_twice_releases_stock_once(client):
    _, cake, _ = setup_bakery(client)
    a = make_order(client, cake, qty=1)
    make_order(client, cake, qty=1)
    assert stock(client) == (5000.0, 1000.0)
    client.post(f"/orders/{a['id']}/status", json={"status": "Cancelled"})
    client.post(f"/orders/{a['id']}/status", json={"status": "Cancelled"})
    assert stock(client) == (5000.0, 500.0)


def test_orders_cannot_move_backwards(client):
    _, cake, _ = setup_bakery(client)
    order = make_order(client, cake, qty=1)
    assert client.post(f"/orders/{order['id']}/status", json={"status": "Ready"}).status_code == 200
    assert client.post(f"/orders/{order['id']}/status", json={"status": "In Progress"}).status_code == 400
    assert stock(client) == (4500.0, 0.0)


def test_patch_with_status_keeps_status_and_other_edits(client):
    _, cake, _ = setup_bakery(client)
    order = make_order(client, cake, qty=1)
    r = client.patch(f"/orders/{order['id']}", json={"status": "In Progress", "notes": "extra sprinkles"})
    assert r.status_code == 200
    assert r.json()["status"] == "In Progress" and r.json()["notes"] == "extra sprinkles"
    bad = client.patch(f"/orders/{order['id']}", json={"status": "Bogus"})
    assert bad.status_code == 400


# ---------------- BUG-04: payments on cancelled orders ----------------

def test_no_payment_on_cancelled_order(client):
    _, cake, _ = setup_bakery(client)
    order = make_order(client, cake, qty=1)
    client.post(f"/orders/{order['id']}/status", json={"status": "Cancelled"})
    r = client.post("/finance/payments", json={"order_id": order["id"], "amount": 100})
    assert r.status_code == 400
    assert client.get(f"/orders/{order['id']}").json()["paid_amount"] == 0


# ---------------- BUG-05: input validation elsewhere ----------------

def test_inventory_rejects_negative_values(client):
    assert client.post("/inventory", json={"name": "Neg", "unit": "g", "quantity": -5, "cost_per_unit": 1}).status_code == 422
    assert client.post("/inventory", json={"name": " ", "unit": "g", "quantity": 5, "cost_per_unit": 1}).status_code == 422
    item = client.post("/inventory", json={"name": "Sugar", "unit": "g", "quantity": 100, "cost_per_unit": 1}).json()
    assert client.patch(f"/inventory/{item['id']}", json={"quantity": -1}).status_code == 422
    neg = client.post("/inventory/adjustments", json={"inventory_item_id": item["id"], "movement_type": "PURCHASE", "quantity": -50})
    assert neg.status_code == 400
    over = client.post("/inventory/adjustments", json={"inventory_item_id": item["id"], "movement_type": "CONSUMPTION", "quantity": 500})
    assert over.status_code == 400
    assert stock(client, "Sugar")[0] == 100.0


def test_expense_product_and_customer_validation(client):
    assert client.post("/finance/expenses", json={"title": "x", "amount": -100}).status_code == 422
    assert client.post("/finance/expenses", json={"title": "", "amount": 100}).status_code == 422
    base = {"category": "Cakes", "selling_price": 100, "estimated_cost": 10, "production_minutes": 30, "materials": []}
    assert client.post("/products", json={**base, "name": "  "}).status_code == 422
    assert client.post("/products", json={**base, "name": "Neg", "selling_price": -5}).status_code == 422
    assert client.post("/products", json={**base, "name": "Pastry"}).status_code == 200
    assert client.post("/products", json={**base, "name": "pastry"}).status_code == 400  # duplicate, any case
    assert client.post("/customers", json={"name": ""}).status_code == 422


def test_pricing_calculator_rejects_negative_costs(client):
    ok = client.post("/finance/calculate-price", json={"ingredients_cost": 1800, "labour_cost": 200, "packaging_cost": 150,
                                                       "utilities_cost": 150, "desired_margin_percent": 40})
    assert ok.status_code == 200 and ok.json()["total_cost"] == 2300
    assert client.post("/finance/calculate-price", json={"ingredients_cost": -500}).status_code == 422
    assert client.post("/finance/calculate-price", json={"ingredients_cost": 100, "desired_margin_percent": 100}).status_code == 422


# ---------------- BUG-07: executed action cannot be rejected ----------------

def test_executed_action_cannot_be_rejected(client):
    setup_bakery(client)
    chat = client.post("/agent/chat", json={"message": "Fatima ke liye 2 chocolate cakes ka order banana hai."}).json()
    action_id = chat["pending_action"]["id"]
    assert client.post(f"/agent/actions/{action_id}/approve", json={"deadline": DEADLINE}).status_code == 200
    r = client.post(f"/agent/actions/{action_id}/reject")
    assert r.status_code == 400
    assert FirestoreDB.get_document(BIZ, "agent_actions", action_id)["status"] == "executed"
    assert len(client.get("/orders").json()) == 1


# ---------------- BUG-03 / BUG-08: assistant must not invent data ----------------

def chat(client, message, **extra):
    r = client.post("/agent/chat", json={"message": message, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def scan(client, message, image=None):
    r = client.post("/agent/analyze-order", json={"message": message, "image_base64": image})
    assert r.status_code == 200, r.text
    return r.json()


def test_scanner_two_cakes_and_a_brownie_box_uses_the_catalogue(client):
    setup_bakery(client)
    data = scan(client, "I need two chocolate cakes and one brownie box for tomorrow. My budget is 7,000 rupees.")
    payload = data["pending_action"]["payload"]
    assert payload["product_name"] == "Chocolate Cake"
    assert payload["quantity"] == 2
    assert payload["total_price"] == 5000  # the 7,000 budget is a ceiling, not the price
    assert "Brownie Box" in " ".join(data["pending_action"]["warnings"] or [])  # second item is flagged, not dropped silently


def test_pounds_are_the_size_of_one_cake_not_the_quantity(client):
    setup_bakery(client)
    data = scan(client, "Mujhe 2 pound chocolate cake chahiye. Pink decoration. Delivery Friday ko chahiye.")
    payload = data["pending_action"]["payload"]
    assert payload["quantity"] == 1 and payload["total_price"] == 2500
    assert "Size: 2 lb" in payload["customization"]
    two = scan(client, "I need 2 chocolate cakes, 2 pound each")
    assert two["pending_action"]["payload"]["quantity"] == 2
    assert two["pending_action"]["payload"]["total_price"] == 5000
    per_pound = scan(client, "chocolate cake 3 pounds friday 5pm price 1500 per pound")
    assert per_pound["pending_action"]["payload"]["total_price"] == 4500


def test_scanner_does_not_use_delivery_as_customer_name(client):
    setup_bakery(client)
    data = scan(client, "Assalam o Alaikum. Mujhe 2 pound chocolate cake chahiye. Pink decoration honi chahiye. Delivery Friday ko chahiye. Price bata dein.")
    payload = data["pending_action"]["payload"]
    assert payload["customer_name"] != "Delivery"
    assert payload["product_name"] == "Chocolate Cake"


def test_unlisted_product_is_flagged_as_an_estimate(client):
    setup_bakery(client)
    data = scan(client, "Mujhe birthday cake chahiye.")
    payload = data["pending_action"]["payload"]
    assert payload["product_name"] == "Birthday Cake"
    assert any("estimate" in w for w in data["pending_action"]["warnings"])


def test_quantity_correction_uses_the_latest_number():
    from app.agents import intent as nlu
    assert nlu.extract_quantity("I want 3 cupcakes. Actually make that 6 cupcakes.") == 6.0
    assert nlu.extract_quantity("3 pound cake") is None


def test_plain_cupcakes_are_not_turned_into_a_branded_product(client):
    setup_bakery(client)
    data = scan(client, "I want 3 cupcakes. Actually make that 6 cupcakes.")
    payload = data["pending_action"]["payload"]
    assert payload["quantity"] == 6 and payload["product_name"] == "Cupcakes"


def test_claimed_advance_never_records_a_payment(client):
    setup_bakery(client)
    scan(client, "Chocolate cake 2500 ka hai? Main 1000 advance de chuki hoon.")
    assert client.get("/finance/payments").json() == []


def test_image_without_gemini_asks_for_text_instead_of_inventing_an_order(client):
    setup_bakery(client)
    data = scan(client, "Extract customer inquiry details from this screenshot", image="iVBORw0KGgo=")
    assert data["pending_action"] is None and data["card_type"] is None
    assert "type or paste" in data["reply"].lower()
    assert client.get("/orders").json() == []


def test_balance_questions_use_real_order_balances(client):
    _, cake, _ = setup_bakery(client)
    order = make_order(client, cake, qty=1)
    client.post("/finance/payments", json={"order_id": order["id"], "amount": 1000})
    for q in ("Is order ki payment kitni baqi hai?", "HN-0001 ka balance kitna hai", "Fatima ka balance kitna hai?"):
        reply = chat(client, q)
        assert reply["intent"] == "FINANCE_CHECK" and reply["pending_action"] is None
        assert "1,500" in reply["reply"], (q, reply["reply"])
    missing = chat(client, "HN-0099 ka balance kitna hai")
    assert "couldn't find order HN-0099" in missing["reply"]


def test_products_and_customer_debt_questions(client):
    _, cake, _ = setup_bakery(client)
    make_order(client, cake, qty=1)
    products = chat(client, "what products do I sell?")
    assert products["intent"] == "PRODUCTS_QUERY"
    assert "Chocolate Cake" in products["reply"] and "2,500" in products["reply"]
    owed = chat(client, "how much is pending from customers?")
    assert owed["intent"] == "FINANCE_CHECK" and "2,500" in owed["reply"]


def test_unknown_customer_or_order_is_reported_as_missing(client):
    _, cake, _ = setup_bakery(client)
    make_order(client, cake, qty=1)
    nobody = chat(client, "Show orders of Zubaida Noor")
    assert "couldn't find any customer named Zubaida Noor" in nobody["reply"]
    nothing = chat(client, "Show order HN-9999")
    assert "couldn't find order HN-9999" in nothing["reply"]
    known = chat(client, "Show orders of Fatima Ali")
    assert "Fatima Ali has 1 order" in known["reply"]


# ---------------- isolation (SEC-04 to SEC-11) ----------------

def test_other_business_cannot_touch_these_records(client):
    _, cake, _ = setup_bakery(client)
    order = make_order(client, cake, qty=1)
    app.dependency_overrides[get_current_business_id] = lambda: OTHER
    assert client.get(f"/orders/{order['id']}").status_code == 404
    assert client.post(f"/orders/{order['id']}/status", json={"status": "Cancelled"}).status_code == 404
    assert client.post("/finance/payments", json={"order_id": order["id"], "amount": 10}).status_code == 400
    assert client.get("/inventory").json() == []
    app.dependency_overrides[get_current_business_id] = lambda: BIZ
    assert client.get(f"/orders/{order['id']}").json()["status"] == "Confirmed"


def test_dashboard_orders_count_is_every_order_that_is_not_cancelled(client):
    _, cake, _ = setup_bakery(client)
    a = make_order(client, cake, qty=1)
    make_order(client, cake, qty=1)
    delivered = make_order(client, cake, qty=1)
    client.post(f"/orders/{delivered['id']}/status", json={"status": "Delivered"})
    client.post(f"/orders/{a['id']}/status", json={"status": "Cancelled"})
    dash = client.get("/business/dashboard").json()
    assert dash["orders_count"] == 2  # one pending plus one delivered; the cancelled one is not counted
    assert dash["pending_orders_count"] == 1


def test_customer_names_are_unique_ignoring_case(client):
    assert client.post("/customers", json={"name": "Maryam Hassan"}).status_code == 200
    assert client.post("/customers", json={"name": "maryam hassan "}).status_code == 400
    assert len(client.get("/customers").json()) == 1


def test_demo_data_in_production_only_fills_an_empty_workspace(client, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "APP_ENV", "production")
    first = client.post("/business/demo/seed")
    assert first.status_code == 200, first.text
    assert client.get("/orders").json()  # sample orders were added
    again = client.post("/business/demo/seed")
    assert again.status_code == 403  # now it has records: refuse instead of overwriting
    app.dependency_overrides[get_current_business_id] = lambda: OTHER
    _, cake, _ = setup_bakery(client)
    make_order(client, cake, qty=1)
    assert client.post("/business/demo/seed").status_code == 403  # a real business is never touched


@pytest.mark.parametrize("message,expected", [
    ("make order of fatima zahra chocolate cake 2 pound friday 5pm", "Fatima Zahra"),
    ("Fatima Zahra ke liye chocolate cake 2 pound friday 5pm", "Fatima Zahra"),
    ("create an order for Fatima Zahra, chocolate cake, 2 pound, friday 5pm", "Fatima Zahra"),
    ("fatima ali ka chocolate cake 2 pound order friday 5pm", "Fatima Ali"),
    ("Fatima ke liye chocolate cake 2 pound friday 5pm", "Fatima Ali"),
])
def test_a_different_surname_is_a_different_customer(client, message, expected):
    setup_bakery(client)  # saves "Fatima Ali"
    payload = chat(client, message)["pending_action"]["payload"]
    assert payload["customer_name"] == expected
    assert payload["product_name"] == "Chocolate Cake"
    if expected == "Fatima Zahra":
        assert payload["customer_id"] is None  # not Fatima Ali's record


def test_new_surname_gets_its_own_customer_and_orders_stay_separate(client):
    setup_bakery(client)
    first = chat(client, "make order of fatima zahra chocolate cake 2 pound friday 5pm")
    assert client.post(f"/agent/actions/{first['pending_action']['id']}/approve").status_code == 200
    names = sorted(c["name"] for c in client.get("/customers").json())
    assert names == ["Fatima Ali", "Fatima Zahra"]
    second = chat(client, "Fatima Zahra ke liye brownie box friday 6pm")
    assert second["pending_action"]["payload"]["customer_name"] == "Fatima Zahra"
    assert second["pending_action"]["payload"]["customer_id"] is not None  # now a saved customer
    orders = client.get("/orders").json()
    assert [o["customer_name"] for o in orders] == ["Fatima Zahra"]


def test_two_customers_with_the_same_first_name_ask_for_the_full_name(client):
    setup_bakery(client)
    client.post("/customers", json={"name": "Fatima Zahra"})
    data = chat(client, "Fatima ke liye chocolate cake friday 5pm")
    assert data["pending_action"]["payload"]["customer_name"] == "Fatima"
    assert any("more than one Fatima" in w for w in data["pending_action"]["warnings"])
