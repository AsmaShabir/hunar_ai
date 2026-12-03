from typing import List, Optional, Any
from fastapi import APIRouter, Depends, HTTPException
from app.firebase import get_current_business_id
from app.ids import numeric_id
from app.firestore_db import FirestoreDB, utcnow_iso
from app.schemas import CustomerResponse, CustomerCreate, CustomerUpdate

router = APIRouter(prefix="/customers", tags=["Customers"])

def _format_customer(c: dict, all_orders: List[dict]) -> dict:
    raw_id = c.get("id", 1)
    num_id = numeric_id(raw_id)

    # Calculate spent & balance across customer's orders
    c_orders = [o for o in all_orders if str(o.get("customer_id")) == str(c.get("id")) or o.get("customer_name") == c.get("name")]
    total_spent = sum(float(o.get("total_amount", 0.0)) for o in c_orders if o.get("status") != "Cancelled")
    total_paid = sum(float(o.get("paid_amount", 0.0)) for o in c_orders if o.get("status") != "Cancelled")
    balance = max(0.0, total_spent - total_paid)

    return {
        "id": num_id,
        "name": c.get("name", "Customer"),
        "phone_optional": c.get("phone_optional"),
        "notes": c.get("notes"),
        "total_orders": len(c_orders),
        "total_spent": total_spent,
        "outstanding_balance": balance,
        "created_at": c.get("created_at", utcnow_iso())
    }

@router.get("", response_model=List[CustomerResponse])
def get_customers(
    search: Optional[str] = None,
    business_id: str = Depends(get_current_business_id)
):
    customers = FirestoreDB.list_documents(business_id, "customers")
    orders = FirestoreDB.list_documents(business_id, "orders")

    results = []
    for c in customers:
        if search:
            s_lower = search.lower()
            name_match = s_lower in c.get("name", "").lower()
            phone_match = s_lower in (c.get("phone_optional") or "").lower()
            if not (name_match or phone_match):
                continue
        results.append(_format_customer(c, orders))

    results.sort(key=lambda x: str(x.get("name", "")))
    return results

@router.post("", response_model=CustomerResponse)
def create_customer(
    req: CustomerCreate,
    business_id: str = Depends(get_current_business_id)
):
    existing = FirestoreDB.list_documents(business_id, "customers")
    if any(str(c.get("name", "")).strip().lower() == req.name.strip().lower() for c in existing):
        raise HTTPException(status_code=400, detail=f"A customer named '{req.name}' already exists.")
    new_id = len(existing) + 1
    data = {
        "id": new_id,
        "name": req.name,
        "phone_optional": req.phone_optional,
        "notes": req.notes,
        "created_at": utcnow_iso()
    }
    FirestoreDB.save_document(business_id, "customers", str(new_id), data)
    return _format_customer(data, [])

@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(
    customer_id: Any,
    business_id: str = Depends(get_current_business_id)
):
    customers = FirestoreDB.list_documents(business_id, "customers")
    orders = FirestoreDB.list_documents(business_id, "orders")
    for c in customers:
        fmt = _format_customer(c, orders)
        if str(fmt["id"]) == str(customer_id) or str(c.get("id")) == str(customer_id):
            return fmt
    raise HTTPException(status_code=404, detail="Customer not found")

@router.patch("/{customer_id}", response_model=CustomerResponse)
def update_customer(
    customer_id: Any,
    req: CustomerUpdate,
    business_id: str = Depends(get_current_business_id)
):
    customers = FirestoreDB.list_documents(business_id, "customers")
    orders = FirestoreDB.list_documents(business_id, "orders")
    target = None
    target_id = None
    for c in customers:
        fmt = _format_customer(c, orders)
        if str(fmt["id"]) == str(customer_id) or str(c.get("id")) == str(customer_id):
            target = c
            target_id = c.get("id")
            break

    if not target:
        raise HTTPException(status_code=404, detail="Customer not found")

    for k, v in req.model_dump(exclude_unset=True).items():
        target[k] = v

    FirestoreDB.save_document(business_id, "customers", str(target_id), target)
    return _format_customer(target, orders)
