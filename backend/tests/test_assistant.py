"""Assistant routing, proposals and shopping-list behaviour (no network, in-memory Firestore)."""
import datetime
import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app
from app.config import settings
from app.firestore_db import FirestoreDB
from app.firebase import get_current_business_id
from app.services.seed_data import seed_demo_data
from app.agents import intent as nlu
from app.agents.intent import PKT, classify

BIZ = "assistant_test_biz"


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch):
    import app.agents.coordinator as coordinator
    app.dependency_overrides[get_current_business_id] = lambda: BIZ
    FirestoreDB._mock_mode = True
    FirestoreDB._local_store.clear()
    seed_demo_data(BIZ, reset=True)
    # Never talk to the real Gemini API from tests
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    coordinator._gemini_retry_at = 0.0
    yield
    FirestoreDB._local_store.clear()
    FirestoreDB._mock_mode = False
    app.dependency_overrides.pop(get_current_business_id, None)


@pytest.fixture
def client():
    return TestClient(app)


def chat(client, message, **extra):
    resp = client.post("/agent/chat", json={"message": message, **extra})
    assert resp.status_code == 200, resp.text
    return resp.json()


# ---------------------------------------------------------------- routing (pure)

@pytest.mark.parametrize("message", [
    "tell me the requirements of orders and how many orders are in pipeline",
    "what are the requirements for my orders in pipeline",
    "how many orders in pipeline and what do I need for them?",
    "which orders are due this week?",
    "Show me today's orders",
    "kitne orders hain?",
    "Kal ke orders ke liye kya khareedna hoga?",
    "Mera pending payment kya hai?",
    "how much advance did Ayesha pay?",
    "Check inventory",
    "Calculate price for 2500 cost 40% margin",
    "how do I create an order?",
    "Record a customer payment",
    "hello",
    "Assalam o Alaikum",
])
def test_questions_never_propose_an_action(message):
    assert classify(message).intent not in ("ORDER_PROPOSAL", "PAYMENT_PROPOSAL")


@pytest.mark.parametrize("message", [
    "tuesday order, stawbeery cake 2 pound",
    "Mujhe tuesday ko strawberry cake chahiye 2 pound",
    "I need a strawberry cake 2 pounds for wednesday 2 pm",
    "this is my order: chocolate cake 3 pounds friday 5pm",
    "Assalam o Alaikum, mujhe 2 pound fresh pineapple cake chahiye Saturday sham 6 bje. Customer: Ali Raza 03217654321.",
    "create an order for Ayesha 2 pound cake friday",
    "Mujhe kal 2 pound cake chahiye, 1000 advance de dungi",
])
def test_customer_inquiries_become_order_proposals(message):
    assert classify(message).intent == "ORDER_PROPOSAL"


def test_greeting_matches_whole_words_only():
    # 'hi' used to match inside 'chahiye', 'which' and 'this'
    assert classify("Mujhe cake chahiye").intent == "ORDER_PROPOSAL"
    assert classify("which orders are pending").intent == "ORDERS_QUERY"
    assert classify("hi").intent == "GREETING"


def test_deadline_uses_first_weekday_and_pakistan_time():
    now = datetime.datetime(2026, 12, 1, 10, 0, tzinfo=PKT)  # a Tuesday
    d = nlu.extract_deadline("order for wednesday 2:00 pm, strawberry cake", now)
    assert (d.strftime("%A"), d.hour, d.minute, d.utcoffset()) == ("Wednesday", 14, 0, datetime.timedelta(hours=5))
    d = nlu.extract_deadline("tuesday or wednesday cake", now)
    assert d.strftime("%A") == "Tuesday" and d.date() == datetime.date(2026, 12, 8)
    d = nlu.extract_deadline("Saturday sham 6 bje", now)
    assert (d.strftime("%A"), d.hour) == ("Saturday", 18)
    assert nlu.extract_deadline("cake for 5th dec 3pm", now).date() == datetime.date(2026, 12, 5)


