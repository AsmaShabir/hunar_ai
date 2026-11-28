from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import BusinessProfile
from app.schemas import BusinessProfileResponse, BusinessProfileUpdate, DashboardResponse
from app.services.business_service import BusinessService
from app.services.seed_data import seed_demo_data

router = APIRouter(prefix="/business", tags=["Business"])

@router.get("/profile", response_model=BusinessProfileResponse)
def get_profile(db: Session = Depends(get_db)):
    return BusinessService.get_or_create_business_profile(db)

@router.put("/profile", response_model=BusinessProfileResponse)
def update_profile(data: BusinessProfileUpdate, db: Session = Depends(get_db)):
    try:
        profile = BusinessService.get_or_create_business_profile(db)
        for field, val in data.model_dump(exclude_unset=True).items():
            setattr(profile, field, val)
        from app.models import utcnow
        if not profile.created_at:
            profile.created_at = utcnow()
        profile.updated_at = utcnow()
        db.commit()
        db.refresh(profile)
        return profile
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Failed to update profile: {str(e)}")

@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(db: Session = Depends(get_db)):
    return BusinessService.get_dashboard_summary(db)

@router.post("/demo/seed")
def seed_database(reset: bool = True, db: Session = Depends(get_db)):
    seed_demo_data(db, reset=reset)
    return {"status": "success", "message": "Demo data seeded successfully for Sweet Studio by Hunar."}

@router.post("/clear")
def clear_database(db: Session = Depends(get_db)):
    from app.models import (
        StockMovement, ProductionTask, Payment, Expense, OrderItem,
        Order, ShoppingListItem, ShoppingList, AgentMessage, AgentAction,
        AgentActivityLog, Notification, BusinessProfile
    )
    db.query(StockMovement).delete()
    db.query(ProductionTask).delete()
    db.query(Payment).delete()
    db.query(Expense).delete()
    db.query(OrderItem).delete()
    db.query(Order).delete()
    db.query(ShoppingListItem).delete()
    db.query(ShoppingList).delete()
    db.query(AgentMessage).delete()
    db.query(AgentAction).delete()
    db.query(AgentActivityLog).delete()
    db.query(Notification).delete()

    profile = db.query(BusinessProfile).first()
    if profile:
        profile.owner_name = "My Business"
        profile.business_name = "My Workspace"
    db.commit()
    return {"status": "success", "message": "Workspace cleared! Zero orders, zero revenue."}
