import json
import datetime
from fastapi import APIRouter, Depends, HTTPException
from app.firebase import get_current_business_id
from app.timeutil import parse_aware
from app.firestore_db import FirestoreDB, utcnow_iso
from typing import Optional
from app.schemas import (
    AgentChatRequest, AgentChatResponse, AnalyzeOrderRequest, ActionApproveRequest
)
from app.agents.coordinator import HunarCoordinatorAgent
from app.services.business_service import BusinessService

router = APIRouter(prefix="/agent", tags=["AI Assistant"])

@router.post("/chat", response_model=AgentChatResponse)
def agent_chat(
    req: AgentChatRequest,
    business_id: str = Depends(get_current_business_id)
):
    agent = HunarCoordinatorAgent(business_id=business_id, session_id=req.session_id)
    return agent.process_message(message=req.message, image_base64=req.image_base64)

@router.post("/analyze-order", response_model=AgentChatResponse)
def analyze_order(
    req: AnalyzeOrderRequest,
    business_id: str = Depends(get_current_business_id)
):
    if not req.message and not req.image_base64:
        raise HTTPException(status_code=400, detail="Please provide a customer message or upload an inquiry image.")
    agent = HunarCoordinatorAgent(business_id=business_id)
    # The scanner always means "turn this customer message/screenshot into an order proposal"
    return agent.process_message(message=req.message or "", image_base64=req.image_base64, force_intent="ORDER_PROPOSAL")

@router.get("/sessions")
def list_sessions(business_id: str = Depends(get_current_business_id)):
    sessions = FirestoreDB.list_documents(business_id, "agent_sessions")
    sessions.sort(key=lambda s: str(s.get("updated_at", "")), reverse=True)
    return [{"id": s.get("id"), "title": s.get("title", "Assistant Session"), "updated_at": s.get("updated_at")} for s in sessions]

@router.get("/sessions/{session_id}")
def get_session(
    session_id: str,
    business_id: str = Depends(get_current_business_id)
):
    session = FirestoreDB.get_document(business_id, "agent_sessions", session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    all_messages = FirestoreDB.list_documents(business_id, "agent_messages")
    session_messages = [m for m in all_messages if m.get("session_id") == session_id]
    session_messages.sort(key=lambda m: str(m.get("created_at", "")))

    messages = [
        {
            "id": m.get("id"),
            "sender": m.get("sender"),
            "text": m.get("text"),
            "card_type": m.get("card_type"),
            "card_data": json.loads(m["card_data"]) if m.get("card_data") else None,
            "created_at": m.get("created_at")
        }
        for m in session_messages
    ]
    return {"id": session.get("id"), "title": session.get("title"), "messages": messages}

@router.post("/actions/{action_id}/approve")
def approve_action(
    action_id: str,
    req: Optional[ActionApproveRequest] = None,
    business_id: str = Depends(get_current_business_id)
):
    action = FirestoreDB.get_document(business_id, "agent_actions", action_id)
    if not action:
        raise HTTPException(status_code=404, detail="Action proposal not found")
    if action.get("status") == "executed":
        raise HTTPException(status_code=400, detail="Action has already been executed.")
    if action.get("status") == "rejected":
        raise HTTPException(status_code=400, detail="Action was rejected and cannot be executed.")

    payload = json.loads(action["payload"]) if isinstance(action["payload"], str) else action["payload"]
    action_type = action.get("action_type")

    try:
        if action_type == "CREATE_ORDER":
            # The owner may have chosen the due date/time on the proposal card; never guess one.
            # Validate before anything is written so a rejected approval leaves no side effects.
            raw_deadline = req.deadline.isoformat() if (req and req.deadline) else payload.get("deadline")
            if not raw_deadline:
                raise ValueError("Please choose a due date and time before confirming this order.")
            deadline = parse_aware(raw_deadline)
            if deadline is None:
                raise ValueError("That due date and time could not be read.")

            cust_id = payload.get("customer_id")
            if not cust_id:
                cust_id = BusinessService.find_or_create_customer(
                    business_id, payload.get("customer_name"), payload.get("customer_phone")
                )
            items = [{
                "product_id": payload.get("product_id"),
                "product_name": payload.get("product_name"),
                "quantity": float(payload.get("quantity", 1.0)),
                "unit_price": float(payload.get("unit_price", 0.0)),
                "estimated_unit_cost": float(payload.get("cost_estimate", 0.0)) / (float(payload.get("quantity", 1.0)) or 1.0),
                "notes": payload.get("customization")
            }]
            order = BusinessService.create_order(
                business_id=business_id,
                customer_id=cust_id,
                deadline=deadline,
                items=items,
                customization=payload.get("customization"),
                delivery_method=payload.get("delivery_method", "Pickup"),
                notes=payload.get("notes"),
                advance_payment=float(payload.get("advance_payment", 0.0))
            )
            result = {"order_id": order.get("id"), "order_number": order.get("order_number"), "total": order.get("total_amount")}

        elif action_type == "RECORD_PAYMENT":
            order_id = payload["order_id"]
            payment = BusinessService.record_payment(
                business_id=business_id,
                order_id=order_id,
                amount=float(payload["amount"]),
                method=payload.get("method", "Cash"),
                reference=payload.get("reference"),
                notes=payload.get("notes")
            )
            result = {"payment_id": payment.get("id"), "amount": payment.get("amount"), "order_id": payment.get("order_id")}

        else:
            raise HTTPException(status_code=400, detail=f"Unsupported action type: {action_type}")

        action["status"] = "executed"
        action["executed_at"] = utcnow_iso()
        FirestoreDB.save_document(business_id, "agent_actions", action_id, action)

        return {
            "status": "success",
            "message": f"Action '{action_type}' successfully approved and executed.",
            "result": result
        }

    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/actions/{action_id}/reject")
def reject_action(
    action_id: str,
    business_id: str = Depends(get_current_business_id)
):
    action = FirestoreDB.get_document(business_id, "agent_actions", action_id)
    if not action:
        raise HTTPException(status_code=404, detail="Action proposal not found")
    if action.get("status") == "executed":
        raise HTTPException(status_code=400, detail="Action has already been executed and cannot be rejected.")
    action["status"] = "rejected"
    FirestoreDB.save_document(business_id, "agent_actions", action_id, action)
    return {"status": "success", "message": "Action proposal rejected."}
