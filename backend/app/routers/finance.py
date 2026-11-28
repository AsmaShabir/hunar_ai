from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Payment, Expense, Order
from app.schemas import (
    FinanceSummaryResponse, PricingCalculationRequest, PricingCalculationResponse,
    PaymentResponse, PaymentCreate, ExpenseResponse, ExpenseCreate
)
from app.services.business_service import BusinessService

router = APIRouter(prefix="/finance", tags=["Finance"])

@router.get("/summary", response_model=FinanceSummaryResponse)
def get_finance_summary(db: Session = Depends(get_db)):
    dash = BusinessService.get_dashboard_summary(db)
    all_expenses = db.query(Expense).all()
    exp_by_cat = {}
    for e in all_expenses:
        exp_by_cat[e.category] = exp_by_cat.get(e.category, 0.0) + e.amount

    return FinanceSummaryResponse(
        total_sales=dash["monthly_revenue"],
        cash_received=dash["monthly_revenue"] - dash["unpaid_amount"],
        outstanding_balance=dash["unpaid_amount"],
        total_expenses=sum(e.amount for e in all_expenses),
        estimated_gross_profit=dash["monthly_profit"],
        estimated_net_profit=max(0.0, dash["monthly_profit"] - sum(e.amount for e in all_expenses)),
        weekly_sales=dash["weekly_sales"],
        expense_by_category=exp_by_cat,
        unpaid_orders_count=dash["pending_orders_count"]
    )

@router.post("/calculate-price", response_model=PricingCalculationResponse)
def calculate_price(req: PricingCalculationRequest):
    return BusinessService.calculate_selling_price(req)

@router.get("/payments", response_model=List[PaymentResponse])
def get_payments(db: Session = Depends(get_db)):
    return db.query(Payment).order_by(Payment.payment_date.desc()).all()

@router.post("/payments", response_model=PaymentResponse)
def record_payment(req: PaymentCreate, db: Session = Depends(get_db)):
    try:
        payment = BusinessService.record_payment(
            db=db,
            order_id=req.order_id,
            amount=req.amount,
            method=req.method,
            reference=req.reference,
            notes=req.notes,
            payment_date=req.payment_date
        )
        return payment
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/expenses", response_model=List[ExpenseResponse])
def get_expenses(db: Session = Depends(get_db)):
    return db.query(Expense).order_by(Expense.expense_date.desc()).all()

@router.post("/expenses", response_model=ExpenseResponse)
def record_expense(req: ExpenseCreate, db: Session = Depends(get_db)):
    exp = Expense(
        title=req.title,
        category=req.category,
        amount=req.amount,
        expense_date=req.expense_date or BusinessService.utcnow(),
        linked_order_id=req.linked_order_id,
        accounting_type=req.accounting_type,
        notes=req.notes
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return exp
