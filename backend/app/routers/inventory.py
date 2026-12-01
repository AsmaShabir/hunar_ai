import zlib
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

    if req.movement_type not in ("PURCHASE", "CONSUMPTION", "ADJUSTMENT"):
        raise HTTPException(status_code=400, detail="Movement type must be PURCHASE, CONSUMPTION or ADJUSTMENT.")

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

def _numeric_id(raw_id: Any) -> int:
    if isinstance(raw_id, int):
        return raw_id
    if str(raw_id).isdigit():
        return int(raw_id)
    # Stable across processes (built-in hash() is randomised per process)
    return zlib.crc32(str(raw_id).encode("utf-8")) % 1000000


def _format_shopping_list(l: dict) -> dict:
    title = l.get("title") or l.get("name") or "Shopping List"
    return {
        "id": _numeric_id(l.get("id", 1)),
        "name": title,
        "title": title,
        "status": l.get("status", "Pending"),
        "items": [{**i, "is_manual": bool(i.get("is_manual"))} for i in l.get("items", [])],
        "created_at": l.get("created_at", utcnow_iso())
    }


@router.get("/shopping-lists", response_model=List[ShoppingListResponse])
@router.get("/inventory/shopping-lists", response_model=List[ShoppingListResponse])
def get_shopping_lists(business_id: str = Depends(get_current_business_id)):
    lists = FirestoreDB.list_documents(business_id, "shopping_lists")
    formatted = [_format_shopping_list(l) for l in lists]
    formatted.sort(key=lambda x: str(x.get("created_at", "")), reverse=True)
    return formatted

@router.post("/shopping-lists", response_model=ShoppingListResponse)
@router.post("/inventory/shopping-lists", response_model=ShoppingListResponse)
def generate_shopping_list(business_id: str = Depends(get_current_business_id)):
    return _format_shopping_list(BusinessService.generate_smart_shopping_list(business_id))

@router.post("/shopping-lists/items")
@router.post("/inventory/shopping-lists/items")
def add_manual_shopping_item(
    item_data: dict,
    business_id: str = Depends(get_current_business_id)
):
    """Add an item by hand. Manual items survive list refreshes until they are removed."""
    name = str(item_data.get("material_name") or item_data.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Material name is required.")
    try:
        quantity = float(item_data.get("quantity") or item_data.get("required_quantity") or 1.0)
        cost = float(item_data.get("estimated_cost") or 0.0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Quantity and cost must be numbers.")
    if quantity <= 0:
        raise HTTPException(status_code=400, detail="Quantity must be greater than zero.")

    target = BusinessService.get_latest_shopping_list(business_id) or BusinessService.generate_smart_shopping_list(business_id)
    items = target.get("items", [])
    new_item = {
        "id": max([int(i.get("id", 0)) for i in items] + [0]) + 1,
        "material_name": name,
        "required_quantity": quantity,
        "available_quantity": 0.0,
        "shortage_quantity": quantity,
        "unit": str(item_data.get("unit") or "units"),
        "estimated_cost": cost,
        "is_purchased": False,
        "is_manual": True
    }
    items.append(new_item)
    target["items"] = items
    FirestoreDB.save_document(business_id, "shopping_lists", target.get("id"), target)
    return {"status": "success", "item": new_item, "shopping_list": _format_shopping_list(target)}

@router.delete("/shopping-lists/items/{item_id}")
@router.delete("/inventory/shopping-lists/items/{item_id}")
def remove_manual_shopping_item(
    item_id: int,
    business_id: str = Depends(get_current_business_id)
):
    """Remove an item the owner added by hand (auto-generated items are managed by the app)."""
    target = BusinessService.get_latest_shopping_list(business_id)
    if not target:
        raise HTTPException(status_code=404, detail="No shopping list found.")
    items = target.get("items", [])
    match = next((i for i in items if int(i.get("id", -1)) == item_id), None)
    if not match:
        raise HTTPException(status_code=404, detail="Shopping list item not found.")
    if not match.get("is_manual"):
        raise HTTPException(status_code=400, detail="Only manually added items can be removed.")
    target["items"] = [i for i in items if i is not match]
    FirestoreDB.save_document(business_id, "shopping_lists", target.get("id"), target)
    return {"status": "success", "shopping_list": _format_shopping_list(target)}
