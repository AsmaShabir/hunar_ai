from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Order, Customer, Payment
from app.schemas import OrderResponse, OrderCreate, OrderUpdate, OrderStatusUpdate
from app.services.business_service import BusinessService

router = APIRouter(prefix="/orders", tags=["Orders"])

def _build_order_response(order: Order) -> OrderResponse:
    paid = sum(p.amount for p in order.payments if not p.reversal_reference)
    remaining = max(0.0, order.total_amount - paid)
    pay_status = "Paid" if remaining <= 0.01 else ("Partially Paid" if paid > 0 else "Unpaid")

    return OrderResponse(
        id=order.id,
        order_number=order.order_number,
        customer_id=order.customer_id,
        customer_name=order.customer.name if order.customer else "Unknown",
        customer_phone=order.customer.phone_optional if order.customer else None,
        deadline=order.deadline,
        status=order.status,
        subtotal=order.subtotal,
        total_amount=order.total_amount,
        cost_estimate=order.cost_estimate,
        customization=order.customization,
        delivery_method=order.delivery_method,
        notes=order.notes,
        items=[
            {
                "id": it.id,
                "product_id": it.product_id,
                "product_name": it.product.name if it.product else "Custom Item",
                "quantity": it.quantity,
                "unit_price": it.unit_price,
                "estimated_unit_cost": it.estimated_unit_cost,
                "notes": it.notes
            } for it in order.items
        ],
        payments=[
            {
                "id": p.id,
                "order_id": p.order_id,
                "amount": p.amount,
                "method": p.method,
                "reference": p.reference,
                "payment_date": p.payment_date,
                "notes": p.notes,
                "reversal_reference": p.reversal_reference
            } for p in order.payments
        ],
        tasks=[
            {
                "id": t.id,
                "order_id": t.order_id,
                "title": t.title,
                "duration_minutes": t.duration_minutes,
                "scheduled_start": t.scheduled_start,
                "scheduled_end": t.scheduled_end,
                "status": t.status
            } for t in order.tasks
        ],
        paid_amount=paid,
        remaining_balance=remaining,
        payment_status=pay_status,
        created_at=order.created_at
    )

@router.get("", response_model=List[OrderResponse])
def get_orders(
    status: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(Order)
    if status and status != "All":
        query = query.filter(Order.status == status)
    if search:
        s = f"%{search}%"
        query = query.join(Customer).filter((Order.order_number.ilike(s)) | (Customer.name.ilike(s)))
    orders = query.order_by(Order.deadline.asc()).all()
    return [_build_order_response(o) for o in orders]

@router.post("", response_model=OrderResponse)
def create_manual_order(req: OrderCreate, db: Session = Depends(get_db)):
    cust_id = req.customer_id
    if not cust_id:
        cust = Customer(name=req.customer_name or "Walk-in Customer", phone_optional=req.customer_phone)
        db.add(cust)
        db.flush()
        cust_id = cust.id

    items_data = [item.model_dump() for item in req.items]
    order = BusinessService.create_order(
        db=db,
        customer_id=cust_id,
        deadline=req.deadline,
        items=items_data,
        customization=req.customization,
        delivery_method=req.delivery_method,
        notes=req.notes,
        advance_payment=req.advance_payment or 0.0
    )
    return _build_order_response(order)

@router.get("/{order_id}", response_model=OrderResponse)
def get_order(order_id: int, db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return _build_order_response(order)

@router.patch("/{order_id}", response_model=OrderResponse)
def update_order(order_id: int, req: OrderUpdate, db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    for k, v in req.model_dump(exclude_unset=True).items():
        if k == "status" and v:
            BusinessService.update_order_status(db, order_id, v)
        else:
            setattr(order, k, v)
    db.commit()
    db.refresh(order)
    return _build_order_response(order)

@router.post("/{order_id}/status", response_model=OrderResponse)
def change_order_status(order_id: int, req: OrderStatusUpdate, db: Session = Depends(get_db)):
    try:
        order = BusinessService.update_order_status(db, order_id, req.status)
        return _build_order_response(order)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