def test_quantity_ignores_times_and_phone_numbers():
    assert nlu.extract_quantity("wednesday 2:00 pm strawberry cake") is None
    assert nlu.extract_quantity("Customer Ali 03217654321 cake") is None
    assert nlu.extract_quantity("2 chocolate cakes") == 2.0
    assert nlu.extract_quantity("3 pound cake") is None  # pounds are a size, not a count
    assert nlu.extract_size("3 pound cake") == (3.0, "lb")
    assert nlu.extract_size("a 2 kg cake") == (2.0, "kg")


def test_flavor_typos_are_recognised():
    assert nlu.detect_flavor("stawbeery cake") == "Fresh Strawberry Cake"
    assert nlu.detect_flavor("pinapple cake") == "Fresh Pineapple Cake"
    assert nlu.detect_flavor("hello there") is None


# ---------------------------------------------------------------- chat endpoint

def test_pipeline_and_requirements_question_has_no_confirm_button(client):
    data = chat(client, "tell me the requirements of orders and how many orders are in pipeline")
    assert data["pending_action"] is None
    assert data["card_type"] == "ShoppingListCard"
    assert "4 order(s) in your pipeline" in data["reply"]
    assert "All-Purpose Flour" in data["reply"]
    assert all("material_name" in i for i in data["card_data"]["items"])
    # Read-only questions must not create any proposal document
    assert FirestoreDB.list_documents(BIZ, "agent_actions") == []


def test_todays_orders_only_lists_orders_due_today(client):
    data = chat(client, "Show me today's orders")
    assert data["pending_action"] is None
    assert "no orders due today" in data["reply"]
    # Move one order to later today (PKT) and ask again
    order = FirestoreDB.get_document(BIZ, "orders", "1")
    order["deadline"] = (datetime.datetime.now(PKT).replace(hour=23, minute=59)).isoformat()
    FirestoreDB.save_document(BIZ, "orders", "1", order)
    data = chat(client, "Show me today's orders")
    assert "#HN-0001" in data["reply"] and "#HN-0002" not in data["reply"]


def test_order_inquiry_proposal_then_confirm_creates_the_right_order(client):
    data = chat(client, "tuesday 5pm order, stawbeery cake 2 pound")
    assert data["card_type"] == "OrderDraftCard"
    assert data["pending_action"]["action_type"] == "CREATE_ORDER"
    payload = data["pending_action"]["payload"]
    assert payload["product_name"] == "Fresh Strawberry Cake"
    assert payload["quantity"] == 1.0  # one cake that weighs 2 pounds
    assert "Size: 2 lb" in payload["customization"]
    deadline = datetime.datetime.fromisoformat(payload["deadline"])
    assert deadline.strftime("%A") == "Tuesday" and deadline.utcoffset() == datetime.timedelta(hours=5)
    assert "Tuesday" in data["reply"]

    before = len(client.get("/orders").json())
    appr = client.post(f"/agent/actions/{data['pending_action']['id']}/approve")
    assert appr.status_code == 200, appr.text
    orders = client.get("/orders").json()
    assert len(orders) == before + 1
    assert any(o["items"][0]["product_name"] == "Fresh Strawberry Cake" for o in orders)


def test_due_date_and_time_are_never_invented(client):
    # No day, no time: the proposal has no deadline and says what is missing
    data = chat(client, "a strawberry cake , 2 pounds, 3 layers . with name Asma")
    assert data["pending_action"]["payload"]["deadline"] is None
    assert data["missing_information"] == ["due date", "due time"]
    assert "due date and time" in data["reply"]
    assert data["pending_action"]["payload"]["product_name"] == "Fresh Strawberry Cake"
    assert data["pending_action"]["payload"]["customer_name"] == "Asma"

    # Day but no time: the day is kept as a hint, the time is still requested
    data = chat(client, "Mujhe tuesday ko strawberry cake chahiye 2 pound")
    payload = data["pending_action"]["payload"]
    assert payload["deadline"] is None and payload["deadline_hint"]
    assert data["missing_information"] == ["due time"]

    # Time but no day
    data = chat(client, "chocolate cake 1 pound at 6pm")
    assert data["pending_action"]["payload"]["deadline"] is None
    assert data["missing_information"] == ["due date"]

    # Both stated: nothing missing
    data = chat(client, "chocolate cake 1 pound friday 6pm")
    assert data["pending_action"]["payload"]["deadline"] and data["missing_information"] is None


