from typing import List, Optional, Any
from fastapi import APIRouter, Depends, HTTPException
from app.firebase import get_current_business_id
from app.firestore_db import FirestoreDB, utcnow_iso
from app.schemas import (
    FinanceSummaryResponse, PricingCalculationRequest, PricingCalculationResponse,
    PaymentResponse, PaymentCreate, ExpenseResponse, ExpenseCreate
)
from app.services.business_service import BusinessService

router = APIRouter(prefix="/finance", tags=["Finance"])

def _format_payment(p: dict) -> dict:
    raw_id = p.get("id", 1)
    num_id = raw_id if isinstance(raw_id, int) else (int(raw_id) if str(raw_id).isdigit() else abs(hash(str(raw_id))) % 1000000)
    raw_ord = p.get("order_id", 1)
    num_ord = raw_ord if isinstance(raw_ord, int) else (int(raw_ord) if str(raw_ord).isdigit() else abs(hash(str(raw_ord))) % 1000000)
    return {
        "id": num_id,
        "order_id": num_ord,
        "amount": float(p.get("amount", 0.0)),
        "method": p.get("method", "Cash"),
        "reference": p.get("reference"),
        "payment_date": p.get("payment_date", utcnow_iso()),
        "notes": p.get("notes"),
        "reversal_reference": p.get("reversal_reference")
    }

def _format_expense(e: dict) -> dict:
    raw_id = e.get("id", 1)
    num_id = raw_id if isinstance(raw_id, int) else (int(raw_id) if str(raw_id).isdigit() else abs(hash(str(raw_id))) % 1000000)
    return {
        "id": num_id,
        "title": e.get("title", "Expense"),
        "category": e.get("category", "General"),
        "amount": float(e.get("amount", 0.0)),
        "expense_date": e.get("expense_date", utcnow_iso()),
        "linked_order_id": e.get("linked_order_id"),
        "accounting_type": e.get("accounting_type", "Operational"),
        "notes": e.get("notes"),
        "created_at": e.get("created_at", utcnow_iso())
    }

@router.get("/summary", response_model=FinanceSummaryResponse)
def get_finance_summary(business_id: str = Depends(get_current_business_id)):
    dash = BusinessService.get_dashboard_summary(business_id)
    all_expenses = FirestoreDB.list_documents(business_id, "expenses")
    exp_by_cat = {}
    for e in all_expenses:
        cat = e.get("category", "General")
        exp_by_cat[cat] = exp_by_cat.get(cat, 0.0) + float(e.get("amount", 0.0))

    total_exp = sum(float(e.get("amount", 0.0)) for e in all_expenses)

    return FinanceSummaryResponse(
        total_sales=dash["monthly_revenue"],
        cash_received=dash["cash_received"],
        outstanding_balance=dash["unpaid_amount"],
        total_expenses=total_exp,
        estimated_gross_profit=dash["monthly_profit"],
        estimated_net_profit=max(0.0, dash["monthly_profit"] - total_exp),
        weekly_sales=dash["weekly_sales"],
        expense_by_category=exp_by_cat,
        unpaid_orders_count=dash["pending_orders_count"]
    )

@router.post("/calculate-price", response_model=PricingCalculationResponse)
def calculate_price(req: PricingCalculationRequest):
    return BusinessService.calculate_selling_price(req)

@router.get("/payments", response_model=List[PaymentResponse])
def get_payments(business_id: str = Depends(get_current_business_id)):
    payments = FirestoreDB.list_documents(business_id, "payments")
    formatted = [_format_payment(p) for p in payments]
    formatted.sort(key=lambda x: str(x.get("payment_date", "")), reverse=True)
    return formatted

@router.post("/payments", response_model=PaymentResponse)
def record_payment(
    req: PaymentCreate,
    business_id: str = Depends(get_current_business_id)
):
    try:
        p = BusinessService.record_payment(
            business_id=business_id,
            order_id=req.order_id,
            amount=req.amount,
            method=req.method or "Cash",
            reference=req.reference,
            notes=req.notes,
            payment_date=req.payment_date
        )
        return _format_payment(p)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/expenses", response_model=List[ExpenseResponse])
def get_expenses(business_id: str = Depends(get_current_business_id)):
    expenses = FirestoreDB.list_documents(business_id, "expenses")
    formatted = [_format_expense(e) for e in expenses]
    formatted.sort(key=lambda x: str(x.get("expense_date", "")), reverse=True)
    return formatted

@router.post("/expenses", response_model=ExpenseResponse)
def record_expense(
    req: ExpenseCreate,
    business_id: str = Depends(get_current_business_id)
):
    existing = FirestoreDB.list_documents(business_id, "expenses")
    new_id = len(existing) + 1
    exp_data = {
        "id": new_id,
        "title": req.title,
        "category": req.category,
        "amount": req.amount,
        "expense_date": req.expense_date.isoformat() if req.expense_date else utcnow_iso(),
        "linked_order_id": req.linked_order_id,
        "accounting_type": req.accounting_type or "Operational",
        "notes": req.notes
    }
    FirestoreDB.save_document(business_id, "expenses", str(new_id), exp_data)
    return _format_expense(exp_data)
