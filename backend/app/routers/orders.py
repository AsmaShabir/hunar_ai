from typing import List, Optional, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from app.firebase import get_current_business_id
from app.ids import numeric_id
from app.firestore_db import FirestoreDB, utcnow_iso
from app.schemas import OrderResponse, OrderCreate, OrderUpdate, OrderStatusUpdate
from app.services.business_service import BusinessService

router = APIRouter(prefix="/orders", tags=["Orders"])

def _format_order(order: dict) -> dict:
    paid = sum(float(p.get("amount", 0.0)) for p in order.get("payments", []) if not p.get("reversal_reference"))
    remaining = max(0.0, float(order.get("total_amount", 0.0)) - paid)
    pay_status = "Paid" if remaining <= 0.01 else ("Partial" if paid > 0 else "Unpaid")

    num_id = numeric_id(order.get("id", 1))

    return {
        "id": num_id,
        "order_number": order.get("order_number", "HN-0001"),
        "customer_id": order.get("customer_id", 1) if isinstance(order.get("customer_id"), int) else 1,
        "customer_name": order.get("customer_name", "Customer"),
        "customer_phone": order.get("customer_phone"),
        "deadline": order.get("deadline", utcnow_iso()),
        "status": order.get("status", "New"),
        "subtotal": float(order.get("subtotal", 0.0)),
        "total_amount": float(order.get("total_amount", 0.0)),
        "cost_estimate": float(order.get("cost_estimate", 0.0)),
        "customization": order.get("customization"),
        "delivery_method": order.get("delivery_method", "Pickup"),
        "notes": order.get("notes"),
        "items": order.get("items", []),
        "payments": order.get("payments", []),
        "tasks": order.get("tasks", []),
        "paid_amount": paid,
        "remaining_balance": remaining,
        "payment_status": pay_status,
        "created_at": order.get("created_at", utcnow_iso()),
        "sync_status": order.get("sync_status", "synced")
    }

@router.get("", response_model=List[OrderResponse])
def get_orders(
    status: Optional[str] = None,
    search: Optional[str] = None,
    business_id: str = Depends(get_current_business_id)
):
    orders = FirestoreDB.list_documents(business_id, "orders")

    filtered = []
    for o in orders:
        if status and status != "All" and o.get("status") != status:
            continue
        if search:
            s_lower = search.lower()
            num_match = s_lower in o.get("order_number", "").lower()
            name_match = s_lower in o.get("customer_name", "").lower()
            if not (num_match or name_match):
                continue
        filtered.append(_format_order(o))

    # Sort by deadline
    filtered.sort(key=lambda x: str(x.get("deadline", "")))
    return filtered

@router.post("", response_model=OrderResponse)
def create_manual_order(
    req: OrderCreate,
    business_id: str = Depends(get_current_business_id)
):
    cust_id = req.customer_id
    if not cust_id:
        # Reuse the customer with this name (or create one) so repeat customers are not duplicated
        cust_id = BusinessService.find_or_create_customer(business_id, req.customer_name, req.customer_phone)

    items_data = [item.model_dump() for item in req.items]
    try:
        order_data = BusinessService.create_order(
            business_id=business_id,
            customer_id=cust_id,
            deadline=req.deadline,
            items=items_data,
            customization=req.customization,
            delivery_method=req.delivery_method or "Pickup",
            notes=req.notes,
            advance_payment=req.advance_payment or 0.0
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _format_order(order_data)

@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: Any,
    business_id: str = Depends(get_current_business_id)
):
    # Search by id or numeric hash
    orders = FirestoreDB.list_documents(business_id, "orders")
    for o in orders:
        fmt = _format_order(o)
        if str(fmt["id"]) == str(order_id) or str(o.get("id")) == str(order_id):
            return fmt

    raise HTTPException(status_code=404, detail="Order not found")

@router.patch("/{order_id}", response_model=OrderResponse)
def update_order(
    order_id: Any,
    req: OrderUpdate,
    business_id: str = Depends(get_current_business_id)
):
    orders = FirestoreDB.list_documents(business_id, "orders")
    target_order = None
    target_doc_id = None
    for o in orders:
        fmt = _format_order(o)
        if str(fmt["id"]) == str(order_id) or str(o.get("id")) == str(order_id):
            target_order = o
            target_doc_id = o.get("id")
            break

    if not target_order:
        raise HTTPException(status_code=404, detail="Order not found")

    changes = req.model_dump(exclude_unset=True)
    new_status = changes.pop("status", None)
    if new_status:
        try:
            BusinessService.update_order_status(business_id, target_doc_id, new_status)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        # the status change already saved the order; reload so the other edits do not overwrite it
        target_order = FirestoreDB.get_document(business_id, "orders", target_doc_id) or target_order
    for k, v in changes.items():
        target_order[k] = v

    FirestoreDB.save_document(business_id, "orders", target_doc_id, target_order)
    return _format_order(target_order)

@router.post("/{order_id}/status", response_model=OrderResponse)
def change_order_status(
    order_id: Any,
    req: OrderStatusUpdate,
    business_id: str = Depends(get_current_business_id)
):
    orders = FirestoreDB.list_documents(business_id, "orders")
    target_doc_id = None
    for o in orders:
        fmt = _format_order(o)
        if str(fmt["id"]) == str(order_id) or str(o.get("id")) == str(order_id):
            target_doc_id = o.get("id")
            break

    if not target_doc_id:
        raise HTTPException(status_code=404, detail="Order not found")

    try:
        updated = BusinessService.update_order_status(business_id, target_doc_id, req.status)
        return _format_order(updated)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
