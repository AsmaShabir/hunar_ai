import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends
from app.firebase import get_current_business_id
from app.firestore_db import FirestoreDB, utcnow_iso
from app.schemas import ScheduleSlotResponse, ScheduleCheckRequest, ScheduleCheckResponse
from app.services.business_service import BusinessService

router = APIRouter(prefix="/schedule", tags=["Schedule"])

@router.get("", response_model=List[ScheduleSlotResponse])
def get_schedule(
    days: int = 7,
    business_id: str = Depends(get_current_business_id)
):
    profile = BusinessService.get_or_create_business_profile(business_id)
    now = datetime.datetime.now(datetime.timezone.utc)
    slots = []
    all_orders = FirestoreDB.list_documents(business_id, "orders")

    for i in range(days):
        target = now + datetime.timedelta(days=i)
        d_start = target.replace(hour=0, minute=0, second=0, microsecond=0)
        d_end = target.replace(hour=23, minute=59, second=59, microsecond=999999)

        day_orders = []
        for o in all_orders:
            if o.get("status") == "Cancelled":
                continue
            d_str = o.get("deadline")
            if d_str:
                try:
                    d_dt = datetime.datetime.fromisoformat(d_str.replace("Z", "+00:00"))
                    if d_start <= d_dt <= d_end:
                        day_orders.append(o)
                except Exception:
                    pass

        workload = sum(
            sum(t.get("duration_minutes", 120) for t in o.get("tasks", [])) if o.get("tasks") else 120
            for o in day_orders
        )
        cap = profile.get("daily_capacity", 5)
        has_conf = len(day_orders) >= cap

        order_summaries = []
        for o in day_orders:
            raw_id = o.get("id", 1)
            num_id = raw_id if isinstance(raw_id, int) else (int(raw_id) if str(raw_id).isdigit() else abs(hash(str(raw_id))) % 1000000)
            order_summaries.append({
                "id": num_id,
                "order_number": o.get("order_number", "HN-0001"),
                "customer": o.get("customer_name", "Customer"),
                "deadline": o.get("deadline", "05:00 PM"),
                "status": o.get("status", "Confirmed")
            })

        slots.append(ScheduleSlotResponse(
            date=target.strftime("%Y-%m-%d"),
            day_name=target.strftime("%A"),
            daily_capacity=cap,
            orders_count=len(day_orders),
            workload_minutes=workload,
            capacity_used_percent=round(min(100.0, (len(day_orders) / cap) * 100), 1),
            has_conflict=has_conf,
            orders=order_summaries
        ))

    return slots

@router.post("/capacity-check", response_model=ScheduleCheckResponse)
def check_capacity(
    req: ScheduleCheckRequest,
    business_id: str = Depends(get_current_business_id)
):
    res = BusinessService.check_schedule_capacity(business_id, req.target_date, req.duration_minutes)
    return ScheduleCheckResponse(**res)
