from typing import List, Optional, Any
from fastapi import APIRouter, Depends, HTTPException
from app.firebase import get_current_business_id
from app.ids import numeric_id
from app.firestore_db import FirestoreDB, utcnow_iso
from app.schemas import ProductResponse, ProductCreate

router = APIRouter(prefix="/products", tags=["Products"])

def _format_product(p: dict) -> dict:
    raw_id = p.get("id", 1)
    num_id = numeric_id(raw_id)
    return {
        "id": num_id,
        "name": p.get("name", "Product"),
        "description": p.get("description"),
        "category": p.get("category", "General"),
        "image_path": p.get("image_path"),
        "selling_price": float(p.get("selling_price", 0.0)),
        "estimated_cost": float(p.get("estimated_cost", 0.0)),
        "production_minutes": int(p.get("production_minutes", 120)),
        "materials": p.get("materials", []),
        "created_at": p.get("created_at", utcnow_iso())
    }

@router.get("", response_model=List[ProductResponse])
def get_products(
    category: Optional[str] = None,
    search: Optional[str] = None,
    business_id: str = Depends(get_current_business_id)
):
    products = FirestoreDB.list_documents(business_id, "products")
    results = []
    for p in products:
        if category and category != "All" and p.get("category") != category:
            continue
        if search and search.lower() not in p.get("name", "").lower():
            continue
        results.append(_format_product(p))
    results.sort(key=lambda x: str(x.get("name", "")))
    return results

@router.post("", response_model=ProductResponse)
def create_product(
    req: ProductCreate,
    business_id: str = Depends(get_current_business_id)
):
    existing = FirestoreDB.list_documents(business_id, "products")
    if any(str(p.get("name", "")).strip().lower() == req.name.strip().lower() for p in existing):
        raise HTTPException(status_code=400, detail=f"A product named '{req.name}' already exists.")
    new_id = len(existing) + 1

    materials_data = []
    for m in req.materials or []:
        materials_data.append({
            "id": len(materials_data) + 1,
            "inventory_item_id": m.inventory_item_id,
            "required_quantity": m.required_quantity,
            "unit": m.unit
        })

    p_data = {
        "id": new_id,
        "name": req.name,
        "description": req.description,
        "category": req.category or "General",
        "image_path": req.image_path,
        "selling_price": req.selling_price,
        "estimated_cost": req.estimated_cost,
        "production_minutes": req.production_minutes or 120,
        "materials": materials_data,
        "created_at": utcnow_iso()
    }
    FirestoreDB.save_document(business_id, "products", str(new_id), p_data)
    return _format_product(p_data)

@router.get("/{product_id}", response_model=ProductResponse)
def get_product(
    product_id: Any,
    business_id: str = Depends(get_current_business_id)
):
    products = FirestoreDB.list_documents(business_id, "products")
    for p in products:
        fmt = _format_product(p)
        if str(fmt["id"]) == str(product_id) or str(p.get("id")) == str(product_id):
            return fmt
    raise HTTPException(status_code=404, detail="Product not found")
