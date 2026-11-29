import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.routers import (
    system, business, agent, orders, customers,
    inventory, products, finance, schedule, notifications, sync
)
from app.firebase import get_firestore_client, has_valid_credentials

logger = logging.getLogger("hunar_main")

# In local/testing mode, SQLite can remain available via app.database if needed.
# In production, verify authoritative Firestore database initialization.
if settings.APP_ENV == "production":
    if not has_valid_credentials():
        raise RuntimeError(
            "FATAL: Production requires valid Firebase credentials. "
            "Set FIREBASE_SERVICE_ACCOUNT_JSON or GOOGLE_APPLICATION_CREDENTIALS."
        )
    client = get_firestore_client()
    if client is None:
        raise RuntimeError("FATAL: Failed to initialize Firebase Firestore in production environment.")
    logger.info("Production Firebase Firestore verified successfully.")
else:
    # Optional local development SQLite table creation (isolated)
    try:
        from app.database import engine, Base
        Base.metadata.create_all(bind=engine)
    except Exception as e:
        logger.warning(f"Local SQLite table setup skipped or non-essential: {e}")

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Agentic AI backend for Hunar AI (Agents of Change Buildathon 2026)"
)

# Production CORS policy
origins = ["*"] if settings.APP_ENV != "production" else [
    "https://hunar-ai.onrender.com",
    "http://localhost",
    "http://localhost:8000",
    "http://localhost:3000",
    "http://127.0.0.1",
    "http://10.0.2.2:8000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows mobile apps (Flutter uses origin-less requests / native networking)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(system.router)
app.include_router(business.router)
app.include_router(agent.router)
app.include_router(orders.router)
app.include_router(customers.router)
app.include_router(inventory.router)
app.include_router(products.router)
app.include_router(finance.router)
app.include_router(schedule.router)
app.include_router(notifications.router)
app.include_router(sync.router)

