from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database import engine, Base, SessionLocal
from app.routers import (
    system, business, agent, orders, customers,
    inventory, products, finance, schedule, notifications
)
from app.services.seed_data import seed_demo_data

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Agentic AI backend for Hunar AI (Agents of Change Buildathon 2026)"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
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
