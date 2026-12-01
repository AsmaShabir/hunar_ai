import datetime
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from app.firebase import get_current_business_id
from app.timeutil import parse_aware
from app.firestore_db import FirestoreDB, utcnow_iso
from app.services.business_service import BusinessService

router = APIRouter(prefix="/sync", tags=["Synchronization"])

class SyncOperationItem(BaseModel):
    operation_id: str
    entity_id: str
    entity_type: str  # "order", "payment", "customer", "inventory"
    operation_type: str  # "CREATE", "UPDATE", "DELETE"
    payload: Dict[str, Any]
    created_at: Optional[str] = None

class SyncPushRequest(BaseModel):
    operations: List[SyncOperationItem]

class SyncPushResponseItem(BaseModel):
    operation_id: str
    entity_id: str
    status: str  # "synced", "failed", "duplicate"
    server_id: Optional[str] = None
    record: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

class SyncPushResponse(BaseModel):
    status: str
    synced_count: int
    results: List[SyncPushResponseItem]

@router.post("/push", response_model=SyncPushResponse)
def push_sync_operations(
    req: SyncPushRequest,
    business_id: str = Depends(get_current_business_id)
):
    results: List[SyncPushResponseItem] = []
    synced_count = 0

    for op in req.operations:
        # Check idempotency
        existing_op = FirestoreDB.get_document(business_id, "sync_operations", op.operation_id)
        if existing_op and existing_op.get("status") == "synced":
            results.append(SyncPushResponseItem(
                operation_id=op.operation_id,
                entity_id=op.entity_id,
                status="duplicate",
                server_id=existing_op.get("server_id"),
                record=existing_op.get("record")
            ))
            synced_count += 1
            continue

        try:
            payload = op.payload
            entity_type = op.entity_type.lower()
            record_res = None
            server_id = op.entity_id

            if entity_type == "order":
                deadline_str = payload.get("deadline")
                deadline_dt = (parse_aware(deadline_str) if deadline_str else None) or datetime.datetime.now(datetime.timezone.utc)
                # Offline orders carry the customer's name; reuse/create the real customer record
                cust_id = payload.get("customer_id") or BusinessService.find_or_create_customer(
                    business_id, payload.get("customer_name"), payload.get("customer_phone")
                )
                record_res = BusinessService.create_order(
                    business_id=business_id,
                    customer_id=cust_id,
                    deadline=deadline_dt,
                    items=payload.get("items", []),
                    customization=payload.get("customization"),
                    delivery_method=payload.get("delivery_method", "Pickup"),
                    notes=payload.get("notes"),
                    advance_payment=float(payload.get("advance_payment", 0.0)),
                    client_id=op.entity_id
                )
                server_id = str(record_res["id"])

            elif entity_type == "payment":
                record_res = BusinessService.record_payment(
                    business_id=business_id,
                    order_id=BusinessService.resolve_order_id(business_id, payload.get("order_id")),
                    amount=float(payload.get("amount", 0.0)),
                    method=payload.get("method", "Cash"),
                    reference=payload.get("reference"),
                    notes=payload.get("notes")
                )
                server_id = str(record_res["id"])

            elif entity_type == "customer":
                server_id = op.entity_id
                record_res = {
                    "id": server_id,
                    "name": payload.get("name", "New Customer"),
                    "phone_optional": payload.get("phone_optional"),
                    "notes": payload.get("notes"),
                    "created_at": utcnow_iso()
                }
                FirestoreDB.save_document(business_id, "customers", server_id, record_res)

            else:
                # Generic document sync
                server_id = op.entity_id
                record_res = FirestoreDB.save_document(business_id, op.entity_type, server_id, payload)

            # Record sync operation for idempotency
            FirestoreDB.save_document(business_id, "sync_operations", op.operation_id, {
                "operation_id": op.operation_id,
                "entity_id": op.entity_id,
                "server_id": server_id,
                "status": "synced",
                "record": record_res,
                "synced_at": utcnow_iso()
            })

            results.append(SyncPushResponseItem(
                operation_id=op.operation_id,
                entity_id=op.entity_id,
                status="synced",
                server_id=server_id,
                record=record_res
            ))
            synced_count += 1

        except Exception as e:
            results.append(SyncPushResponseItem(
                operation_id=op.operation_id,
                entity_id=op.entity_id,
                status="failed",
                error=str(e)
            ))

    return SyncPushResponse(
        status="success",
        synced_count=synced_count,
        results=results
    )

@router.get("/pull")
def pull_sync_data(
    since: Optional[str] = None,
    business_id: str = Depends(get_current_business_id)
):
    orders = FirestoreDB.list_documents(business_id, "orders")
    customers = FirestoreDB.list_documents(business_id, "customers")
    products = FirestoreDB.list_documents(business_id, "products")
    inventory = FirestoreDB.list_documents(business_id, "inventory")
    profile = FirestoreDB.get_business_profile(business_id)

    return {
        "profile": profile,
        "orders": orders,
        "customers": customers,
        "products": products,
        "inventory": inventory,
        "server_timestamp": utcnow_iso()
    }
