# Hunar AI — Your Talent. Our Intelligence.

> **GDG Live Pakistan — Agents of Change Buildathon 2026**  
> An Agentic AI Business Manager for Pakistani Home-Based Entrepreneurs (Home Bakers, Tailors, Craftspeople, and Women-Led Small Businesses).

---

## 🌟 Problem & Vision
Small home-based entrepreneurs in Pakistan frequently handle orders through WhatsApp, Instagram DMs, and handwritten diaries. They struggle with missed deadlines, inaccurate pricing that ignores hidden kitchen/utility expenses, unpaid customer balances, inventory shortages, and scheduling conflicts.

**Hunar AI** transforms unstructured business conversations (WhatsApp inquiries, voice notes, and screenshots) into organized, actionable operations using an **Agentic AI architecture with Human-in-the-Loop approval**.

---

## 🎨 Visual Design System (Inspired by User Designs)
- **Primary Plum:** `#54345F` (Dominant brand shade, header containers, primary CTAs)
- **Secondary Orchid:** `#8964A0` (Active filters, status tags, sub-headings)
- **Accent Warm Gold:** `#E9B980` (AI sparkles, priority tags, key metrics)
- **Background Cream:** `#FBF8F3` (Warm, non-fatiguing backdrop)
- **Light Lavender:** `#EDE5F4` (Insight callouts, chat bubbles)
- **Card Surface:** `#FFFFFF` (Rounded 16–24px corners with soft elevation)
- **Typography:** Plus Jakarta Sans & Noto Sans Arabic (Urdu support)

---

## 🏗️ Architecture & Tech Stack

### Mobile Frontend (Flutter)
- **Architecture:** Feature-First Clean Architecture (`core/`, `injection/`, `features/`)
- **State Management:** BLoC / Cubit via `flutter_bloc`
- **Dependency Injection:** `get_it`
- **Networking:** `dio` with configurable base URLs (`--dart-define=API_BASE_URL=...`)
- **Navigation:** `go_router` with 5 bottom navigation tabs (Home, Orders, prominent center AI Assistant, Business, Profile)
- **Visuals & Charts:** `fl_chart`, `google_fonts`
- **Documents & Media:** `pdf`, `printing`, `image_picker`, `share_plus`

### Backend (Python FastAPI & Google ADK / Gemini)
- **Framework:** FastAPI & Uvicorn
- **AI Agent Framework:** Google ADK Root Coordinator Agent + Gemini (`gemini-3.5-flash-lite`)
- **Database:** SQLite (`hunar.db`) via SQLAlchemy ORM and Pydantic v2 schemas
- **Human-in-the-Loop Pattern:** 2-stage Action Proposals (`AgentAction`). The AI analyzes and invokes read-only tools to generate proposals; writes occur only when the business owner explicitly taps "Confirm" on mobile.

---

## 🚀 Running the Project

### 1. Backend Setup & Startup
```bash
# Navigate to backend directory
cd backend

# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run backend server (auto-seeds "Sweet Studio by Hunar" demo data)
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Swagger API docs: `http://127.0.0.1:8000/docs`

### 2. Flutter Mobile Application
```bash
# In the root repository directory
flutter pub get

# Run on macOS / iOS Simulator
flutter run -d macos # or ios

# Run on Android Emulator
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

---

## 🧪 Testing & Verification
Both frontend and backend suites are fully automated and verified:

```bash
# Run backend pytest suite (all 7 test suites verify pricing, overpayment protection, action proposals)
cd backend && source venv/bin/activate && PYTHONPATH=. pytest tests -v

# Run Flutter static analyzer (0 warnings)
flutter analyze

# Run Flutter widget & unit test suite
flutter test
```

---

## 🎬 Signature Demo Walkthrough

### Scenario 1: Multimodal Order Extraction
1. Open **Scan Order** from the Home Dashboard or AI Assistant.
2. Tap **Load WhatsApp Demo Inquiry** (or upload inquiry photo):
   > *"Assalam o Alaikum, mujhe 3 pound ka chocolate cake chahiye Sunday sham 5 bajay. Pink theme rakhna aur cake pe Happy Birthday Ayesha likhna. Price bata dein."*
3. Hunar AI extracts:
   - **Product:** Chocolate Cake (3 lbs)
   - **Customer:** Ayesha Tariq
   - **Deadline:** Sunday 5:00 PM
   - **Customization:** Pink theme, Happy Birthday Ayesha
   - **Catalogue Quotation:** Rs. 4,500 (Est. cost Rs. 2,200)
   - **Checks:** Verifies kitchen capacity (slot available) and ingredient inventory.
4. Tap **Review & Confirm Order**: Order `#HN-0012` is saved to SQLite, materials are reserved, and a production task is created!

### Scenario 2: Conversational Advance Payment in Roman Urdu
1. Open **Hunar Assistant**.
2. Type or speak:
   > *"Ayesha ne 2000 advance diya hai."*
3. Hunar AI executes tools (`find_customer`, `get_order_balance`, `propose_payment_record`).
4. Assistant displays the collapsible **Agent Activity** accordion and the **Payment Card**:
   - Order `#HN-0012`
   - Advance: Rs. 2,000
   - Total: Rs. 4,500
   - Remaining: Rs. 2,500
5. Tap **Confirm payment record**: Transaction is executed atomically, remaining balance updates to Rs. 2,500, and dashboard revenue/unpaid figures sync automatically!

### Scenario 3: Smart Shopping List for Upcoming Orders
1. In the Assistant or Business Hub, ask:
   > *"Kal ke orders ke liye mujhe kya kya khareedna hoga?"*
2. Hunar AI inspects all confirmed orders, calculates recipe requirements, subtracts existing unreserved stock, and presents the **Smart Shopping List** with shortage amounts and estimated costs.
3. Tap **Share** to send the shopping checklist directly to your WhatsApp grocery supplier!
