import json
import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import AgentSession, AgentAction, Order, Customer, Product, utcnow
from app.schemas import (
    AgentChatRequest, AgentChatResponse, AnalyzeOrderRequest,
    AgentActionProposal, OrderResponse
)
from app.agents.coordinator import HunarCoordinatorAgent
from app.services.business_service import BusinessService

router = APIRouter(prefix="/agent", tags=["AI Assistant"])

@router.post("/chat", response_model=AgentChatResponse)
def agent_chat(req: AgentChatRequest, db: Session = Depends(get_db)):
    agent = HunarCoordinatorAgent(db=db, session_id=req.session_id)
    return agent.process_message(message=req.message, image_base64=req.image_base64)

@router.post("/analyze-order", response_model=AgentChatResponse)
def analyze_order(req: AnalyzeOrderRequest, db: Session = Depends(get_db)):
    if not req.message and not req.image_base64:
        raise HTTPException(status_code=400, detail="Please provide a customer message or upload an inquiry image.")
    agent = HunarCoordinatorAgent(db=db)
    return agent.process_message(message=req.message or "", image_base64=req.image_base64)

@router.get("/sessions")
def list_sessions(db: Session = Depends(get_db)):
    sessions = db.query(AgentSession).order_by(AgentSession.updated_at.desc()).all()
    return [{"id": s.id, "title": s.title, "updated_at": s.updated_at} for s in sessions]

@router.get("/sessions/{session_id}")
def get_session(session_id: str, db: Session = Depends(get_db)):
    session = db.query(AgentSession).filter(AgentSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    messages = [
        {"id": m.id, "sender": m.sender, "text": m.text, "card_type": m.card_type, "card_data": json.loads(m.card_data) if m.card_data else None, "created_at": m.created_at}
        for m in session.messages
    ]
    return {"id": session.id, "title": session.title, "messages": messages}

@router.post("/actions/{action_id}/approve")
def approve_action(action_id: str, db: Session = Depends(get_db)):
    """Human-in-the-loop Stage 2: Approves and executes stored proposal in database transaction."""
    action = db.query(AgentAction).filter(AgentAction.id == action_id).first()
    if not action:
        raise HTTPException(status_code=404, detail="Action proposal not found")
    if action.status == "executed":
        raise HTTPException(status_code=400, detail="Action has already been executed.")
    if action.status == "rejected":
        raise HTTPException(status_code=400, detail="Action was rejected and cannot be executed.")

    payload = json.loads(action.payload)
    action_type = action.action_type

    result = {}
    try:
        if action_type == "CREATE_ORDER":
            # Find or create customer
            cust_id = payload.get("customer_id")
            if not cust_id:
                cust_name = payload.get("customer_name", "Customer")
                cust = Customer(name=cust_name, phone_optional=payload.get("customer_phone"))
                db.add(cust)
                db.flush()
                cust_id = cust.id

            deadline = datetime.datetime.fromisoformat(payload["deadline"])
            items = [{
                "product_id": payload.get("product_id"),
                "quantity": float(payload.get("quantity", 1.0)),
                "unit_price": float(payload.get("unit_price", 0.0)),
                "estimated_unit_cost": float(payload.get("cost_estimate", 0.0)),
                "notes": payload.get("customization")
            }]
            order = BusinessService.create_order(
                db=db,
                customer_id=cust_id,
                deadline=deadline,
                items=items,
                customization=payload.get("customization"),
                delivery_method=payload.get("delivery_method", "Pickup"),
                notes=payload.get("notes"),
                advance_payment=float(payload.get("advance_payment", 0.0))
            )
            result = {"order_id": order.id, "order_number": order.order_number, "total": order.total_amount}

        elif action_type == "RECORD_PAYMENT":
            order_id = payload["order_id"]
            payment = BusinessService.record_payment(
                db=db,
                order_id=order_id,
                amount=float(payload["amount"]),
                method=payload.get("method", "Cash"),
                reference=payload.get("reference"),
                notes=payload.get("notes")
            )
            result = {"payment_id": payment.id, "amount": payment.amount, "order_id": payment.order_id}

        else:
            raise HTTPException(status_code=400, detail=f"Unsupported action type: {action_type}")

        action.status = "executed"
        action.executed_at = utcnow()
        db.commit()

        return {
            "status": "success",
            "message": f"Action '{action_type}' successfully approved and executed.",
            "result": result
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/actions/{action_id}/reject")
def reject_action(action_id: str, db: Session = Depends(get_db)):
    action = db.query(AgentAction).filter(AgentAction.id == action_id).first()
    if not action:
        raise HTTPException(status_code=404, detail="Action proposal not found")
    action.status = "rejected"
    db.commit()
    return {"status": "success", "message": "Action proposal rejected."}
