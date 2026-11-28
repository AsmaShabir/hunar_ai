from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import InventoryItem, StockMovement, ShoppingList, ShoppingListItem, utcnow
from app.schemas import (
    InventoryItemResponse, InventoryItemCreate, InventoryItemUpdate,
    StockAdjustmentCreate, ShoppingListResponse
)
from app.services.business_service import BusinessService

router = APIRouter(tags=["Inventory"])

def _build_item_response(i: InventoryItem) -> InventoryItemResponse:
    unres = max(0.0, i.quantity - i.reserved_quantity)
    return InventoryItemResponse(
        id=i.id,
        name=i.name,
        unit=i.unit,
        quantity=i.quantity,
        reserved_quantity=i.reserved_quantity,
        cost_per_unit=i.cost_per_unit,
        low_stock_threshold=i.low_stock_threshold,
        available_unreserved=unres,
        is_low_stock=(unres <= i.low_stock_threshold),
        updated_at=i.updated_at
    )

@router.get("/inventory", response_model=List[InventoryItemResponse])
def get_inventory(search: Optional[str] = None, low_stock_only: bool = False, db: Session = Depends(get_db)):
    query = db.query(InventoryItem)
    if search:
        query = query.filter(InventoryItem.name.ilike(f"%{search}%"))
    items = query.all()
    if low_stock_only:
        items = [i for i in items if (i.quantity - i.reserved_quantity) <= i.low_stock_threshold]
    return [_build_item_response(i) for i in items]

@router.post("/inventory", response_model=InventoryItemResponse)
def create_inventory_item(req: InventoryItemCreate, db: Session = Depends(get_db)):
    item = InventoryItem(**req.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return _build_item_response(item)

@router.patch("/inventory/{item_id}", response_model=InventoryItemResponse)
def update_inventory_item(item_id: int, req: InventoryItemUpdate, db: Session = Depends(get_db)):
    item = db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    for k, v in req.model_dump(exclude_unset=True).items():
        setattr(item, k, v)
    db.commit()
    db.refresh(item)
    return _build_item_response(item)

@router.post("/inventory/adjustments", response_model=InventoryItemResponse)
def record_stock_adjustment(req: StockAdjustmentCreate, db: Session = Depends(get_db)):
    item = db.query(InventoryItem).filter(InventoryItem.id == req.inventory_item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    if req.movement_type == "PURCHASE":
        item.quantity += req.quantity
    elif req.movement_type == "CONSUMPTION":
        item.quantity = max(0.0, item.quantity - req.quantity)
    elif req.movement_type == "ADJUSTMENT":
        item.quantity = max(0.0, req.quantity)

    db.add(StockMovement(
        inventory_item_id=item.id,
        movement_type=req.movement_type,
        quantity=req.quantity,
        reference=req.reference or "Manual Adjustment",
        created_at=utcnow()
    ))
    db.commit()
    db.refresh(item)
    return _build_item_response(item)

@router.get("/shopping-lists", response_model=List[ShoppingListResponse])
@router.get("/inventory/shopping-lists", response_model=List[ShoppingListResponse])
def get_shopping_lists(db: Session = Depends(get_db)):
    lists = db.query(ShoppingList).order_by(ShoppingList.created_at.desc()).all()
    return lists

@router.post("/shopping-lists", response_model=ShoppingListResponse)
@router.post("/inventory/shopping-lists", response_model=ShoppingListResponse)
def generate_shopping_list(db: Session = Depends(get_db)):
    return BusinessService.generate_smart_shopping_list(db)
