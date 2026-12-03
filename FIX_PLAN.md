# Hunar AI — Fix Plan (proposal, nothing implemented)

Source: [QA_REPORT.md](QA_REPORT.md). Order is by impact on the Buildathon demo and on data safety. Each step is small, independent and can be reverted alone. No API contract, schema or Firestore layout changes are needed.

## Phase 0: Gemini access (no code, do first)
**Why:** BUG-03 happens because production falls back to the rule-based NLU when Gemini returns 403. Fixing access is the biggest win for the "genuine AI" criterion and the screenshot scanner (the fallback cannot read images at all).
- Create a new Gemini API key with the Generative Language API enabled; set `GOOGLE_API_KEY` in Vercel env; redeploy.
- Verify: `RUN_LIVE_GEMINI_TESTS=1 pytest -k live_gemini`, then re-run scanner messages A to E and the screenshot upload on device.
- Note: the key has never been in git (checked), keep it that way.

## Phase 1: Stop wrong answers when AI is unavailable (BUG-03, BUG-08)
Files: `backend/app/agents/intent.py`, `backend/app/agents/coordinator.py`
1. Never invent a product or price: if the product is not in the catalogue, return a clarification ("which product?") with no price, instead of a default catalogue name and Rs 2,000.
2. Do not use the word "Delivery" (or other delivery-method words) as a customer name.
3. "N pound" is weight, not quantity; read quantity only from "N cakes / N boxes / two cakes" patterns.
4. Handle multiple items in one message (cakes plus brownies); if unsure, ask.
5. If an image arrives and no vision model is available, say so and ask for typed text; do not return a made-up card.
6. Answers: add handlers for order balance ("baqi / balance" for a named order), "products I sell", "pending from customers", and a clear "no record found" for unknown customers or orders.
Tests to add (with your approval): one per scanner message A to E, plus the Roman Urdu balance question.

## Phase 2: Data integrity on the server (BUG-01, 02, 04, 05, 06, 07)
Files: `backend/app/schemas/__init__.py`, `backend/app/services/business_service.py`, `backend/app/routers/{orders,inventory,finance,products,customers,agent}.py`
1. **Input validation (schemas only):** `quantity > 0`, `unit_price >= 0`, `items` non-empty, non-empty names, amounts and stock `>= 0`, negative `PURCHASE` rejected. Return 422, matching how the app already treats errors.
2. **Status transitions (BUG-02):** allowed moves only forward (Confirmed to In Progress to Ready to Delivered) and anything to Cancelled except from Delivered or Cancelled; reject the rest with 400. This also stops double stock deduction and the wrongful release of other orders' reservations.
3. **Payments:** reject payments on Cancelled orders. Optional: accept an optional `client_id` on payments (like orders already do) so retries are idempotent.
4. **Reject endpoint:** refuse to reject an action whose status is `executed`.
5. **Shortage on order creation:** return a `warnings` list (or 400 behind a flag) when reserved quantity would exceed on-hand stock. Warning first; blocking later if you want.
6. **Duplicate product names:** case-insensitive check.
Risk: the offline sync push replays old operations; run it against the new validators before merging.

## Phase 3: App fixes (Flutter)
1. Inventory add/edit form: block negative stock (same pattern as the product form). Files under `lib/features/inventory`.
2. Rejected payment / failed offline chat send: show an error toast (the payment sheet and `assistant_page.dart`).
3. Offline orders list shows duplicates: investigate the local cache merge in `lib/core/database/local_database.dart` and the orders repository (likely pending plus synced copies both listed).
4. Invoice header: use the business name in `lib/features/orders/presentation/pages/order_detail_page.dart`.
5. Pricing calculator: reject negative costs.
6. Home bell: either link to the existing `/notifications` route or remove the fixed toast.
7. Login tab label clipped at large font (`auth_page.dart`).

## Phase 4: Ship hardening
1. Release signing config instead of the debug key (`android/app/build.gradle.kts:40`).
2. CORS: use the production allow-list that `main.py` already defines.
3. `POST /business/clear`: require a confirmation body flag server-side.
4. Optional: wrap approve and payment in a Firestore transaction to close the double-approve race.

## Verification after each phase
- `flutter analyze`, `flutter test`, `python -m pytest -v`.
- Re-run the two backend probes used in this QA (isolated mock Firestore) and expect the FAIL lines to turn PASS.
- Re-test on the emulator: scanner A to E, journey A, offline list, invoice header.
- Phases 1 and 2 need a Vercel deploy to take effect on the release app (the app defaults to the Vercel URL).

## Suggested order and effort
| Phase | Effort | Value |
|---|---|---|
| 0 Gemini key | 15 min | Highest |
| 2.1, 2.2 validation and transitions | 1 to 2 h | High (data safety) |
| 1 NLU fallback | 3 to 4 h | High (demo accuracy) |
| 3 App fixes | 2 to 3 h | Medium |
| 2.3 to 2.6, 4 | 2 h | Medium/Low |
