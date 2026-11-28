from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Product, ProductMaterial
from app.schemas import ProductResponse, ProductCreate

router = APIRouter(prefix="/products", tags=["Products"])

@router.get("", response_model=List[ProductResponse])
def get_products(category: Optional[str] = None, search: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(Product)
    if category and category != "All":
        query = query.filter(Product.category == category)
    if search:
        query = query.filter(Product.name.ilike(f"%{search}%"))
    return query.all()

@router.post("", response_model=ProductResponse)
def create_product(req: ProductCreate, db: Session = Depends(get_db)):
    p = Product(
        name=req.name,
        description=req.description,
        category=req.category,
        image_path=req.image_path,
        selling_price=req.selling_price,
        estimated_cost=req.estimated_cost,
        production_minutes=req.production_minutes
    )
    db.add(p)
    db.flush()

    for mat in req.materials or []:
        db.add(ProductMaterial(
            product_id=p.id,
            inventory_item_id=mat.inventory_item_id,
            required_quantity=mat.required_quantity,
            unit=mat.unit
        ))

    db.commit()
    db.refresh(p)
    return p

@router.get("/{product_id}", response_model=ProductResponse)
def get_product(product_id: int, db: Session = Depends(get_db)):
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Product not found")
    return p
