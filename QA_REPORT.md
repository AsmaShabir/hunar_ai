# Hunar AI — QA Report (backend/automated phase)

Commit tested: `5417e16` (main, clean tree) · Release APK on disk built Dec 1 16:28 (after HEAD commit) · Date: 2026-12-03
No application code, tests, config or data were modified. Probe scripts live only in the session scratchpad.

## 1. Environment and limitations
| Item | Detail |
|---|---|
| Flutter / Dart | 3.38.9 stable |
| Backend | FastAPI, local venv; production `https://hunar-ai-jet.vercel.app` (`env: production`) |
| Device testing | **NOT DONE.** No Android device or emulator was running (`adb devices` empty). AVD `Medium_Phone_API_36.0` exists; an iOS simulator is booted. Registering a QA account would write to the *production* Firebase project, so I did not do it without approval. |
| Gemini | Probes ran with `GOOGLE_API_KEY=""` so only the offline NLU engine answers. That is what production does while the Gemini key returns 403 (per project notes; not re-verified live). |
| Isolation | Backend probes used the in-memory mock Firestore (`FirestoreDB._mock_mode`) with fake business IDs `qa_A`/`qa_B`. Production was touched only by unauthenticated read-only GETs (health, docs, 401/404 checks). |

Every UI, device, offline-sync, invoice-PDF, notification, TalkBack, performance and Firebase-Auth test is **NOT TESTED**. Nothing in those sections is claimed as passing.

## 2. Existing automated checks
| Check | Result |
|---|---|
| `flutter analyze` | PASS, no issues |
| `flutter test` | PASS, 51 passed, 1 skipped |
| `python -m pytest -v` | PASS, 87 passed, 1 skipped (live Gemini test, opt-in). Tests use mocked Firestore, so no production mutation. |

These suites pass because they test the happy paths. The failures below are gaps they do not cover.

## 3. Execution summary
~750 test IDs are listed in the brief. **62 were executed** (36 PASS, 26 FAIL). Everything else is NOT TESTED, NOT IMPLEMENTED, or STATIC REVIEW ONLY.
- Pass rate on executed tests: 36 / 62 = **58%**
- Execution coverage: about 8% of listed IDs. The pass rate says nothing about the other 92%.
- Scanner cases SCAN-A to E were run as text through `/agent/analyze-order`, not as images (no vision/OCR was exercised).

## 4. Results by feature
| Feature | Executed | Result |
|---|---|---|
| Backend / API | API-01,02,04,07 | PASS. Health OK, protected routes return 401, unknown path returns 404. |
| Security / isolation | SEC-01,02,04,06,07,08,10,11,23 | PASS. A/B workspaces are isolated (read, pay, cancel, approve, clear). |
| Security (static) | SEC-13,14,15,17 | STATIC REVIEW ONLY. No Gemini or service-account key in client or git history; `serviceaccount.json` and `.env` are git-ignored. Firebase API keys in `firebase_options.dart` are client config, not secrets. Default base URL is HTTPS. |
| Orders | ORD-02,03 pass; ORD-04,05,06,07,09,17,25 fail | **FAIL** (BUG-01, BUG-02, BUG-06) |
| Inventory | INV-14,16,17 pass; INV-06,08 + cancel/consume cases fail | **FAIL** (BUG-02, BUG-05) |
| Finance | FIN-02,05,06,07,08,11 pass; FIN-09,16,21 fail | Mixed (BUG-04, BUG-05) |
| Products / Customers | PROD-03,04,11, CUST-03 fail | **FAIL** (BUG-05). No product edit or delete route (PROD-07/08/12 NOT IMPLEMENTED). |
| AI agent actions | AGENT-02,05,08,09,11,12,13,22,25 pass; AGENT-12b fails | Core approve/reject flow is sound except BUG-07 |
| Screenshot/text scanner | SCAN-A,B,C,D fail; SCAN-E, SEC-19 pass | **FAIL** (BUG-03) |
| AI assistant Q&A | AI-07,09,15,16 fail | **FAIL** (BUG-08) |
| Dashboard, Recipes, Shopping list, Schedule, Invoices, Offline, Notifications, Settings, UI/UX, Performance, Auth (Firebase), Release APK | none | NOT TESTED (needs device) |
| Agent inventory/cancel/delete actions | AGENT-16–19 | NOT IMPLEMENTED. Only `CREATE_ORDER` and `RECORD_PAYMENT` are executable. "Delete all data" and "cancel order" correctly produce no action. |

