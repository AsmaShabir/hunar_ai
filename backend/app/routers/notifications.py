from typing import List, Any
from fastapi import APIRouter, Depends, HTTPException
from app.firebase import get_current_business_id
from app.firestore_db import FirestoreDB, utcnow_iso
from app.schemas import NotificationResponse

router = APIRouter(prefix="/notifications", tags=["Notifications"])

def _format_notif(n: dict) -> dict:
    raw_id = n.get("id", 1)
    num_id = raw_id if isinstance(raw_id, int) else (int(raw_id) if str(raw_id).isdigit() else abs(hash(str(raw_id))) % 1000000)
    return {
        "id": num_id,
        "title": n.get("title", "Notification"),
        "message": n.get("message", ""),
        "category": n.get("category", "system"),
        "reference_id": str(n.get("reference_id", "")),
        "reference_type": n.get("reference_type"),
        "is_read": bool(n.get("is_read", False)),
        "created_at": n.get("created_at", utcnow_iso())
    }

@router.get("", response_model=List[NotificationResponse])
def get_notifications(business_id: str = Depends(get_current_business_id)):
    notifs = FirestoreDB.list_documents(business_id, "notifications")
    formatted = [_format_notif(n) for n in notifs]
    formatted.sort(key=lambda x: str(x.get("created_at", "")), reverse=True)
    return formatted

@router.patch("/{notif_id}", response_model=NotificationResponse)
def mark_as_read(
    notif_id: Any,
    business_id: str = Depends(get_current_business_id)
):
    notifs = FirestoreDB.list_documents(business_id, "notifications")
    target = None
    target_id = None
    for n in notifs:
        fmt = _format_notif(n)
        if str(fmt["id"]) == str(notif_id) or str(n.get("id")) == str(notif_id):
            target = n
            target_id = n.get("id")
            break

    if not target:
        raise HTTPException(status_code=404, detail="Notification not found")

    target["is_read"] = True
    FirestoreDB.save_document(business_id, "notifications", str(target_id), target)
    return _format_notif(target)