def test_confirming_without_a_due_date_is_refused_until_one_is_chosen(client):
    data = chat(client, "create order for client named Ahmad of chocolate cake 1 pound")
    action_id = data["pending_action"]["id"]
    customers = len(FirestoreDB.list_documents(BIZ, "customers"))
    orders = len(client.get("/orders").json())

    refused = client.post(f"/agent/actions/{action_id}/approve")
    assert refused.status_code == 400 and "due date and time" in refused.json()["detail"]
    # a refused approval changes nothing (no stray customer, no order)
    assert len(FirestoreDB.list_documents(BIZ, "customers")) == customers
    assert len(client.get("/orders").json()) == orders

    chosen = "2030-01-15T17:30:00+00:00"
    ok = client.post(f"/agent/actions/{action_id}/approve", json={"deadline": chosen})
    assert ok.status_code == 200, ok.text
    created = [o for o in client.get("/orders").json() if o["customer_name"] == "Ahmad"]
    assert len(created) == 1
    assert datetime.datetime.fromisoformat(created[0]["deadline"]) == datetime.datetime.fromisoformat(chosen)


def test_stated_price_is_used_instead_of_a_computed_one(client):
    data = chat(client, "create order , customer name : Esha ,strawberry cake , 3 pounds . price 7 thousand")
    payload = data["pending_action"]["payload"]
    assert payload["customer_name"] == "Esha"
    assert payload["product_name"] == "Fresh Strawberry Cake"
    assert payload["quantity"] == 1.0 and "Size: 3 lb" in payload["customization"]
    assert payload["total_price"] == 7000 and payload["unit_price"] == 7000
    assert "Rs. 7,000" in data["reply"] and "as you said" in data["reply"]

    per_pound = chat(client, "strawberry cake 3 pounds friday 5pm price 1500 per pound")
    assert per_pound["pending_action"]["payload"]["total_price"] == 4500

    # no price stated: the catalogue/estimate is used and labelled as a quote
    quoted = chat(client, "chocolate cake 1 pound friday 5pm")
    assert "Quoted price" in quoted["reply"]

    # the advance is not mistaken for the price
    both = chat(client, "strawberry cake 2 pounds friday 5pm advance 2000 price 7000")
    assert both["pending_action"]["payload"]["total_price"] == 7000
    assert both["pending_action"]["payload"]["advance_payment"] == 2000


@pytest.mark.parametrize("text,amount", [
    ("Ayesha ne 2 hazar advance diya", 2000),
    ("Ayesha ne 2000 rupees advance diye hain", 2000),
    ("advance 1,500", 1500),
])
def test_amounts_understand_hazar_and_thousand(text, amount):
    assert nlu.extract_amount(text) == amount


@pytest.mark.parametrize("message,expected", [
    ("make an order for Esha, strawberry cake 2 pounds", "Esha"),
    ("create order , customer name : Esha ,strawberry cake , 3 pounds . price 7 thousand", "Esha"),
    ("create order for me of client named Ahmad of chocolate cake 1 pound.", "Ahmad"),
    ("a strawberry cake , 2 pounds, 3 layers . with name Asma", "Asma"),
    ("Customer: Ali Raza 03217654321 pineapple cake", "Ali Raza"),
    ("customer name is Sara Khan, 2 pound cake", "Sara Khan"),
    ("order for naam Hamza cake tomorrow", "Hamza"),
    ("order for naam Bilal cake tomorrow", "Bilal Ahmed"),  # an existing customer is matched by first name
])
def test_customer_name_is_extracted_cleanly(client, message, expected):
    data = chat(client, message)
    assert data["pending_action"]["payload"]["customer_name"] == expected


def test_order_with_advance_carries_the_advance(client):
    data = chat(client, "Mujhe kal 2 pound cake chahiye, 1000 advance de dungi")
    assert data["pending_action"]["payload"]["advance_payment"] == 1000.0