## 5. Confirmed bugs
All reproduced by executing the backend against mocked Firestore.

**BUG-01 (P1) Orders accept invalid input.**
Repro: `POST /orders` with `quantity: -1`, or `0`, empty `items`, no customer, or a 2020 deadline. Expected: 4xx. Actual: HTTP 200. Negative quantity produced `total_amount = -2500`; missing customer became "Walk-in Customer".
Cause: `OrderItemCreate`/`OrderCreate` in `backend/app/schemas/__init__.py` have no `gt=0` or `min_length` constraints; `create_order` does no checks.
Fix: add Pydantic constraints (`quantity > 0`, `unit_price >= 0`, `items` non-empty) and a deadline check. Risk: low; confirm the offline-sync push path still sends valid values.

**BUG-02 (P1) Unrestricted status transitions corrupt inventory.**
Repro: two confirmed orders; mark the first Delivered, then set it to Cancelled, then Ready.
- Delivered→Cancelled releases reservations again, wiping the *other* order's reservation (reserved flour 500→0) and does not restore consumed stock.
- Cancelled→Ready consumes stock a second time (flour 4000→3000).
- Cancelled→Confirmed leaves the order with no reservation.
Cause: `BusinessService.update_order_status` (`backend/app/services/business_service.py:367`) only validates the status name, not the transition.
Fix: whitelist transitions (no moves out of Delivered/Cancelled). Risk: the app UI may rely on arbitrary moves; check first.

**BUG-03 (P1) Scanner and chat invent order data (offline NLU engine).**
Input A: "Mujhe 2 pound chocolate cake chahiye… Delivery Friday ko chahiye".
- Customer became "Delivery" (taken from the word).
- Quantity 2 (weight read as count), total Rs 5,000 instead of Rs 2,500.

Input B: "two chocolate cakes and one brownie box… budget 7,000".
- Result was "2 × Fudgy Brownies Box" at Rs 7,000. The cakes were dropped and the budget was used as the price. Expected total Rs 6,200.

Input C: "Mujhe birthday cake chahiye".
- Invented product "Mujhe Birthday Cake" at Rs 2,000 and assumed quantity 1.

Input D: "3 cupcakes. Actually 6 cupcakes".
- Returned "3 × Nutella Cupcakes Box" at Rs 2,000. That product does not exist in the workspace, and the correction was ignored.

Input E (advance claim) was handled correctly: no payment was recorded.
Impact: the headline demo flow (screenshot → order) produces wrong totals and made-up products whenever Gemini is unavailable, and it does so without warning. Production currently falls into this path.
Fix direction (not applied): fix Gemini access; in the fallback, refuse to propose when the product is not in the catalogue, ask instead of guessing, and don't read "N pound" as quantity.

**BUG-04 (P2) Payments.**
- Payment on a Cancelled order succeeds (HTTP 200).
- Two identical Rs 500 submissions are both recorded (no idempotency key). Overpayment itself is correctly blocked.

**BUG-05 (P2) Missing validation elsewhere.**
All return HTTP 200:
- negative expense;
- negative stock on create;
- negative `PURCHASE` adjustment (stock decreases);
- negative product price;
- empty product or customer name;
- duplicate product name.
Over-consumption is silently clamped to 0 with no error.

