import os
import json
import re
import time
import datetime
import uuid
from collections import Counter
from typing import Dict, Any, List, Optional, Tuple

from app.config import settings
from app.firestore_db import FirestoreDB, utcnow_iso
from app.tools.registry import AgentToolRegistry
from app.schemas import AgentChatResponse, AgentActionProposal, ToolActivitySummary
from app.services.business_service import BusinessService
from app.agents import intent as nlu
from app.agents.intent import PKT, PIPELINE_STATUSES, REQUIREMENT_STATUSES
from app.timeutil import parse_aware

# After Gemini fails (no billing, quota, network) skip it for a while instead of paying a
# failed round trip on every message.
GEMINI_RETRY_SECONDS = 300
IMAGE_ONLY_PLACEHOLDER = "extract customer inquiry details from this screenshot"
_gemini_retry_at: float = 0.0

GENERIC_PRODUCT_WORDS = {"cake", "cakes", "box", "boxes", "deluxe", "order", "special", "fresh", "custom", "celebration", "baked", "home"}
NOT_A_NAME = {
    "cake", "cakes", "order", "urgent", "sham", "me", "direct", "mujhe", "aap", "hum", "hamein", "assalam",
    "hello", "thanks", "please", "customer", "walk", "birthday", "happy", "named", "name", "called",
    "is", "client", "naam", "delivery", "deliver", "pickup", "pick", "price", "decoration", "pink", "red",
    "blue", "green", "white", "yellow", "black", "gold", "advance", "budget", "tomorrow", "today", "kal",
    "aaj", "inquiry", "details", "rs", "pkr", "pound", "pounds",
}
# Words that are never part of a product description ("a", "pounds", "create", ...)
PRODUCT_STOPWORDS = {
    "my", "one", "two", "three", "four", "five", "six", "new", "create", "make", "name", "named", "is", "customer",
    "client", "me", "price", "pounds", "pound", "lbs", "lb", "kg", "piece", "pieces", "this", "that", "some", "any",
    "custom", "fresh", "special", "want", "need", "order", "bana", "do", "dein", "de",
    "mujhe", "i", "a", "an", "the", "please", "chahiye", "chahiay", "ek", "aik", "mera", "meri", "hamein",
}
# Words that can trail a captured name ("Ahmad of chocolate cake") but are not part of it
NAME_STOPWORDS = {
    "of", "for", "ne", "ko", "ka", "ki", "ke", "with", "and", "order", "cake", "cakes", "wants", "needs",
    "chahiye", "pound", "pounds", "lbs", "kg", "please", "on", "at", "by", "in", "from", "to", "the", "a",
    "an", "ordered", "has", "wala", "wali", "ne", "se",
}


