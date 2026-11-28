import datetime
from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Order, BusinessProfile
from app.schemas import ScheduleSlotResponse, ScheduleCheckRequest, ScheduleCheckResponse
from app.services.business_service import BusinessService

router = APIRouter(prefix="/schedule", tags=["Schedule"])

@router.get("", response_model=List[ScheduleSlotResponse])
def get_schedule(days: int = 7, db: Session = Depends(get_db)):
    profile = BusinessService.get_or_create_business_profile(db)
    now = BusinessService.utcnow()
    slots = []

    for i in range(days):
        target = now + datetime.timedelta(days=i)
        d_start = target.replace(hour=0, minute=0, second=0, microsecond=0)
        d_end = target.replace(hour=23, minute=59, second=59, microsecond=999999)

        orders = db.query(Order).filter(
            Order.deadline >= d_start,
            Order.deadline <= d_end,
            Order.status != "Cancelled"
        ).all()

        workload = sum(
            sum(t.duration_minutes for t in o.tasks) if o.tasks else 120
            for o in orders
        )
        has_conf = len(orders) >= profile.daily_capacity

        slots.append(ScheduleSlotResponse(
            date=target.strftime("%Y-%m-%d"),
            day_name=target.strftime("%A"),
            daily_capacity=profile.daily_capacity,
            orders_count=len(orders),
            workload_minutes=workload,
            capacity_used_percent=round(min(100.0, (len(orders) / profile.daily_capacity) * 100), 1),
            has_conflict=has_conf,
            orders=[
                {
                    "id": o.id,
                    "order_number": o.order_number,
                    "customer": o.customer.name,
                    "deadline": o.deadline.strftime("%I:%M %p"),
                    "status": o.status
                } for o in orders
            ]
        ))

    return slots

@router.post("/check-availability", response_model=ScheduleCheckResponse)
def check_availability(req: ScheduleCheckRequest, db: Session = Depends(get_db)):
    info = BusinessService.check_schedule_capacity(db, req.deadline, req.duration_minutes)
    return ScheduleCheckResponse(**info)
