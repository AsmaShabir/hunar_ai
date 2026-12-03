from fastapi import APIRouter, Depends, HTTPException
from app.firebase import get_current_business_id
from app.firestore_db import FirestoreDB
from app.schemas import BusinessProfileResponse, BusinessProfileUpdate, DashboardResponse
from app.services.business_service import BusinessService

router = APIRouter(prefix="/business", tags=["Business"])

@router.get("/profile", response_model=BusinessProfileResponse)
def get_profile(business_id: str = Depends(get_current_business_id)):
    return BusinessService.get_or_create_business_profile(business_id)

@router.put("/profile", response_model=BusinessProfileResponse)
def update_profile(
    data: BusinessProfileUpdate,
    business_id: str = Depends(get_current_business_id)
):
    try:
        updated = BusinessService.update_business_profile(
            business_id,
            data.model_dump(exclude_unset=True)
        )
        return updated
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to update profile: {str(e)}")

@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(business_id: str = Depends(get_current_business_id)):
    return BusinessService.get_dashboard_summary(business_id)

@router.post("/demo/seed")
def seed_database(reset: bool = True, business_id: str = Depends(get_current_business_id)):
    from app.config import settings
    if settings.APP_ENV == "production":
        # Real businesses must never be overwritten. Sample data may only go into a workspace that is still
        # completely empty, and it never resets anything.
        has_records = any(
            FirestoreDB.list_documents(business_id, collection)
            for collection in ("orders", "products", "customers", "inventory")
        )
        if has_records:
            raise HTTPException(
                status_code=403,
                detail="Sample data can only be loaded into an empty workspace, to protect your real business records."
            )
        reset = False
    from app.services.seed_data import seed_demo_data
    seed_demo_data(business_id=business_id, reset=reset)
    return {"status": "success", "message": "Demo data seeded successfully in Firestore."}

@router.post("/clear")
def clear_database(business_id: str = Depends(get_current_business_id)):
    FirestoreDB.clear_business_data(business_id)
    return {"status": "success", "message": "Workspace cleared! Zero orders, zero revenue."}
