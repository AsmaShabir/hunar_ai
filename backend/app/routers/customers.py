from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Customer, Order, Payment
from app.schemas import CustomerResponse, CustomerCreate, CustomerUpdate

router = APIRouter(prefix="/customers", tags=["Customers"])

def _build_customer_response(c: Customer) -> CustomerResponse:
    orders = c.orders or []
    total_spent = sum(o.total_amount for o in orders if o.status != "Cancelled")
    total_paid = 0.0
    for o in orders:
        if o.status != "Cancelled":
            total_paid += sum(p.amount for p in o.payments if not p.reversal_reference)
    balance = max(0.0, total_spent - total_paid)

    return CustomerResponse(
        id=c.id,
        name=c.name,
        phone_optional=c.phone_optional,
        notes=c.notes,
        total_orders=len(orders),
        total_spent=total_spent,
        outstanding_balance=balance,
        created_at=c.created_at
    )

@router.get("", response_model=List[CustomerResponse])
def get_customers(search: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(Customer)
    if search:
        s = f"%{search}%"
        query = query.filter((Customer.name.ilike(s)) | (Customer.phone_optional.ilike(s)))
    customers = query.order_by(Customer.name.asc()).all()
    return [_build_customer_response(c) for c in customers]

@router.post("", response_model=CustomerResponse)
def create_customer(req: CustomerCreate, db: Session = Depends(get_db)):
    c = Customer(name=req.name, phone_optional=req.phone_optional, notes=req.notes)
    db.add(c)
    db.commit()
    db.refresh(c)
    return _build_customer_response(c)

@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(customer_id: int, db: Session = Depends(get_db)):
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    return _build_customer_response(c)

@router.patch("/{customer_id}", response_model=CustomerResponse)
def update_customer(customer_id: int, req: CustomerUpdate, db: Session = Depends(get_db)):
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    for k, v in req.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    db.refresh(c)
    return _build_customer_response(c)