def test_scanner_endpoint_always_extracts_an_order(client):
    resp = client.post("/agent/analyze-order", json={
        "message": "Assalam o Alaikum, mujhe 2 pound fresh pineapple cake chahiye Saturday sham 6 bje. Customer: Ali Raza 03217654321."
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["pending_action"]["action_type"] == "CREATE_ORDER"
    assert data["card_data"]["customer_name"] == "Ali Raza"
    assert data["card_data"]["product_name"] == "Fresh Pineapple Cake"
    # even a bare greeting-like text goes through extraction rather than a canned greeting
    resp = client.post("/agent/analyze-order", json={"message": "Assalam o Alaikum cake"})
    assert resp.json()["intent"] == "ORDER_PROPOSAL"


def test_payment_proposal_edge_cases_do_not_crash(client):
    over = chat(client, "Ayesha ne 9000 advance diya")
    assert over["pending_action"] is None and "exceeds" in over["reply"]
    paid_up = chat(client, "Zainab ne 500 advance diya")
    assert paid_up["pending_action"] is None and "fully paid" in paid_up["reply"]
    unknown = chat(client, "Zoya ne 500 advance diya")
    assert unknown["pending_action"] is None and "could not find" in unknown["reply"]
    ok = chat(client, "Ayesha ne 500 advance diya")
    assert ok["pending_action"]["action_type"] == "RECORD_PAYMENT"


def test_price_calculation_and_inventory_chips_work(client):
    price = chat(client, "Calculate price for 2500 cost 40% margin")
    assert price["card_type"] == "PricingCard" and price["pending_action"] is None
    assert price["card_data"]["rounded_price"] > 2500
    stock = chat(client, "Check inventory")
    assert stock["intent"] == "INVENTORY_CHECK" and stock["pending_action"] is None


def test_new_customer_gets_unique_id_and_is_reused(client):
    first = chat(client, "Customer: Ali Raza 2 pound strawberry cake friday 5pm")
    client.post(f"/agent/actions/{first['pending_action']['id']}/approve")
    count = len(FirestoreDB.list_documents(BIZ, "customers"))
    second = chat(client, "Customer: Ali Raza 1 pound strawberry cake saturday 5pm")
    client.post(f"/agent/actions/{second['pending_action']['id']}/approve")
    assert len(FirestoreDB.list_documents(BIZ, "customers")) == count  # same name -> reused
    ids = [str(c["id"]) for c in FirestoreDB.list_documents(BIZ, "customers")]
    assert len(ids) == len(set(ids))


# ---------------------------------------------------------------- Gemini usage

def test_gemini_is_not_called_for_business_questions(client):
    import app.agents.coordinator as coordinator
    with patch.object(settings, "GOOGLE_API_KEY", "dummy_key"), \
            patch.object(coordinator.HunarCoordinatorAgent, "_run_gemini_agent", side_effect=AssertionError("must not be called")):
        data = chat(client, "how many orders in pipeline")
        assert data["intent"] == "ORDERS_QUERY"


def test_gemini_failure_pauses_retries_and_falls_back(client):
    import app.agents.coordinator as coordinator
    calls = []

    def boom(self, *a, **k):
        calls.append(1)
        raise Exception("403 PERMISSION_DENIED")

    with patch.object(settings, "GOOGLE_API_KEY", "dummy_key"), \
            patch.object(coordinator.HunarCoordinatorAgent, "_run_gemini_agent", boom):
        first = chat(client, "what is the weather like")
        second = chat(client, "what is the weather like")
    assert first["warnings"] and "403 PERMISSION_DENIED" in first["warnings"][0]
    assert first["intent"] == "GENERAL_ASSISTANCE" and first["pending_action"] is None
    assert len(calls) == 1  # second message skipped the doomed call
    assert second["intent"] == "GENERAL_ASSISTANCE"


# ---------------------------------------------------------------- shopping list

def test_manual_items_survive_refresh_and_can_be_removed(client):
    base = client.post("/inventory/shopping-lists").json()
    base_count = len(base["items"])

    added = client.post("/inventory/shopping-lists/items", json={
        "material_name": "Gold Ribbon", "quantity": 3, "unit": "rolls", "estimated_cost": 450
    })
    assert added.status_code == 200
    assert added.json()["status"] == "success" and added.json()["item"]["is_manual"] is True
    names = [i["material_name"] for i in added.json()["shopping_list"]["items"]]
    assert "Gold Ribbon" in names and len(names) == base_count + 1

    # Opening the page regenerates the list: the manual item must still be there
    refreshed = client.post("/inventory/shopping-lists").json()
    manual = [i for i in refreshed["items"] if i["is_manual"]]
    assert [i["material_name"] for i in manual] == ["Gold Ribbon"]
    ids = [i["id"] for i in refreshed["items"]]
    assert len(ids) == len(set(ids))

    # One living list, not a new document per refresh
    assert len(FirestoreDB.list_documents(BIZ, "shopping_lists")) == 1
    listing = client.get("/inventory/shopping-lists")
    assert listing.status_code == 200 and len(listing.json()) == 1

    removed = client.delete(f"/inventory/shopping-lists/items/{manual[0]['id']}")
    assert removed.status_code == 200
    remaining = removed.json()["shopping_list"]["items"]
    assert all(not i["is_manual"] for i in remaining)
    # auto-generated items cannot be deleted through the manual endpoint
    auto_id = remaining[0]["id"]
    assert client.delete(f"/inventory/shopping-lists/items/{auto_id}").status_code == 400


def test_manual_item_validation(client):
    assert client.post("/inventory/shopping-lists/items", json={"quantity": 2}).status_code == 400
    assert client.post("/inventory/shopping-lists/items", json={"material_name": "Foil", "quantity": "abc"}).status_code == 400
    assert client.post("/inventory/shopping-lists/items", json={"material_name": "Foil", "quantity": -1}).status_code == 400


def test_a_similar_name_is_not_mistaken_for_an_existing_customer(client):
    """'Esha' is a different person from the existing 'Ayesha Tariq' (substring match used to merge them)."""
    data = chat(client, "create order for Esha strawberry cake 3 pounds friday 5pm price 9000")
    payload = data["pending_action"]["payload"]
    assert payload["customer_name"] == "Esha"
    assert payload["customer_id"] is None and payload["customer_phone"] is None  # not Ayesha's record
    client.post(f"/agent/actions/{data['pending_action']['id']}/approve")
    names = [c["name"] for c in client.get("/customers").json()]
    assert "Esha" in names and "Ayesha Tariq" in names
    esha_orders = client.get("/orders", params={"search": "Esha"}).json()
    assert {o["customer_name"] for o in esha_orders} >= {"Esha"}

    # a payment from Esha must not land on Ayesha's order, and Ayesha still matches by first name
    pay = chat(client, "Esha ne 500 advance diya")
    assert pay["pending_action"] is None or pay["pending_action"]["payload"]["customer_name"] != "Ayesha Tariq"
    ayesha = chat(client, "Ayesha ne 500 advance diya")
    assert ayesha["pending_action"]["payload"]["customer_name"] == "Ayesha Tariq"


@pytest.mark.parametrize("message,product", [
    ("create an order . customer name is Esha . frozen themed cake , 3 pounds . price is 8 thousand", "Frozen Themed Cake"),
    ("customer Esha oreo cake 2 pounds friday 5pm", "Oreo Cake"),    # the customer's name is not part of the product
    ("order for Hamza a themed cake 1 pound tomorrow 4pm", "Themed Cake"),
    ("Mujhe 2 pound cake chahiye kal 5 bje", "Custom Cake"),
    ("create order for Sara cake 3 pounds friday 5pm", "Custom Cake"),
])
def test_custom_cake_names_describe_what_was_asked_for(client, message, product):
    data = chat(client, message)
    assert data["pending_action"]["payload"]["product_name"] == product


def test_the_exact_message_from_the_app(client):
    data = chat(client, "create an order . customer name is Esha . frozen themed cake , 3 pounds . price is 8 thousand")
    payload = data["pending_action"]["payload"]
    assert (payload["customer_name"], payload["quantity"], payload["total_price"]) == ("Esha", 1.0, 8000)
    assert payload["customer_id"] is None  # a new customer, not Ayesha
    assert payload["deadline"] is None and data["missing_information"] == ["due date", "due time"]