class HunarCoordinatorAgent:

    def __init__(self, business_id: str = "default_business", db: Any = None, session_id: Optional[str] = None):
        self.business_id = business_id
        self.db = db
        self.session_id = session_id or self._create_or_get_session()
        self.tools = AgentToolRegistry(business_id=self.business_id, db=db, session_id=self.session_id)

    def _create_or_get_session(self) -> str:
        new_id = f"sess_{uuid.uuid4().hex[:8]}"
        FirestoreDB.save_document(self.business_id, "agent_sessions", new_id, {
            "id": new_id,
            "title": "Hunar Assistant Session",
            "created_at": utcnow_iso(),
            "updated_at": utcnow_iso()
        })
        return new_id

    def process_message(
        self,
        message: str,
        image_base64: Optional[str] = None,
        force_intent: Optional[str] = None
    ) -> AgentChatResponse:
        global _gemini_retry_at
        # Save user message to Firestore
        msg_id = f"msg_{uuid.uuid4().hex[:8]}"
        FirestoreDB.save_document(self.business_id, "agent_messages", msg_id, {
            "id": msg_id,
            "session_id": self.session_id,
            "sender": "user",
            "text": message,
            "created_at": utcnow_iso()
        })

        # A screenshot is turned into text first (needs Gemini vision). Without it the owner is told so,
        # instead of being shown an order card invented from nothing.
        from_image = False
        if image_base64 and (not message.strip() or message.strip().lower().startswith(IMAGE_ONLY_PLACEHOLDER)):
            text = self._transcribe_image(image_base64)
            if not text:
                response = AgentChatResponse(
                    session_id=self.session_id,
                    reply=("I can't read screenshots right now. Please type or paste the customer's message "
                           "(product, quantity, day) and I'll prepare the order."),
                    intent="IMAGE_UNREADABLE",
                    missing_information=["customer message text"],
                    suggestions=["Paste the message", "Show me today's orders"]
                )
                self._save_assistant_reply(response)
                return response
            message, from_image = text, True
            if force_intent == "ORDER_PROPOSAL" and nlu.classify(message, catalog_words=self._catalog_words()).intent != "ORDER_PROPOSAL":
                response = AgentChatResponse(
                    session_id=self.session_id,
                    reply="That screenshot doesn't look like a customer order inquiry, so I haven't prepared an order.",
                    intent="NOT_AN_ORDER",
                    suggestions=["Paste the message", "Show me today's orders"]
                )
                self._save_assistant_reply(response)
                return response
            image_base64 = None  # already read; the text drives everything from here

        # Business questions and requests are answered by the data-grounded engine below.
        response = self._run_dynamic_agent(message, image_base64, force_intent=force_intent)

        # Only open-ended chat the engine has no rule for goes to Gemini. Its text can never
        # carry an action button, and recognised intents never pay for a Gemini round trip.
        if response.intent == "GENERAL_ASSISTANCE" and self._gemini_enabled():
            if time.monotonic() >= _gemini_retry_at:
                try:
                    response = self._run_gemini_agent(message, image_base64, fallback=response)
                except Exception as e:
                    _gemini_retry_at = time.monotonic() + GEMINI_RETRY_SECONDS
                    note = f"Gemini API returned: {e}. Processed transparently using local business reasoning engine."
                    print(f"[Gemini Agent Note] {note}")
                    response.warnings = (response.warnings or []) + [note]

        self._save_assistant_reply(response)
        return response

    def _transcribe_image(self, image_base64: str) -> Optional[str]:
        """Read the text of a chat screenshot with Gemini. None when Gemini is unavailable or finds no text."""
        global _gemini_retry_at
        if not self._gemini_enabled() or time.monotonic() < _gemini_retry_at:
            return None
        try:
            import base64
            from google import genai
            from google.genai import types
            raw = base64.b64decode(image_base64.split(",")[-1])
            mime = "image/png" if raw[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
            client = genai.Client(api_key=settings.GOOGLE_API_KEY)
            res = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=[
                    types.Part.from_bytes(data=raw, mime_type=mime),
                    "Transcribe the customer's chat messages in this screenshot exactly as written, "
                    "one message per line, in their original language. Output only the text. "
                    "If the image has no readable chat text, output exactly: NO_TEXT",
                ],
                config=types.GenerateContentConfig(temperature=0.0),
            )
            text = (res.text or "").strip()
            return None if not text or text.upper().startswith("NO_TEXT") else text
        except Exception as e:
            _gemini_retry_at = time.monotonic() + GEMINI_RETRY_SECONDS
            print(f"[Gemini Vision Note] {e}")
            return None

    @staticmethod
    def _gemini_enabled() -> bool:
        api_key = settings.GOOGLE_API_KEY or os.environ.get("GOOGLE_API_KEY")
        return bool(api_key) and not api_key.startswith("your_")

    def _save_assistant_reply(self, response: AgentChatResponse):
        msg_id = f"msg_{uuid.uuid4().hex[:8]}"
        FirestoreDB.save_document(self.business_id, "agent_messages", msg_id, {
            "id": msg_id,
            "session_id": self.session_id,
            "sender": "assistant",
            "text": response.reply,
            "card_type": response.card_type,
            "card_data": json.dumps(response.card_data) if response.card_data else None,
            "created_at": utcnow_iso()
        })

    def _business_snapshot(self) -> str:
        """Short factual context so Gemini's free-form answers stay grounded in real data."""
        profile = FirestoreDB.get_business_profile(self.business_id)
        orders = [o for o in FirestoreDB.list_documents(self.business_id, "orders") if o.get("status") in PIPELINE_STATUSES]
        lines = [f"Business: {profile.get('business_name', 'My Business')} ({profile.get('business_type', 'home business')}). "
                 f"Orders in pipeline: {len(orders)}."]
        for o in sorted(orders, key=lambda x: str(x.get("deadline", "")))[:8]:
            lines.append(f"- {o.get('order_number')} {o.get('customer_name')} Rs.{float(o.get('total_amount', 0)):,.0f} {o.get('status')}")
        return "\n".join(lines)

    def _run_gemini_agent(
        self,
        message: str,
        image_base64: Optional[str] = None,
        fallback: Optional[AgentChatResponse] = None
    ) -> AgentChatResponse:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GOOGLE_API_KEY)

        system_instruction = (
            "You are Hunar AI - a warm, concise personal business assistant for Pakistani home-based "
            "entrepreneurs (bakers, tailors, crafters). You understand English, Urdu and Roman Urdu; "
            "reply in the language the owner used. Answer in at most 3 short sentences. "
            "You cannot create orders or record payments in this reply and must never claim you did: "
            "if the owner wants that, tell them to describe the order (customer, product, quantity, day) "
            "or the payment (who paid and how much). Use only the business facts below; never invent numbers.\n\n"
            + self._business_snapshot()
        )

        contents: List[Any] = []
        if image_base64:
            import base64
            clean_b64 = image_base64.split(",")[-1] if "," in image_base64 else image_base64
            contents.append(types.Part.from_bytes(data=base64.b64decode(clean_b64), mime_type="image/jpeg"))
        contents.append(message)

        gemini_res = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(system_instruction=system_instruction, temperature=0.2)
        )
        text = (gemini_res.text or "").strip()
        base = fallback or self._run_dynamic_agent(message, image_base64)
        if not text:
            return base
        return base.model_copy(update={"reply": text})

    # ------------------------------------------------------------------------------
    # Understanding -> action
    # ------------------------------------------------------------------------------

    def _catalog_words(self) -> List[str]:
        words: List[str] = []
        for p in FirestoreDB.list_documents(self.business_id, "products"):
            words += [w for w in nlu.normalize(p.get("name", "")).split() if w not in GENERIC_PRODUCT_WORDS and len(w) > 3]
        return words

    def _activity(self) -> List[ToolActivitySummary]:
        return [ToolActivitySummary(tool_name=t["tool_name"], summary=t["summary"]) for t in self.tools.executed_tools]

    def _run_dynamic_agent(
        self,
        message: str,
        image_base64: Optional[str] = None,
        force_intent: Optional[str] = None
    ) -> AgentChatResponse:
        understanding = nlu.classify(message, has_image=image_base64 is not None, catalog_words=self._catalog_words())
        intent = force_intent or understanding.intent

        if intent == "PAYMENT_PROPOSAL":
            return self._dispatch_extracted_data({"intent": "PAYMENT_PROPOSAL"}, message)

        if intent == "PAYMENT_DETAILS_NEEDED":
            return AgentChatResponse(
                session_id=self.session_id,
                reply="Sure - tell me who paid and how much, for example: 'Ayesha ne 2000 advance diya'. I'll prepare the payment record for you to confirm.",
                intent="PAYMENT_DETAILS_NEEDED",
                missing_information=["customer", "amount"],
                suggestions=["Ayesha ne 2000 advance diya", "Mera pending payment kya hai?"]
            )

        if intent == "ORDER_PROPOSAL":
            return self._dispatch_extracted_data(
                {"intent": "ORDER_PROPOSAL", "advance_payment": understanding.advance_amount}, message
            )

        if intent in ("ORDERS_QUERY", "ORDERS_REQUIREMENTS"):
            not_found = self._unknown_reference(message)
            if not_found:
                return not_found

        if intent in ("ORDERS_QUERY", "SHOPPING_LIST", "ORDERS_REQUIREMENTS"):
            wants_orders = intent in ("ORDERS_QUERY", "ORDERS_REQUIREMENTS")
            wants_requirements = intent in ("SHOPPING_LIST", "ORDERS_REQUIREMENTS")
            return self._answer_orders_and_requirements(message, intent, wants_orders, wants_requirements)

        if intent == "FINANCE_CHECK":
            return self._answer_finance(message)

        if intent == "PRODUCTS_QUERY":
            return self._answer_products()

        if intent == "SCHEDULE_CHECK":
            return self._answer_schedule()

        if intent == "INVENTORY_CHECK":
            return self._answer_inventory()

        if intent == "PRICING_CALCULATION":
            return self._answer_pricing(message)

        if intent == "THANKS":
            return AgentChatResponse(
                session_id=self.session_id,
                reply="You're welcome! Let me know whenever you need anything for your business.",
                intent="THANKS",
                suggestions=["Show me today's orders", "Mera pending payment kya hai?"]
            )

        if intent == "GREETING":
            reply = (
                "Assalam o Alaikum! 🌸 I am your Hunar AI personal business manager.\n\n"
                "I can help you:\n"
                "• Turn WhatsApp inquiries and screenshots into confirmed orders\n"
                "• Check today's scheduled orders and capacity\n"
                "• Record payments and draft gentle WhatsApp reminders\n"
                "• Generate smart shopping lists for recipes and stock\n\n"
                "What would you like to check today?"
            )
            return AgentChatResponse(
                session_id=self.session_id,
                reply=reply,
                intent="GREETING",
                suggestions=["Show me today's orders", "Mera pending payment kya hai?", "Shopping list"]
            )

        # Fallback general response
        reply = (
            "I'm here to help manage your business! You can ask me:\n"
            "• 'Show me today's orders'\n"
            "• 'Mera pending payment kya hai?'\n"
            "• 'Kal ke orders ke liye kya khareedna hoga?'\n"
            "Or paste any customer inquiry message to extract order details."
        )
        return AgentChatResponse(
            session_id=self.session_id,
            reply=reply,
            intent="GENERAL_ASSISTANCE",
            suggestions=["Show me today's orders", "Mera pending payment kya hai?", "Scan order"]
        )

    # --- read-only answers (never carry an action button) ---

    @staticmethod
    def _deadline_local(order: Dict[str, Any]) -> Optional[datetime.datetime]:
        d = parse_aware(order.get("deadline"))
        return d.astimezone(PKT) if d is not None else None

    @classmethod
    def _fmt_due(cls, order: Dict[str, Any]) -> str:
        d = cls._deadline_local(order)
        return d.strftime("%a %d %b, %I:%M %p") if d else "no date"

    def _answer_orders_and_requirements(self, message: str, intent: str, wants_orders: bool, wants_requirements: bool) -> AgentChatResponse:
        now = datetime.datetime.now(PKT)
        window = nlu.parse_timeframe(message, now)
        live = [o for o in FirestoreDB.list_documents(self.business_id, "orders") if o.get("status") != "Cancelled"]

        if window:
            label, start, end = window
            scope = [o for o in live if (d := self._deadline_local(o)) is not None and start <= d < end]
            when = f"on {label}" if label not in ("today", "tomorrow", "this week", "next week") else label
            where = f"due {when}"
        else:
            scope = [o for o in live if o.get("status", "New") in PIPELINE_STATUSES]
            where = "in your pipeline"
        scope.sort(key=lambda o: str(self._deadline_local(o) or ""))
        self.tools._log_tool_call(
            "get_pipeline_orders", {"scope": where}, [o.get("order_number") for o in scope],
            f"Checked orders {where}: {len(scope)} found"
        )

        parts: List[str] = []
        card_type: Optional[str] = None
        card_data: Optional[Dict[str, Any]] = None

        if wants_orders:
            if not scope:
                text = f"You have no orders {where}."
                upcoming = sorted(
                    [o for o in live if o.get("status", "New") in PIPELINE_STATUSES],
                    key=lambda o: str(self._deadline_local(o) or "")
                )
                if window and upcoming:
                    nxt = upcoming[0]
                    text += f" You have {len(upcoming)} order(s) in your pipeline - the next is #{nxt.get('order_number')} for {nxt.get('customer_name')} ({self._fmt_due(nxt)})."
                elif not window:
                    text += " Paste a customer inquiry or tap the scan icon to record an order."
                parts.append(text)
            else:
                breakdown = ", ".join(f"{n} {s}" for s, n in Counter(o.get("status", "New") for o in scope).most_common())
                lines = [f"You have {len(scope)} order(s) {where} ({breakdown}):"]
                for o in scope[:6]:
                    lines.append(
                        f"• #{o.get('order_number', 'HN')}: {o.get('customer_name', 'Customer')} — "
                        f"Rs. {float(o.get('total_amount', 0.0)):,.0f} · {o.get('status', 'Active')} · Due {self._fmt_due(o)}"
                    )
                if len(scope) > 6:
                    lines.append(f"...and {len(scope) - 6} more.")
                parts.append("\n".join(lines))

        if wants_requirements:
            req_orders = [o for o in scope if o.get("status") in REQUIREMENT_STATUSES]
            computed = BusinessService.compute_material_requirements(self.business_id, req_orders)
            items = computed["items"]
            shortages = [i for i in items if i["shortage_quantity"] > 0]
            total_cost = sum(float(i["estimated_cost"]) for i in shortages)
            self.tools._log_tool_call(
                "calculate_material_requirements", {"orders": len(req_orders)}, {"items": len(items)},
                f"Calculated materials for {len(req_orders)} confirmed order(s): {len(items)} material(s), {len(shortages)} short"
            )

            if not req_orders:
                parts.append(f"None of your orders {where} are Confirmed or In Progress yet, so there are no material requirements to buy for.")
            elif not items:
                parts.append(
                    f"I can't calculate ingredients for your {len(req_orders)} order(s) {where}: they are custom items with no saved recipe, "
                    "so there is nothing to total up automatically."
                )
            else:
                lines = [f"Materials needed for your {len(req_orders)} confirmed order(s) {where}:"]
                for it in items[:8]:
                    short = float(it["shortage_quantity"])
                    status = f"short by {short:g} {it['unit']}" if short > 0 else "in stock ✓"
                    lines.append(f"• {it['material_name']}: need {float(it['required_quantity']):g} {it['unit']} (have {float(it['available_quantity']):g}) — {status}")
                if len(items) > 8:
                    lines.append(f"...and {len(items) - 8} more materials.")
                if shortages:
                    lines.append(f"You need to buy {len(shortages)} item(s) (est. Rs. {total_cost:,.0f}).")
                else:
                    lines.append("Everything you need is already in stock.")
                if computed["orders_without_recipe"]:
                    lines.append(f"Note: {computed['orders_without_recipe']} order(s) are custom items without a saved recipe, so they are not included.")
                parts.append("\n".join(lines))
                card_type = "ShoppingListCard"
                card_data = {"items": items, "estimated_total_cost": total_cost, "orders_count": len(req_orders)}

        return AgentChatResponse(
            session_id=self.session_id,
            reply="\n\n".join(parts),
            intent=intent,
            card_type=card_type,
            card_data=card_data,
            executed_tools=self._activity(),
            suggestions=["View Orders Tab", "Check today's priorities", "Record payment"]
        )

    def _find_order_for_message(self, message: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """The order the owner is talking about: an order number, a customer's name, or 'this order'."""
        orders = [o for o in FirestoreDB.list_documents(self.business_id, "orders") if o.get("status") != "Cancelled"]
        ref = re.search(r"\bHN[-\s]?(\d+)\b", message, re.IGNORECASE)
        if ref:
            wanted = int(ref.group(1))
            for o in orders:
                m = re.search(r"(\d+)$", str(o.get("order_number", "")))
                if m and int(m.group(1)) == wanted:
                    return o, None
            return None, f"HN-{wanted:04d}"
        for c in FirestoreDB.list_documents(self.business_id, "customers"):
            first = (c.get("name", "").split() or [""])[0].lower()
            if len(first) >= 3 and re.search(rf"\b{re.escape(first)}\b", message.lower()):
                theirs = [o for o in orders if nlu.names_match(c.get("name", ""), o.get("customer_name", ""))]
                if theirs:
                    return max(theirs, key=lambda o: str(o.get("created_at", ""))), None
        return None, None

    def _answer_finance(self, message: str = "") -> AgentChatResponse:
        all_orders = FirestoreDB.list_documents(self.business_id, "orders")
        live = [o for o in all_orders if o.get("status") != "Cancelled"]

        specific = nlu.has(nlu.normalize(message), "order", "orders", "balance", "baqi", "remaining") if message else False
        order, missing_ref = self._find_order_for_message(message) if message else (None, None)
        if missing_ref:
            return AgentChatResponse(
                session_id=self.session_id,
                reply=f"I couldn't find order {missing_ref}. Check the number on the Orders tab.",
                intent="FINANCE_CHECK",
                suggestions=["Show orders", "Mera pending payment kya hai?"]
            )
        if order is None and specific and nlu.has(nlu.normalize(message), "is order", "this order", "iss order", "is ka", "us order") and live:
            order = max(live, key=lambda o: str(o.get("created_at", "")))
        if order is not None:
            total = float(order.get("total_amount", 0.0))
            paid = float(order.get("paid_amount", 0.0))
            remaining = float(order.get("remaining_balance", max(0.0, total - paid)))
            self.tools._log_tool_call("get_order_balance", {"order": order.get("order_number")}, {"remaining": remaining},
                                      f"Balance for {order.get('order_number')}: Rs. {remaining:,.0f} remaining")
            tail = "It is fully paid." if remaining <= 0 else f"Rs. {remaining:,.0f} is still to be collected."
            return AgentChatResponse(
                session_id=self.session_id,
                reply=(f"Order {order.get('order_number')} for {order.get('customer_name')}: total Rs. {total:,.0f}, "
                       f"received Rs. {paid:,.0f}. {tail}"),
                intent="FINANCE_CHECK",
                executed_tools=self._activity(),
                suggestions=["Record a payment", "Draft payment reminder", "Show orders"]
            )

        unpaid_orders = [o for o in live if float(o.get("remaining_balance", 0.0)) > 0]
        total_unpaid = sum(float(o.get("remaining_balance", 0.0)) for o in unpaid_orders)
        total_revenue = sum(float(o.get("paid_amount", 0.0)) for o in all_orders)

        if total_unpaid > 0:
            reply = f"You have Rs. {total_unpaid:,.0f} pending in unpaid balances across {len(unpaid_orders)} order(s). Total collected revenue so far is Rs. {total_revenue:,.0f}."
        else:
            reply = f"You have no outstanding payments! All active orders are paid. Total collected revenue is Rs. {total_revenue:,.0f}."

        return AgentChatResponse(
            session_id=self.session_id,
            reply=reply,
            intent="FINANCE_CHECK",
            suggestions=["View Finance Tab", "Draft payment reminder", "Show orders"]
        )

    def _answer_products(self) -> AgentChatResponse:
        products = sorted(FirestoreDB.list_documents(self.business_id, "products"), key=lambda p: str(p.get("name", "")))
        self.tools._log_tool_call("list_products", {}, [p.get("name") for p in products], f"Catalogue checked: {len(products)} product(s)")
        if not products:
            reply = "You haven't added any products yet. Add them under Business > Products & Recipes so I can quote orders."
        else:
            lines = [f"You sell {len(products)} product(s):"]
            lines += [f"• {p.get('name')} — Rs. {float(p.get('selling_price', 0.0)):,.0f}" for p in products[:12]]
            if len(products) > 12:
                lines.append(f"...and {len(products) - 12} more.")
            reply = "\n".join(lines)
        return AgentChatResponse(
            session_id=self.session_id,
            reply=reply,
            intent="PRODUCTS_QUERY",
            executed_tools=self._activity(),
            suggestions=["Show me today's orders", "Mera pending payment kya hai?"]
        )

    def _unknown_reference(self, message: str) -> Optional[AgentChatResponse]:
        """'Show order HN-9999' / 'orders of Zubaida' when nothing like that exists: say so, do not list others."""
        ref = re.search(r"\bHN[-\s]?(\d+)\b", message, re.IGNORECASE)
        if ref:
            order, missing = self._find_order_for_message(message)
            if order is None:
                return AgentChatResponse(
                    session_id=self.session_id,
                    reply=f"I couldn't find order HN-{int(ref.group(1)):04d}. Check the number on the Orders tab.",
                    intent="ORDERS_QUERY", suggestions=["Show me today's orders"]
                )
            return None
        m = re.search(r"\b(?:orders?\s+(?:of|for|from)|of|for)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b", message)
        if m:
            name = m.group(1)
            if name.lower() in NOT_A_NAME or name.lower() in nlu.WEEKDAYS or name.lower() in nlu.MONTHS:
                return None
            customers = FirestoreDB.list_documents(self.business_id, "customers")
            orders = FirestoreDB.list_documents(self.business_id, "orders")
            known = any(nlu.names_match(name, c.get("name", "")) for c in customers) or \
                any(nlu.names_match(name, o.get("customer_name", "")) for o in orders)
            if not known:
                return AgentChatResponse(
                    session_id=self.session_id,
                    reply=f"I couldn't find any customer named {name}, so there are no orders to show.",
                    intent="ORDERS_QUERY", suggestions=["Show me today's orders"]
                )
            theirs = [o for o in orders if nlu.names_match(name, o.get("customer_name", "")) and o.get("status") != "Cancelled"]
            lines = [f"{name} has {len(theirs)} order(s):"] + [
                f"• #{o.get('order_number')}: Rs. {float(o.get('total_amount', 0.0)):,.0f} · {o.get('status')} · Due {self._fmt_due(o)}"
                for o in theirs[:6]
            ]
            return AgentChatResponse(session_id=self.session_id, reply="\n".join(lines), intent="ORDERS_QUERY",
                                     suggestions=["Show me today's orders"])
        return None

    def _answer_schedule(self) -> AgentChatResponse:
        upcoming = self.tools.get_upcoming_orders(3)
        orders_count = upcoming.get("count", 0)
        lines = [f"You currently have {orders_count} orders scheduled over the next 3 days."]
        for o in upcoming.get("orders", [])[:6]:
            lines.append(f"• #{o['order_number']}: {o['customer']} — {o['deadline']} ({o['status']})")
        return AgentChatResponse(
            session_id=self.session_id,
            reply="\n".join(lines),
            intent="SCHEDULE_CHECK",
            executed_tools=self._activity(),
            suggestions=["View full schedule", "Check today's priorities"]
        )

    def _answer_inventory(self) -> AgentChatResponse:
        inv = self.tools.get_inventory()
        low = self.tools.get_low_stock_items()
        if not inv["count"]:
            reply = "You haven't added any inventory items yet. Add your ingredients or materials under Business → Inventory."
        elif not low["count"]:
            reply = f"All {inv['count']} tracked items are above their minimum stock levels."
        else:
            lines = [f"{low['count']} of {inv['count']} items are running low:"]
            for i in low["low_stock_items"][:8]:
                lines.append(f"• {i['name']}: {i['available']:g} {i['unit']} left (minimum {i['threshold']:g})")
            lines.append("Ask me for your shopping list to see what to buy.")
            reply = "\n".join(lines)
        return AgentChatResponse(
            session_id=self.session_id,
            reply=reply,
            intent="INVENTORY_CHECK",
            executed_tools=self._activity(),
            suggestions=["Check ingredients shopping list", "Show me today's orders"]
        )

    def _answer_pricing(self, message: str) -> AgentChatResponse:
        low = message.lower()
        margin_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent|pct)", low)
        margin = float(margin_match.group(1)) if margin_match else 40.0
        numbers = [float(n.replace(",", "")) for n, tail in re.findall(r"(\d+(?:,\d{3})*(?:\.\d+)?)(\s*%|\s*percent|\s*pct)?", low) if not tail.strip()]
        if not numbers or margin >= 95:
            return AgentChatResponse(
                session_id=self.session_id,
                reply="Tell me your total cost and the margin you want, for example: 'Calculate price for 2500 cost with 40% margin'.",
                intent="PRICING_CALCULATION",
                missing_information=["cost"],
                suggestions=["Calculate price for 2500 cost 40% margin"]
            )
        calc = self.tools.calculate_selling_price(ingredients_cost=numbers[0], desired_margin_percent=margin)
        reply = (
            f"For a cost of Rs. {calc['total_cost']:,.0f} and a {margin:g}% margin, sell at Rs. {calc['rounded_price']:,.0f} "
            f"(profit about Rs. {calc['estimated_profit']:,.0f})."
        )
        return AgentChatResponse(
            session_id=self.session_id,
            reply=reply,
            intent="PRICING_CALCULATION",
            card_type="PricingCard",
            card_data=calc,
            executed_tools=self._activity(),
            suggestions=["Show me today's orders", "Mera pending payment kya hai?"]
        )

    # --- proposals (the only responses that carry a confirm button) ---

    def _dispatch_extracted_data(self, data: Dict[str, Any], raw_message: str) -> AgentChatResponse:
        intent = data.get("intent", "GENERAL_ASSISTANCE")

        if intent == "PAYMENT_PROPOSAL":
            amt = float(data.get("amount") or self._extract_amount(raw_message) or 0.0)
            cust_name = data.get("customer_name") or self._extract_customer_name(raw_message)

            def remaining_of(o: Dict[str, Any]) -> float:
                return float(o.get("remaining_balance", float(o.get("total_amount", 0.0)) - float(o.get("paid_amount", 0.0))))

            all_orders = [o for o in FirestoreDB.list_documents(self.business_id, "orders") if o.get("status") != "Cancelled"]
            all_orders.sort(key=lambda o: str(o.get("created_at", "")), reverse=True)
            open_orders = [o for o in all_orders if remaining_of(o) > 0.01]

            order = None
            guessed = False
            order_match = re.search(r'HN-\d+', raw_message, re.IGNORECASE)
            if order_match:
                order = next((o for o in all_orders if o.get("order_number", "").lower() == order_match.group(0).lower()), None)
            if not order and cust_name:
                self.tools.find_customer(cust_name)
                order = next((o for o in open_orders if nlu.names_match(cust_name, o.get("customer_name", ""))), None)
                if not order and any(nlu.names_match(cust_name, o.get("customer_name", "")) for o in all_orders):
                    return AgentChatResponse(
                        session_id=self.session_id,
                        reply=f"{cust_name}'s orders are already fully paid, so there is no balance to record a payment against.",
                        intent="PAYMENT_PROPOSAL",
                        suggestions=["Mera pending payment kya hai?", "View orders"]
                    )
                if not order:
                    return AgentChatResponse(
                        session_id=self.session_id,
                        reply=f"I could not find an order for '{cust_name}' to record Rs. {amt:,.0f} against. Check the name, or mention the order number (e.g. HN-0001).",
                        intent="PAYMENT_PROPOSAL",
                        suggestions=["Show me today's orders", "View orders"]
                    )
            if not order and open_orders:
                order = open_orders[0]
                guessed = True

            if not order:
                return AgentChatResponse(
                    session_id=self.session_id,
                    reply=f"I could not find an unpaid order to apply this payment of Rs. {amt:,.0f}. Please record or scan an order first.",
                    intent="PAYMENT_PROPOSAL",
                    suggestions=["Scan new order", "View orders"]
                )

            proposal_res = self.tools.propose_payment_record(
                order_number_or_customer=order.get("order_number"),
                amount=amt,
                payment_method="Cash",
                notes=f"Recorded payment for {order.get('customer_name')}"
            )
            if proposal_res.get("status") == "error" or "proposal_id" not in proposal_res:
                return AgentChatResponse(
                    session_id=self.session_id,
                    reply=f"I couldn't prepare that payment: {proposal_res.get('message', 'unknown problem')} (Order {order.get('order_number')} for {order.get('customer_name')}.)",
                    intent="PAYMENT_PROPOSAL",
                    executed_tools=self._activity(),
                    suggestions=["Mera pending payment kya hai?", "View orders"]
                )
            payload = proposal_res.get("payload", {})
            intro = (
                f"No customer name was mentioned, so I picked your most recent unpaid order ({order.get('order_number')} for {order.get('customer_name')}). Please check it before confirming. "
                if guessed else
                f"I found {order.get('customer_name')}'s order ({order.get('order_number')}). "
            )
            reply = (
                f"{intro}I have prepared a payment proposal of Rs. {amt:,.0f}. "
                f"Remaining balance will be Rs. {payload.get('remaining_after', 0):,.0f}. "
                f"Please confirm to record."
            )
            return AgentChatResponse(
                session_id=self.session_id,
                reply=reply,
                intent="PAYMENT_PROPOSAL",
                card_type="PaymentCard",
                card_data=payload,
                executed_tools=self._activity(),
                pending_action=AgentActionProposal(
                    id=proposal_res["proposal_id"],
                    action_type="RECORD_PAYMENT",
                    status="pending",
                    summary=proposal_res["summary"],
                    payload=payload,
                    supporting_calculations=payload,
                    warnings=proposal_res.get("warnings"),
                    created_at=datetime.datetime.now(datetime.timezone.utc)
                ),
                suggestions=["Confirm payment record", "Edit amount", "Cancel"]
            )

        elif intent == "SHOPPING_LIST":
            return self._answer_orders_and_requirements(raw_message, "SHOPPING_LIST", False, True)

        elif intent == "ORDER_PROPOSAL":
            found_customer = data.get("customer_name") or self._extract_customer_name(raw_message)
            cust_name = found_customer or "Walk-in Customer"
            prod_name = data.get("product_name") or self._extract_product_name(
                raw_message, exclude=set(nlu.normalize(found_customer or "").split())
            )
            qty = float(data.get("quantity") or self._extract_quantity(raw_message) or 1.0)
            customization = data.get("customization") or self._extract_customization(raw_message)
            # "2 pound cake" is one cake that weighs 2 lb: the weight goes in the note, not the quantity
            size = nlu.extract_size(raw_message)
            if size and not data.get("customization"):
                size_text = f"Size: {size[0]:g} {size[1]}"
                customization = size_text if customization == "Standard order specifications" else f"{size_text}, {customization}"
            # Only use a due date/time the message actually states - never invent one.
            due_date, due_time = nlu.extract_deadline_parts(raw_message)
            deadline_str = data.get("deadline_iso")
            if not deadline_str and due_date and due_time:
                deadline_str = datetime.datetime(
                    due_date.year, due_date.month, due_date.day, due_time[0], due_time[1], tzinfo=PKT
                ).isoformat()
            missing = [] if deadline_str else (
                (["due date"] if not due_date else []) + (["due time"] if not due_time else [])
            )
            delivery_method = data.get("delivery_method") or ("Delivery" if any(w in raw_message.lower() for w in ["deliver", "delivery", "drop", "rider", "bhejna", "pahuncha"]) else "Pickup")
            advance = float(data.get("advance_payment") or 0.0)

            products = FirestoreDB.list_documents(self.business_id, "products")
            prod = next((p for p in products if prod_name.lower() in p.get("name", "").lower()), None)
            extra_notes: List[str] = []
            same_first = [c.get("name") for c in FirestoreDB.list_documents(self.business_id, "customers")
                          if len(cust_name.split()) == 1 and (c.get("name", "").split() or [""])[0].lower() == cust_name.lower()]
            if len(same_first) > 1:
                extra_notes.append(f"You have more than one {cust_name} ({', '.join(same_first[:3])}). Please say the full name so the order goes to the right person.")
            matches = self._catalog_matches(raw_message)
            others = [(p, q) for p, q in matches if prod is None or p.get("name") != prod.get("name")]
            if prod is not None and len(matches) > 1 and not data.get("quantity"):
                qty = next((q for p, q in matches if p.get("name") == prod.get("name")), qty)
            if prod is not None and others:
                listed = ", ".join(f"{q:g} × {p.get('name')}" for p, q in others)
                extra_notes.append(f"Your message also mentions {listed}. I can prepare one item per order, so create that as a separate order.")


            if prod:
                selling_price = float(prod.get("selling_price", 3000.0)) * qty
                prod_title = prod.get("name")
            else:
                profile = FirestoreDB.get_business_profile(self.business_id)
                margin = float(profile.get("default_margin", 40.0)) / 100.0
                cost_estimate = 1200.0 * qty
                selling_price = round(cost_estimate / (1.0 - margin), -1)
                prod_title = prod_name

            # A price the owner states always wins over the catalogue/estimate
            stated = nlu.extract_price(raw_message)
            if stated:
                selling_price = stated.amount * qty * (size[0] if size else 1.0) if stated.per_unit else stated.amount
            # Cost per unit for profit tracking: the catalogue cost, else the price less the default margin
            default_margin = float(FirestoreDB.get_business_profile(self.business_id).get("default_margin", 40.0)) / 100.0
            unit_cost = float(prod.get("estimated_cost", 0.0)) if prod else (selling_price / qty) * (1.0 - default_margin)

            if prod is None and not stated:
                extra_notes.append(f"'{prod_title}' is not in your products, so Rs. {selling_price:,.0f} is only an estimate from your default margin. Please check the price.")

            if deadline_str:
                self.tools.check_production_capacity(deadline_str)
            if prod:
                self.tools.check_required_materials(prod.get("name"), qty)

            proposal = self.tools.propose_order_creation(
                customer_name=cust_name,
                product_name=prod_title,
                quantity=qty,
                deadline_str=deadline_str,
                customization=customization,
                delivery_method=delivery_method,
                quoted_price=selling_price / qty,
                advance_payment=min(advance, selling_price),
                deadline_hint=due_date.isoformat() if due_date and not deadline_str else None,
                estimated_unit_cost=unit_cost
            )

            if deadline_str:
                due_sentence = f"Due {datetime.datetime.fromisoformat(deadline_str).strftime('%A %d %b, %I:%M %p')}."
            else:
                needed = "due date and time" if len(missing) == 2 else missing[0]
                due_sentence = f"You haven't told me the {needed}, so please set it on the card before confirming."

            warnings = (proposal.get("warnings") or []) + extra_notes
            checks = (
                "Heads-up: " + " ".join(warnings)
                if warnings else
                (("Ingredients and kitchen slot verified." if deadline_str else "Ingredients verified.") if prod
                 else "No saved recipe for this item, so ingredients weren't checked.")
            )
            reply = (
                f"I reviewed the order inquiry for {qty:g} × {prod_title} for {cust_name}. "
                f"{'Price' if stated else 'Quoted price'} is Rs. {selling_price:,.0f}{' as you said' if stated else ''} ({delivery_method}). "
                f"{due_sentence} {checks}"
            )

            return AgentChatResponse(
                session_id=self.session_id,
                reply=reply,
                intent="ORDER_PROPOSAL",
                card_type="OrderDraftCard",
                card_data=proposal["payload"],
                executed_tools=self._activity(),
                missing_information=missing or None,
                pending_action=AgentActionProposal(
                    id=proposal["proposal_id"],
                    action_type="CREATE_ORDER",
                    status="pending",
                    summary=proposal["summary"],
                    payload=proposal["payload"],
                    supporting_calculations=proposal["payload"],
                    warnings=warnings or None,
                    created_at=datetime.datetime.now(datetime.timezone.utc)
                ),
                suggestions=["Confirm & save order", "Adjust price", "Cancel"]
            )

        return AgentChatResponse(
            session_id=self.session_id,
            reply="How can I assist your business operations today?",
            intent="GENERAL_ASSISTANCE",
            suggestions=["Review orders", "Record payment", "Check inventory"]
        )

    # --- DYNAMIC EXTRACTION HELPERS ---

    # Words that can follow a first name without being a surname ("Fatima ke liye", "Fatima chocolate cake")
    NOT_A_SURNAME = {
        "liye", "lie", "hai", "hain", "hay", "bana", "banao", "banana", "dein", "dena", "den", "karo", "karna",
        "chahiye", "chahiay", "chaiye", "need", "wants", "wanted", "would", "like", "please", "kindly", "has",
        "had", "ordered", "paid", "pay", "payment", "advance", "order", "orders", "cake", "cakes", "cupcake",
        "cupcakes", "brownie", "brownies", "price", "with", "and", "the", "for", "from", "pickup", "delivery",
        "tomorrow", "today", "wala", "wali", "baqi", "balance", "account", "bhai", "baji", "kal", "aaj", "parson",
    }

    def _looks_like_surname(self, word: str) -> bool:
        if not word or not word.isalpha() or len(word) < 3:
            return False
        blocked = (NAME_STOPWORDS | NOT_A_NAME | PRODUCT_STOPWORDS | self.NOT_A_SURNAME | GENERIC_PRODUCT_WORDS
                   | set(nlu.WEEKDAYS) | set(nlu.MONTHS) | set(nlu.NUMBER_WORDS) | set(nlu.PRODUCT_WORDS)
                   | set(nlu.FLAVOR_WORDS) | set(self._catalog_words()))
        return word not in blocked

    def _extract_customer_name(self, text: str) -> Optional[str]:
        tokens = nlu.normalize(text).split()
        customers = FirestoreDB.list_documents(self.business_id, "customers")

        # 1. A saved customer whose WHOLE name is in the message ("Fatima Ali ka order")
        whole = [c for c in customers
                 if len(nlu.normalize(c.get("name", "")).split()) >= 2
                 and all(w in tokens for w in nlu.normalize(c.get("name", "")).split())]
        if whole:
            return max(whole, key=lambda c: len(c.get("name", ""))).get("name", "").strip()

        # 2. A saved customer's first name. If a different surname follows ("Fatima Zahra"), that is a
        #    different person, not the saved "Fatima Ali".
        seen_first_names = set()
        for c in customers:
            full_name = c.get("name", "").strip()
            first_name = full_name.split()[0].lower() if full_name else ""
            if len(first_name) < 3 or first_name in seen_first_names or first_name not in tokens:
                continue
            seen_first_names.add(first_name)
            i = tokens.index(first_name)
            following = tokens[i + 1] if i + 1 < len(tokens) else ""
            if self._looks_like_surname(following):
                return f"{first_name.capitalize()} {following.capitalize()}"
            same_first = [x for x in customers if (x.get("name", "").split() or [""])[0].lower() == first_name]
            if len(same_first) == 1:
                return full_name
            return first_name.capitalize()  # several people share this first name: do not pick one for the owner

        def clean(candidate: str) -> Optional[str]:
            """Drop trailing filler ('Ahmad of' -> 'Ahmad') and reject non-names."""
            words = candidate.split()
            def filler(w: str) -> bool:
                w = w.lower()
                return (w in NAME_STOPWORDS or w in nlu.WEEKDAYS or w in nlu.MONTHS
                        or w in nlu.PRODUCT_WORDS or w in nlu.FLAVOR_WORDS)
            while words and filler(words[-1]):
                words.pop()
            if not words or any(w.lower() in NOT_A_NAME or filler(w) for w in words):
                return None
            return " ".join(w.capitalize() for w in words)

        # Explicit markers: "Customer: Ali Raza", "client named Ahmad", "with name Asma", "naam Sara"
        match = re.search(
            r"\b(?:customer|client|name|named|naam|called|bhai|baji)\b\s*[:\-]?\s*"
            r"(?:(?:name|named|naam|is|called)\b\s*[:\-]?\s*)*([A-Za-z]+(?:\s+[A-Za-z]+)?)",
            text, re.IGNORECASE
        )
        if match:
            name = clean(match.group(1).strip())
            if name:
                return name

        # "make an order for Esha, strawberry cake" / "order of Ahmad"
        match = re.search(r"\border\s+(?:for|of)\s+([A-Za-z]+(?:\s+[A-Za-z]+)?)", text, re.IGNORECASE)
        if match:
            name = clean(match.group(1).strip())
            if name:
                return name

        match = re.search(r'\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?:ne|ko|ka|ki|ke|has|paid|ordered|wants)\b', text)
        if match:
            name = clean(match.group(1).strip())
            if name:
                return name

        match = re.search(r'Happy\s+Birthday\s+([A-Za-z]+)', text, re.IGNORECASE)
        if match:
            return match.group(1).capitalize()

        return None

    @staticmethod
    def _stem(word: str) -> str:
        return word[:-2] if word.endswith("es") and len(word) > 4 else (word[:-1] if word.endswith("s") and len(word) > 3 else word)

    def _catalog_matches(self, text: str) -> List[Tuple[Dict[str, Any], float]]:
        """Catalogue products named in the message, in the order they appear, each with its quantity."""
        tokens = [self._stem(t) for t in nlu.normalize(text).split()]
        found: List[Tuple[int, Dict[str, Any], float]] = []
        for p in FirestoreDB.list_documents(self.business_id, "products"):
            keys = [self._stem(w) for w in nlu.normalize(p.get("name", "")).split()
                    if w not in GENERIC_PRODUCT_WORDS and len(w) > 3 and not w.isdigit()]
            positions = [i for i, t in enumerate(tokens) if t in keys]
            if not positions:
                continue
            pos = positions[0]
            qty = 1.0
            for back in range(1, 4):  # "two chocolate cakes", "1 brownie box"
                if pos - back < 0:
                    break
                w = tokens[pos - back]
                if w in nlu.NUMBER_WORDS:
                    qty = float(nlu.NUMBER_WORDS[w]); break
                if re.fullmatch(r"\d{1,3}(?:\.\d+)?", w):
                    qty = float(w); break
            found.append((pos, p, qty))
        found.sort(key=lambda x: x[0])
        return [(p, q) for _, p, q in found]

    def _extract_product_name(self, text: str, exclude: Any = ()) -> str:
        text_lower = text.lower()

        # 1. Well-known flavours, tolerant of typos ("stawbeery" -> Strawberry). A flavour title the
        #    business does not sell must not hide a real catalogue product ("Fudgy Brownies Box" vs "Brownie Box").
        flavor = nlu.detect_flavor(text)
        if flavor:
            catalogue = [str(p.get("name", "")).lower() for p in FirestoreDB.list_documents(self.business_id, "products")]
            if any(flavor.lower() in name for name in catalogue):
                return flavor
            matches = self._catalog_matches(text)
            if matches:
                return matches[0][0].get("name")
            # Do not dress a plain "cupcakes"/"brownies" up as a branded product the owner never listed
            generic = {"Nutella Cupcakes Box": ("nutella", "Cupcakes"), "Fudgy Brownies Box": ("fudgy", "Brownies")}
            if flavor in generic and generic[flavor][0] not in text_lower:
                return generic[flavor][1]
            return flavor

        # 2. Check catalog products using distinctive non-generic keywords
        db_products = FirestoreDB.list_documents(self.business_id, "products")
        tokens = nlu.normalize(text).split()
        for p in db_products:
            keywords = [w for w in nlu.normalize(p.get("name", "")).split() if w not in GENERIC_PRODUCT_WORDS and len(w) > 3]
            if any(k in tokens for k in keywords):
                return p.get("name")

        # 3. Describe the cake from the words just before "cake": "frozen themed cake" -> Frozen Themed Cake,
        #    leaving out filler, quantities, days and the customer's own name.
        tokens = nlu.normalize(text).split()
        for i, tok in enumerate(tokens):
            if tok not in ("cake", "cakes"):
                continue
            words: List[str] = []
            j = i - 1
            while j >= 0 and len(words) < 2:
                w = tokens[j]
                if (not w.isalpha() or w in PRODUCT_STOPWORDS or w in NAME_STOPWORDS or w in nlu.WEEKDAYS
                        or w in nlu.MONTHS or w in exclude):
                    break
                words.insert(0, w)
                j -= 1
            if words:
                return " ".join(w.capitalize() for w in words) + " Cake"
            break

        if "suit" in text_lower or "kurti" in text_lower or "dress" in text_lower:
            return "Custom Tailored Suit"
        if "cake" in text_lower:
            return "Custom Cake"
        return "Custom Order"

    def _extract_quantity(self, text: str) -> float:
        return nlu.extract_quantity(text) or 1.0

    def _extract_amount(self, text: str) -> Optional[float]:
        return nlu.extract_amount(text)

    def _extract_customization(self, text: str) -> str:
        notes = []
        match = re.search(r'(?:cake pe|text|likhna|write)\s*[:\-]?\s*["\']?([^"\',.\n]+)["\']?', text, re.IGNORECASE)
        if match:
            notes.append(f"Text: '{match.group(1).strip()}'")

        match = re.search(r'([a-z]+)\s+theme', text, re.IGNORECASE)
        if match:
            notes.append(f"{match.group(1).capitalize()} theme")

        if "less sweet" in text.lower():
            notes.append("Less sweet")
        if "eggless" in text.lower():
            notes.append("Eggless")

        return ", ".join(notes) if notes else "Standard order specifications"

    def _extract_deadline_iso(self, text: str) -> str:
        return nlu.extract_deadline(text).isoformat()