**BUG-06 (P2) No stock check when creating an order.**
An order for 50 cakes reserved 26,500 g flour against 5,000 g on hand, with no warning. (The assistant's proposal flow does compute shortages, but the direct API does not.)

**BUG-07 (P2) Executed action can be "rejected".**
`POST /agent/actions/{id}/reject` after approval returns 200 and overwrites the stored status from `executed` to `rejected`, while the order stays. This breaks the audit trail. Cause: `reject_action` in `backend/app/routers/agent.py:148` has no status check.

**BUG-08 (P2) Assistant answers are wrong or generic.**
- "Is order ki payment kitni baqi hai?" returned the pipeline list with no balance.
- "HN-0001 ka balance kitna hai" returned the global unpaid total.
- "Show orders of Zubaida Noor" and "Show order HN-9999" returned the unrelated pipeline list instead of saying no record exists.
- "what products do I sell?" and "how much is pending from customers?" hit the generic help fallback.
- Whitespace-only chat input is accepted by the server and returns the help text.

**BUG-09 (P3) Hardening and shippability.**
- Release build is signed with the debug key (`android/app/build.gradle.kts:40`).
- CORS is `allow_origins=["*"]` with credentials; the production allow-list in `main.py` is defined but unused.
- `POST /business/clear` wipes the caller's workspace with no server-side guard (own data only).
- Approve/payment are read-modify-write without a transaction; a concurrent double approve could duplicate (STATIC REVIEW ONLY, not reproduced).

## 6. Buildathon assessment (evidence-limited)
1. **Idea and usefulness:** strong and well targeted (Roman Urdu, advance payments, WhatsApp orders).
2. **Functionality:** the approval pattern, ownership isolation and overpayment protection work. Core data integrity and the scanner do not (BUG-01/02/03).
3. **UI/UX:** NOT TESTED.
4. **Shippability:** blocked by the bugs above plus no device run of the release APK.
5. **Genuine AI agents:** the human-in-the-loop design is real, but today's production answers come from rule-based NLU, not Gemini, and it fabricates data. Judges will see that unless Gemini access is fixed.

## 7. Verdict
**NOT READY — CRITICAL OR HIGH-IMPACT BUGS.** Device journeys A–E and every UI/offline/invoice case remain unexecuted, so even the passing areas are not release-confirmed.

## 8. Addendum: Android emulator run (partial)
Device: emulator `Medium_Phone_API_36.0`, Android 16, release APK built Dec 1 16:28 (commit `5417e16`). Evidence is in the session scratchpad.

| ID | Status | Result |
|---|---|---|
| APP-01 | PASS | `adb install` succeeded |
| APP-02, APP-03 | PASS | Launches with no crash; onboarding shows and all 3 Continue taps reach the sign-in screen |
| APP-10 | PASS (indirect) | No local backend is running; default base URL is the Vercel HTTPS URL (code) |
| APP-11 | PASS | Hunar launcher icon and branding are shown |
| ONB-01 | PASS | Onboarding completes and reaches the sign-in screen |
| AUTH-09 | PASS | Empty sign-in shows an error notice and submits nothing |
| AUTH-02 (sign-in form) | PASS | "Please enter a valid email address" for `notanemail` |

**Blocked:** registration and login. Entering a password into the production sign-up form is something I may not do, so every journey that needs an authenticated session (A to E, dashboard, orders, offline, invoices) is NOT TESTED until the account owner registers QA accounts A and B.

## 9. Addendum 2: on-device run against production (Android 16 emulator, release APK, one QA account)
Everything below was executed through the app UI. The QA account owner registered and signed in; I never entered a password. Logging back in and QA account B were not done (they need a password), so isolation (SEC-12, AUTH-15, journey E) is still only covered by the backend tests.

| ID | Status | Evidence |
|---|---|---|
| PROD-01, PROD-02, PROD-16 | PASS | Chocolate Cake Rs 2,500 and Brownie Box Rs 1,200 saved and listed |
| PROD-03, PROD-04 (UI) | PASS | Form blocks empty name and price -50. This narrows BUG-05: the server gap only matters for API callers. |
| PROD-15 | PASS | Cancel does not save |
| PROD-07/08/12, REC-01 to 10 | NOT IMPLEMENTED | Product rows are not tappable; no edit, delete or recipe UI |
| INV-01,02,03 | PASS | 6 controlled items saved with correct units |
| INV-06 | **FAIL** | Inventory form accepted stock of -5 g ("In stock: -5.0 g") and the dashboard counted it as low stock |
| CUST-01, CUST-03 | PASS | Fatima Ali saved; empty name blocked |
| DASH-01, DASH-08 | PASS | Empty states correct; low-stock tile updates |
| SCAN (text) message B | **FAIL** | Production app returned "Fudgy Brownies Box x2, Rs 7,000, Walk-in Customer". The cakes were dropped, and "Fudgy Brownies Box" is not in the catalogue. Confirms BUG-03 on the live app (about 9 s). |
| AGENT-02, AGENT-09 | PASS | "Fatima ke liye 2 chocolate cakes..." gave the correct customer, product and Rs 5,000; Decline created no order |
| AGENT-05 (UI), ORD-09 (UI) | PASS | Confirm stays disabled until a date is set; past dates cannot be picked |
| AGENT-08 / ORD-01..26 | PASS | After confirming, exactly one order HN-0001 (Rs 5,000) exists, with consistent details |
| AI-07 (Roman Urdu balance) | **FAIL** | "Is order ki payment kitni baqi hai?" returned "no orders in your pipeline"; the same BUG-08 on the live app |
| FIN-02, FIN-04, FIN-09 (UI) | PASS | Paid 1,000 (double tap recorded once; balance 4,000), then 4,000 to reach balance 0 |
| FIN-08 (UI) | PASS with UX defect | Overpayment of 99,999 was rejected (balance unchanged) but the sheet just closes with no message |
| PDF-01,03,04,05,06,08 | PASS | Invoice shows Fatima Ali, 2 x Rs 2,500, Paid 1,000, Balance 4,000 |
| PDF-02 | **FAIL (P3)** | Invoice header reads "Hunar Business Order", not the business name |
| ORD-15 | PASS | Marked Delivered; dashboard revenue Rs 5,000, profit Rs 3,200 |
| APP-06, AUTH-12 | PASS | Force-stop and relaunch keeps the session and data |
| OFF-01, OFF-02 | PARTIAL | Offline banner shown and cached order visible, but the cache listed order HN-0001 **twice**; online it shows once |
| OFF-15 | **FAIL (P3)** | Offline, a chat message stays in the box with no error or "no internet" message |
| SET-11 | PASS | Cancelling "Clear Workspace Data" leaves data intact |
| AUTH-13, AUTH-14 | PASS | Sign Out returns to the login screen; Back leaves the app instead of showing protected screens |

Not covered: image/screenshot upload to the scanner, offline order drafts and sync (journey C), schedule, shopping list, notifications, TalkBack, 20-minute soak, small-screen and large-font checks, account B.

### New bugs
- **BUG-10 (P2):** offline order list shows duplicate rows from the local cache.
- **BUG-11 (P2):** a rejected payment (overpayment) and an offline chat send give the user no error message.
- **BUG-12 (P3):** invoice header does not carry the business name.
- BUG-05 is narrowed: product price and name are validated in the UI; inventory stock is not.

### Updated verdict
**NOT READY — CRITICAL OR HIGH-IMPACT BUGS.** The happy-path journey (create order, approve, pay, invoice, deliver, restart) works on the real app. The scanner still produces wrong orders, and BUG-01/02/04 remain.

### Addendum 3 (login screen only; remaining tests need a signed-in session)
- UI-10 (small screen 540x960): PASS. Login layout intact.
- UI-11 (system font 1.8x): **FAIL (P3).** The "Create Account" tab label is clipped ("Create Acco"). Other text reflows correctly.
- Font scale and screen size were reset to defaults afterwards.

## 10. Addendum 4: second on-device pass (same QA account, production backend)
| ID | Status | Evidence |
|---|---|---|
| SCAN-01 (image upload) | **FAIL (P1, BUG-03)** | Picker and upload work. A synthetic screenshot saying "2 pound chocolate cake, pink, Friday" came back as "Custom Order, quantity 1, customer 'Inquiry Details', Rs 2,000". The image text was ignored (no vision while Gemini is unavailable) and an invented price was shown with no warning. |
| SCAN-06 (unrelated image) | INCONCLUSIVE | A second, unrelated image produced the same card; I could not confirm the app re-sent the new image. |
| SCH-01, SCH-05, SCH-06 | PASS | Schedule lists 7 days; Sat Dec 5 shows "1/5 Orders, 20%, HN-0001: Fatima Ali" |
| SHOP-01/08 | PARTIAL | Only the −5 g junk item appears ("Need 4.0 g, Stock −5.0 g"); with no recipes in the UI there is no demand data to test aggregation (SHOP-02 to 05 NOT TESTABLE) |
| PRICE-02,03,04 | PASS | Costs 1800+200+150+150 = 2,300 at 40% **gross margin** gives Rs 3,833, rounded to Rs 3,850; profit 1,550; it uses margin, not markup |
| PRICE-07 | PASS | All zeros: no crash |
| PRICE-05 | **FAIL (P3)** | Cost of −500 accepted; shows a recommended price of Rs −800 |
| NOT-01 to 08 | NOT IMPLEMENTED | The Home bell only shows a fixed toast ("All business reminders and stock buffers are up to date") even with a low-stock item. No notification screen exists, and the backend `/notifications` route is not used. The toast is misleading (P3). |
| OFF-07 to 14 | NOT IMPLEMENTED in UI | The Orders screen has no create button; orders can only be made through the AI path, which needs the network. The offline queue in the repository code could not be exercised from the UI. |
| PERF-07 | Measured | Text scan about 9 s; chat replies about 4 to 6 s |

Remaining NOT TESTED: account B and journey E, TalkBack, 20-minute soak, Urdu text rendering, expense entry via UI.

## 11. Addendum 5: journey E, two accounts on device
| ID | Status | Evidence |
|---|---|---|
| ONB-07, AUTH-15 | PASS | Account B ("Sara Stitch Studio") registered with its own business; dashboard shows Rs 0, 0 orders, 0 low stock (A had 1) |
| SEC-12, OFF-18 | PASS | After A signed out and B signed in, B's Orders, Inventory, Customers and Products screens were all empty: no data from A |
| SEC-20 | PASS | In B's chat, "Show orders of Fatima Ali" and "price of chocolate cake?" returned nothing from A |
| ORD (B) | PASS | B's own order proposal confirmed: HN-0001 for Rs 3,000 with its own numbering, independent of A's HN-0001 |
| Observation | P3 | Dashboard "December revenue" shows Rs 3,000 for a Confirmed, unpaid order (it counts booked sales, not cash received); the label could mislead |
| AUTH-13/14 | PASS | B signed out cleanly |

Not done: signing back in as A to confirm A's records are unchanged (needs a password); backend tests already cover this (SEC-04 to 11).

## 12. Fixes applied (uncommitted; verified by automated tests only, not yet re-run on the device or production)
Correction: OFF-15 in section 9 was marked FAIL because no message appeared in my screenshot. The code does show an "Offline Mode" toast when sending offline, so treat that result as not confirmed. Check it by hand.

| Bug | Fix | Files |
|---|---|---|
| BUG-01 | Orders reject quantity ≤ 0, negative prices/advance and empty items (422/400) | `backend/app/schemas/__init__.py`, `services/business_service.py`, `routers/orders.py` |
| BUG-02 | Status moves are forward-only; Delivered and Cancelled are final; repeating a status does nothing; PATCH no longer overwrites a status change | `services/business_service.py`, `routers/orders.py` |
| BUG-03 | Catalogue match first (no more invented "Fudgy Brownies Box"), "Delivery"/colours not used as a customer name, budget is not a price, latest quantity wins ("actually make that 6"), unlisted products flagged as estimates, extra items in a message flagged, screenshots read through Gemini when it works and otherwise the owner is asked to paste text | `agents/intent.py`, `agents/coordinator.py` |
| BUG-04 | No payments on cancelled orders; app checks amount before closing and shows success/error | `business_service.py`, `order_detail_page.dart` |
| BUG-05 | Server and app reject negative stock, costs, prices and expenses, blank names and duplicate product names | schemas, `routers/inventory.py`, `routers/products.py`, `inventory_page.dart`, `pricing_calculator_page.dart` |
| BUG-07 | An executed action can no longer be rejected | `routers/agent.py` |
| BUG-08 | New answers for order/customer balance, product list, money pending, and "not found" for unknown customers and orders | `agents/intent.py`, `agents/coordinator.py` |
| BUG-10 | Duplicate cached orders hidden in the offline list | `orders_repository.dart` |
| BUG-11 | Rejected payments now show an error | `order_detail_page.dart` |
| BUG-12 | Invoice header uses the business name | `order_detail_page.dart` |
| Other | Home bell reports real low-stock / unpaid / pending counts; login tabs fit at large font; scanner shows the assistant's reason instead of a generic error and no longer silently creates a default order if approval fails | `dashboard_page.dart`, `auth_page.dart`, `smart_scanner_page.dart` |
| Model | Default Gemini model is now `gemini-3.5-flash-lite` | `backend/app/config.py`, `.env.example`, `README.md` |

New tests: `backend/tests/test_qa_regressions.py` (26 cases) and one inventory widget test. Results: `pytest` 113 passed / 1 skipped, `flutter test` 52 passed / 1 skipped, `flutter analyze` clean.

Not changed, on purpose: release signing (needs your own keystore), CORS origins (the Flutter web build's origin is unknown), the server-side confirmation on `/business/clear` (the app would need a matching change), the shortage warning when an order reserves more than is in stock (would change the order response), and (changed afterwards at the owner's request) "N pound" is now read as the size of one item: quantity stays 1 and the note says "Size: N lb"; a stated "per pound" price is multiplied by the pounds.

## 13. Final retest on device after the fixes (commit 66bd08d deployed on Vercel, new APK, bakery account)
Backend: `https://hunar-ai-jet.vercel.app/health` healthy; Gemini now answers (env var is `GOOGLE_API_KEY`, model `gemini-3.5-flash-lite`).

| ID | Result | Evidence |
|---|---|---|
| AI-09 products | PASS | Lists Brownie Box Rs 1,200 and Chocolate Cake Rs 2,500 |
| AI-07 / journey B balance | PASS | "Is order ki payment kitni baqi hai?" gives order HN-0001: total 5,000, received 5,000, fully paid |
| AI-15, AI-16 | PASS | "No customer named Zubaida Noor"; "couldn't find order HN-9999" |
| AI-07 pending from customers | PASS | Reports real unpaid total |
| AI free-form (Gemini) | PASS | Caption for chocolate cake and Roman Urdu small talk, grounded in the business name |
| SCAN-A | PASS | Customer not "Delivery"; Chocolate Cake x1, Rs 2,500, delivery, "Size: 2 lb" |
| SCAN-B | PASS | Chocolate Cake x2 = Rs 5,000 (budget 7,000 not used as price), Brownie Box flagged as separate order |
| SCAN-C, SCAN-D | PASS (flagged) | "Birthday Cake" and "Cupcakes" x6 shown as estimates with a warning; no branded product invented |
| SCAN-E | PASS | No payment recorded from a customer's claim |
| SCAN-01 screenshot | PASS | Gemini reads the image: Chocolate Cake x1, Size 2 lb, Rs 2,500 |
| AGENT-09, AGENT-08 | PASS | Decline creates nothing; confirming creates exactly one order (HN-0002) |
| ORD-17 | PASS | Delivered order cannot be cancelled ("A Delivered order cannot be changed to Cancelled."); Ready cannot move back to In Progress |
| FIN-05..08 | PASS | The payment sheet shows "Enter an amount above 0" and "More than the remaining Rs. 2,500"; Rs 1,000 recorded, balance Rs 1,500 |
| PROD-11 | PASS | Duplicate "chocolate cake" refused: "A product named 'chocolate cake' already exists." |
| INV-06 | PASS | Negative stock refused in the form ("Enter 0 or more") |
| PDF-02 | PASS | Invoice header shows "Sidra's Cakes" |
| DASH bell | PASS | Reports "1 item(s) low on stock, Rs 1500 unpaid, 1 order pending" |
| OFF-02 | PASS | Offline list shows HN-0001 and HN-0002 once each |
| OFF-15 | PASS | Offline chat send shows "Offline Mode, requires an internet connection" |
| UI-11 | PASS | Home at 1.6x font scale readable; login tab fixed in code (not re-tested on device) |
| PERF-09 | PASS | 100 tab switches: no crash, no ANR, about 99 MB memory |

Not re-tested this round (need a password or were already covered): login again and account B, large-font login screen on device, TalkBack, Urdu text rendering, 20-minute soak, offline order drafts (the app has no offline order creation).

Remaining known gaps: release APK still signed with the debug key; CORS is open; `/business/clear` has no server-side confirmation; (both of the cosmetic items previously listed here, the Home Orders tile and the red Rs 0 balance, were fixed and verified on device in the final pass).

### Verdict: READY WITH KNOWN NON-BLOCKING ISSUES
The core journey (create order, approve once, pay, invoice, deliver, restart) and the AI flow work on the real app. Remaining work is signing, hardening and a few cosmetic items.

### Addendum 6: last two cosmetic fixes verified on device (commit 78797d1, APK built 16:15)
- Home "Orders" tile now counts every non-cancelled order: shows 2 with HN-0001 (delivered) and HN-0002 (pending).
- Invoice "Balance Due": green for fully paid HN-0001 (Rs 0), red for HN-0002 (Rs 1,500 owed).

## 14. Full final pass for the Buildathon submission (emulator, release APK, production backend)
| Area | Result |
|---|---|
| Cold start | PASS: 1.5 s (`am start -W`), straight to the dashboard, session kept |
| Dashboard | PASS: Revenue 7,500 = 5,000 + 2,500 booked; profit 4,800 = sales minus cost estimates; Unpaid 1,500; every shortcut and tile opens the right screen |
| Finance | PASS: Sales 7,500, cash 6,000, outstanding 1,500; expenses 800 and 200 add to 1,000; empty or negative expense refused |
| Customers | PASS: Fatima Ali shows 2 orders and Rs 1,500 due. **FAIL then fixed:** "maryam hassan" was accepted as a duplicate of "Maryam Hassan"; the backend now refuses it (needs deploy) |
| Shopping list, schedule, profile | PASS: manual item added; schedule shows load per day (Sat Dec 5 1/5); profile dialogs open |
| Scanner demo inquiry | PASS: Pineapple Cake x1, Size 2 lb, Saturday 6 PM, customer Ali Raza. The card now shows the assistant's "price is only an estimate" warning (app change, in the rebuilt APK) |
| Demo data button | Found: production refused all sample-data loading, so the "Load Demo Data" button on a fresh workspace would show an error. Now allowed only into a completely empty workspace, never resetting anything (needs deploy; tested with mocks) |
| Soak | PASS: 284 taps and swipes over 4 minutes, no crash, no ANR, 113 MB |
| Gemini | PASS: free-form chat and screenshot reading work on the live backend |

Automated: `flutter analyze` clean; `flutter test` all passed; `pytest` 117 passed, 1 skipped.

Test data left in the bakery QA account: an item "NegTest" with stock -5 g (created before validation existed; it shows in the shopping list), a duplicate customer row, and QA expenses. Use a fresh account for the live demo.
