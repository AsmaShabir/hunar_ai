import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.firebase import get_current_business_id
from app.services.seed_data import seed_demo_data
from app.firestore_db import FirestoreDB

TEST_SYNC_BIZ = "test_sandbox_sync_biz"
client = TestClient(app)

@pytest.fixture(scope="module", autouse=True)
def init_data():
    app.dependency_overrides[get_current_business_id] = lambda: TEST_SYNC_BIZ
    FirestoreDB._mock_mode = True
    FirestoreDB._local_store.clear()
    seed_demo_data(TEST_SYNC_BIZ, reset=True)
    yield
    FirestoreDB.clear_business_data(TEST_SYNC_BIZ)
    FirestoreDB._mock_mode = False
    app.dependency_overrides.pop(get_current_business_id, None)

def test_sync_push_and_idempotency():
    op_id = "op-uuid-12345"
    payload = {
        "customer_name": "Offline Customer",
        "deadline": "2026-12-01T12:00:00Z",
        "customization": "Vanilla Cake 2lb",
        "delivery_method": "Pickup",
        "advance_payment": 500.0,
        "items": [
            {
                "product_id": 1,
                "quantity": 1.0,
                "unit_price": 3000.0,
                "estimated_unit_cost": 1500.0
            }
        ]
    }

    # 1. First Push
    req = {
        "operations": [
            {
                "operation_id": op_id,
                "entity_id": "draft-client-id-1",
                "entity_type": "order",
                "operation_type": "CREATE",
                "payload": payload
            }
        ]
    }
    resp = client.post("/sync/push", json=req)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    assert data["synced_count"] == 1
    assert data["results"][0]["status"] == "synced"
    server_id = data["results"][0]["server_id"]

    # 2. Second Push with same operation_id (Idempotency test)
    resp2 = client.post("/sync/push", json=req)
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["synced_count"] == 1
    assert data2["results"][0]["status"] == "duplicate"
    assert data2["results"][0]["server_id"] == server_id

def test_sync_pull():
    resp = client.get("/sync/pull")
    assert resp.status_code == 200
    data = resp.json()
    assert "orders" in data
    assert "products" in data
    assert "customers" in data
    assert "inventory" in data
    assert "profile" in data
    assert len(data["orders"]) >= 5
