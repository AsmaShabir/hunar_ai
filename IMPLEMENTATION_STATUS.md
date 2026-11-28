# Hunar AI — Implementation Status

## Overview
- **Project:** Hunar AI (Agents of Change Buildathon 2026)
- **Frontend:** Flutter (Feature-First Architecture, BLoC / flutter_bloc, GetIt, Dio, GoRouter, Google Fonts, FL Chart, PDF & Printing)
- **Backend:** FastAPI on Python 3.13, Google ADK & Gemini Agent Architecture, SQLite (SQLAlchemy)

---

## Completed Features
- [x] **Flutter Architecture & Clean Code**: Feature-first structure separating data, domain/models, and presentation with BLoC state management and GetIt dependency injection.
- [x] **Visual Design System**: Plum `#54345F`, Secondary Orchid `#8964A0`, Accent Warm Gold `#E9B980`, Background Cream `#FBF8F3`, Light Lavender `#EDE5F4`, and Rounded Cards (16–24px) inspired directly by user designs.
- [x] **FastAPI Backend & SQLite Database**: Persistent SQLAlchemy models with foreign keys, relationships, and auditable stock movements.
- [x] **Pre-seeded Business Workspace**: "Sweet Studio by Hunar" (Fatima Khan, Lahore, PKR) seeded with 8 customers, 6 products with full recipe mappings, 12 inventory materials, 10 realistic orders, expenses, and notifications.
- [x] **Google ADK & Gemini Agent Tools**: 25+ tool functions implemented across Orders, Finance, Inventory, Customer Communication, and Proactive Assistant.
- [x] **Human-in-the-Loop 2-Stage Approval Pattern**: Action proposals (`AgentAction`) stored with `pending` status and executed only upon explicit user confirmation via Flutter UI cards.
- [x] **Smart Order Scanner**: Multimodal order extraction from customer screenshots and messages ("Assalam o Alaikum, mujhe 3 pound ka chocolate cake chahiye Sunday sham 5 bajay...").
- [x] **Interactive Conversational AI Assistant**: Modern UI supporting English, Urdu, and Roman Urdu ("Ayesha ne 2000 rupees advance diye hain"), collapsible Agent Activity accordion, and structured action cards (OrderDraftCard, PaymentCard, PricingCard, ShoppingListCard).
- [x] **Finance & Smart Pricing Calculator**: True profit margin formulas (Recommended Price = Total Cost / (1 - Margin)), cash received vs outstanding breakdown, and expense tracking.
- [x] **Inventory & Smart Shopping List**: Compares upcoming confirmed orders against current stock to dynamically generate shopping lists with estimated costs.
- [x] **Production Schedule**: Daily workload monitoring, capacity constraints (e.g. 5 cakes/day), and conflict warnings.
- [x] **PDF Invoice & Quotation Generation**: Generates and previews branded invoices locally with native share and print integration.
- [x] **Automated Testing Suite**: 100% passing tests on backend (pytest) and Flutter (widget & unit tests). Zero static analyzer warnings (`flutter analyze`).

---

## Instructions for Starting Hunar AI

### 1. Start the FastAPI Backend
```bash
cd backend
source venv/bin/activate
# Optional: Set your Gemini API key in backend/.env
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 2. Run the Flutter Mobile Application
```bash
# In the project root:
flutter run
```
To connect from an Android emulator, pass:
```bash
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```
To connect from an iOS simulator or macOS desktop:
```bash
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8000
```
