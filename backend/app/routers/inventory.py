from typing import List, Optional, Any
from fastapi import APIRouter, Depends, HTTPException
from app.firebase import get_current_business_id
from app.firestore_db import FirestoreDB, utcnow_iso
from app.schemas import (
    InventoryItemResponse, InventoryItemCreate, InventoryItemUpdate,
    StockAdjustmentCreate, ShoppingListResponse
)
from app.services.business_service import BusinessService

router = APIRouter(tags=["Inventory"])

def _format_item(i: dict) -> dict:
    raw_id = i.get("id", 1)
    num_id = raw_id if isinstance(raw_id, int) else (int(raw_id) if str(raw_id).isdigit() else abs(hash(str(raw_id))) % 1000000)
    qty = float(i.get("quantity", 0.0))
    res = float(i.get("reserved_quantity", 0.0))
    avail = max(0.0, qty - res)
    thresh = float(i.get("low_stock_threshold", 5.0))

    return {
        "id": num_id,
        "name": i.get("name", "Item"),
        "unit": i.get("unit", "units"),
        "quantity": qty,
        "reserved_quantity": res,
        "cost_per_unit": float(i.get("cost_per_unit", 0.0)),
        "low_stock_threshold": thresh,
        "available_unreserved": avail,
        "is_low_stock": (avail <= thresh),
        "updated_at": i.get("updated_at", utcnow_iso())
    }

@router.get("/inventory", response_model=List[InventoryItemResponse])
def get_inventory(
    search: Optional[str] = None,
    low_stock_only: bool = False,
    business_id: str = Depends(get_current_business_id)
):
    items = FirestoreDB.list_documents(business_id, "inventory")
    results = []
    for it in items:
        if search and search.lower() not in it.get("name", "").lower():
            continue
        fmt = _format_item(it)
        if low_stock_only and not fmt["is_low_stock"]:
            continue
        results.append(fmt)
    results.sort(key=lambda x: str(x.get("name", "")))
    return results

@router.post("/inventory", response_model=InventoryItemResponse)
def create_inventory_item(
    req: InventoryItemCreate,
    business_id: str = Depends(get_current_business_id)
):
    existing = FirestoreDB.list_documents(business_id, "inventory")
    new_id = len(existing) + 1
    data = req.model_dump()
    data["id"] = new_id
    data["reserved_quantity"] = 0.0
    data["updated_at"] = utcnow_iso()
    FirestoreDB.save_document(business_id, "inventory", str(new_id), data)
    return _format_item(data)

@router.patch("/inventory/{item_id}", response_model=InventoryItemResponse)
def update_inventory_item(
    item_id: Any,
    req: InventoryItemUpdate,
    business_id: str = Depends(get_current_business_id)
):
    items = FirestoreDB.list_documents(business_id, "inventory")
    target = None
    target_id = None
    for it in items:
        fmt = _format_item(it)
        if str(fmt["id"]) == str(item_id) or str(it.get("id")) == str(item_id):
            target = it
            target_id = it.get("id")
            break

    if not target:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    for k, v in req.model_dump(exclude_unset=True).items():
        target[k] = v
    target["updated_at"] = utcnow_iso()
    FirestoreDB.save_document(business_id, "inventory", str(target_id), target)
    return _format_item(target)

@router.post("/inventory/adjustments", response_model=InventoryItemResponse)
def record_stock_adjustment(
    req: StockAdjustmentCreate,
    business_id: str = Depends(get_current_business_id)
):
    items = FirestoreDB.list_documents(business_id, "inventory")
    target = None
    target_id = None
    for it in items:
        fmt = _format_item(it)
        if str(fmt["id"]) == str(req.inventory_item_id) or str(it.get("id")) == str(req.inventory_item_id):
            target = it
            target_id = it.get("id")
            break

    if not target:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    curr_qty = float(target.get("quantity", 0.0))
    if req.movement_type == "PURCHASE":
        target["quantity"] = curr_qty + req.quantity
    elif req.movement_type == "CONSUMPTION":
        target["quantity"] = max(0.0, curr_qty - req.quantity)
    elif req.movement_type == "ADJUSTMENT":
        target["quantity"] = max(0.0, req.quantity)

    target["updated_at"] = utcnow_iso()
    FirestoreDB.save_document(business_id, "inventory", str(target_id), target)
    return _format_item(target)

@router.get("/shopping-lists", response_model=List[ShoppingListResponse])
@router.get("/inventory/shopping-lists", response_model=List[ShoppingListResponse])
def get_shopping_lists(business_id: str = Depends(get_current_business_id)):
    lists = FirestoreDB.list_documents(business_id, "shopping_lists")
    formatted = []
    for l in lists:
        raw_id = l.get("id", 1)
        num_id = raw_id if isinstance(raw_id, int) else (int(raw_id) if str(raw_id).isdigit() else abs(hash(str(raw_id))) % 1000000)
        formatted.append({
            "id": num_id,
            "title": l.get("title", "Shopping List"),
            "status": l.get("status", "Pending"),
            "items": l.get("items", []),
            "created_at": l.get("created_at", utcnow_iso())
        })
    formatted.sort(key=lambda x: str(x.get("created_at", "")), reverse=True)
    return formatted

@router.post("/shopping-lists", response_model=ShoppingListResponse)
@router.post("/inventory/shopping-lists", response_model=ShoppingListResponse)
def generate_shopping_list(business_id: str = Depends(get_current_business_id)):
    res = BusinessService.generate_smart_shopping_list(business_id)
    raw_id = res.get("id", 1)
    num_id = raw_id if isinstance(raw_id, int) else (int(raw_id) if str(raw_id).isdigit() else abs(hash(str(raw_id))) % 1000000)
    raw_title = res.get("title") or res.get("name") or "Shopping List"
    return {
        "id": num_id,
        "name": raw_title,
        "title": raw_title,
        "status": "Pending",
        "items": res.get("items", []),
        "created_at": res.get("created_at", utcnow_iso())
    }
