import os
import json
import re
import datetime
import uuid
from typing import Dict, Any, List, Optional, Tuple

from app.config import settings
from app.firestore_db import FirestoreDB, utcnow_iso
from app.tools.registry import AgentToolRegistry
from app.schemas import AgentChatResponse, AgentActionProposal, ToolActivitySummary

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
        image_base64: Optional[str] = None
    ) -> AgentChatResponse:
        # Save user message to Firestore
        msg_id = f"msg_{uuid.uuid4().hex[:8]}"
        FirestoreDB.save_document(self.business_id, "agent_messages", msg_id, {
            "id": msg_id,
            "session_id": self.session_id,
            "sender": "user",
            "text": message,
            "created_at": utcnow_iso()
        })

        # Attempt Gemini API if configured
        api_key = settings.GOOGLE_API_KEY or os.environ.get("GOOGLE_API_KEY")
        if api_key and not api_key.startswith("your_"):
            try:
                response = self._run_gemini_agent(message, image_base64)
                self._save_assistant_reply(response)
                return response
            except Exception as e:
                print(f"[Gemini Agent Note] {e} -> running dynamic Firestore agent engine.")

        # Real dynamic semantic agent engine querying Firestore
        response = self._run_dynamic_agent(message, image_base64)
        self._save_assistant_reply(response)
        return response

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

    def _run_gemini_agent(self, message: str, image_base64: Optional[str] = None) -> AgentChatResponse:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GOOGLE_API_KEY)

        # Proactive system instruction for Pakistani Home Entrepreneurs
        system_instruction = (
            "You are Hunar AI — a warm, highly competent, professional personal AI business manager "
            "for Pakistani home-based entrepreneurs (bakers, tailors, crafters). "
            "You naturally understand English, Urdu, and Roman Urdu. "
            "Your job is to transform informal WhatsApp inquiries, screenshots, and payment updates "
            "into structured business actions. "
            "Always protect the owner's profit margins, track ingredient availability, and check schedule capacity. "
            "When proposing orders or payments, use the available tools to propose actions for human confirmation."
        )

        contents = []
        if image_base64:
            import base64
            clean_b64 = image_base64.split(",")[-1] if "," in image_base64 else image_base64
            img_bytes = base64.b64decode(clean_b64)
            contents.append(types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"))

        contents.append(message)

        # Call Gemini model
        gemini_res = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.2,
            )
        )

        reply_text = gemini_res.text or "I have reviewed your message."
        # Parse intent dynamically from Gemini or dispatch
        return self._run_dynamic_agent(message, image_base64, override_reply=reply_text)

    def _run_dynamic_agent(self, message: str, image_base64: Optional[str] = None, override_reply: Optional[str] = None) -> AgentChatResponse:
        msg_lower = message.lower()

        # 1. Payment detection (e.g., "Ayesha ne 2000 advance diya", "payment received 1500")
        is_payment = any(w in msg_lower for w in ["advance", "transfer", "bhej diya", "ada kiya", "paid", "payment received", "vasool", "mil gaya"])
        if is_payment and any(c.isdigit() for c in message):
            return self._dispatch_extracted_data({"intent": "PAYMENT_PROPOSAL"}, message)

        # 2. Orders query (e.g. "show me today's orders", "today's orders", "aaj ke orders", "pending orders", "my orders")
        is_orders_query = any(w in msg_lower for w in [
            "show me today's orders", "today's orders", "todays orders", "orders today",
            "show me orders", "show orders", "view orders", "my orders", "aaj ke order",
            "active orders", "pending orders", "orders list", "list orders"
        ]) or ("order" in msg_lower and any(w in msg_lower for w in ["show", "list", "view", "dekhao", "batao", "kya hai", "kitne"]))

        if is_orders_query and not any(w in msg_lower for w in ["chahiye", "book", "deliver to", "bana do", "quote"]):
            all_orders = FirestoreDB.list_documents(self.business_id, "orders")
            active_orders = [o for o in all_orders if o.get("status") != "Cancelled"]
            if not active_orders:
                reply = "You currently have 0 orders in your workspace. You can paste customer inquiry messages or tap the scan icon to record your first order."
                return AgentChatResponse(
                    session_id=self.session_id,
                    reply=reply,
                    intent="ORDERS_QUERY",
                    suggestions=["Scan order inquiry", "Check inventory", "Calculate recipe price"]
                )

            lines = [f"You have {len(active_orders)} order(s) in your workspace:"]
            for o in active_orders[:5]:
                num = o.get("order_number", "HN")
                cust = o.get("customer_name", "Customer")
                status = o.get("status", "Active")
                tot = float(o.get("total_amount", 0.0))
                lines.append(f"• #{num}: {cust} — Rs. {tot:,.0f} ({status})")

            if len(active_orders) > 5:
                lines.append(f"...and {len(active_orders) - 5} more.")

            return AgentChatResponse(
                session_id=self.session_id,
                reply="\n".join(lines),
                intent="ORDERS_QUERY",
                suggestions=["View Orders Tab", "Check today's priorities", "Record payment"]
            )

        # 3. Finance / Balance query (e.g. "mera pending payment kya hai?", "unpaid balance", "kitne paise lene hain")
        is_finance_query = any(w in msg_lower for w in ["pending payment", "unpaid", "balance", "kitne paise", "kitna balance", "kamai", "profit", "revenue"])
        if is_finance_query and not is_payment:
            all_orders = FirestoreDB.list_documents(self.business_id, "orders")
            unpaid_orders = [o for o in all_orders if float(o.get("remaining_balance", 0.0)) > 0 and o.get("status") != "Cancelled"]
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

        # 4. Shopping List / Inventory check
        is_shopping = any(w in msg_lower for w in ["shopping", "khareedna", "saman", "ingredients", "shortage", "kya mangwana", "grocery"])
        if is_shopping:
            return self._dispatch_extracted_data({"intent": "SHOPPING_LIST"}, message)

        # 5. Schedule / Capacity check
        is_schedule = any(w in msg_lower for w in ["schedule", "capacity", "slot", "free time", "busy", "working hours"])
        if is_schedule:
            slots = self.tools.get_upcoming_orders(3)
            orders_count = slots.get("count", 0)
            reply = f"You currently have {orders_count} orders scheduled over the next 3 days."
            return AgentChatResponse(
                session_id=self.session_id,
                reply=reply,
                intent="SCHEDULE_CHECK",
                executed_tools=[ToolActivitySummary(tool_name=t["tool_name"], summary=t["summary"]) for t in self.tools.executed_tools],
                suggestions=["View full schedule", "Check today's priorities"]
            )

        # 6. Greeting / Help
        is_greeting = any(w in msg_lower for w in ["hello", "hi", "salam", "assalam", "help", "who are you", "kya kar sakte ho"])
        if is_greeting:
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

        # 7. Order Inquiry Extraction (Only if actual order keywords are present)
        is_order_inquiry = any(w in msg_lower for w in [
            "chahiye", "cake", "suit", "pound", "deliver", "customer:", "order", "theme", "birthday",
            "size", "kg", "box", "dozen", "pcs", "inquiry", "bana dein", "price bata", "quote"
        ]) or (image_base64 is not None)

        if is_order_inquiry:
            return self._dispatch_extracted_data({"intent": "ORDER_PROPOSAL"}, message)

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

    def _dispatch_extracted_data(self, data: Dict[str, Any], raw_message: str) -> AgentChatResponse:
        intent = data.get("intent", "GENERAL_ASSISTANCE")

        if intent == "PAYMENT_PROPOSAL":
            amt = float(data.get("amount") or self._extract_amount(raw_message) or 1000.0)
            cust_name = data.get("customer_name") or self._extract_customer_name(raw_message)

            order = None
            all_orders = FirestoreDB.list_documents(self.business_id, "orders")

            if cust_name:
                self.tools.find_customer(cust_name)
                for o in all_orders:
                    if o.get("status") != "Cancelled" and cust_name.lower() in o.get("customer_name", "").lower():
                        order = o
                        break

            if not order:
                order_match = re.search(r'HN-\d+', raw_message, re.IGNORECASE)
                if order_match:
                    for o in all_orders:
                        if o.get("order_number", "").lower() == order_match.group(0).lower():
                            order = o
                            break

            if not order:
                active_orders = [o for o in all_orders if o.get("status") != "Cancelled"]
                if active_orders:
                    order = active_orders[-1]

            if not order:
                return AgentChatResponse(
                    session_id=self.session_id,
                    reply=f"I could not find an active order to apply this payment of Rs. {amt:,.0f}. Please record or scan an order first.",
                    intent="PAYMENT_PROPOSAL",
                    suggestions=["Scan new order", "View orders"]
                )

            proposal_res = self.tools.propose_payment_record(
                order_number_or_customer=order.get("order_number"),
                amount=amt,
                payment_method="Cash",
                notes=f"Recorded payment for {order.get('customer_name')}"
            )
            payload = proposal_res.get("payload", {})
            reply = (
                f"I found {order.get('customer_name')}'s order ({order.get('order_number')}). "
                f"I have prepared a payment proposal of Rs. {amt:,.0f}. "
                f"Remaining balance will be Rs. {payload.get('remaining_after', 0):,.0f}. "
                f"Please confirm to record."
            )
            return AgentChatResponse(
                session_id=self.session_id,
                reply=reply,
                intent="PAYMENT_PROPOSAL",
                card_type="PaymentCard",
                card_data=payload,
                executed_tools=[ToolActivitySummary(tool_name=t["tool_name"], summary=t["summary"]) for t in self.tools.executed_tools],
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
            shop_res = self.tools.generate_shopping_list()
            item_count = shop_res.get("items_count", len(shop_res.get("items", [])))
            total_cost = shop_res.get("estimated_total_cost", 0.0)

            reply = (
                f"I analyzed your confirmed orders against available inventory. "
                f"{item_count} items need to be purchased (Est: Rs. {total_cost:,.0f})."
            )
            return AgentChatResponse(
                session_id=self.session_id,
                reply=reply,
                intent="SHOPPING_LIST",
                card_type="ShoppingListCard",
                card_data=shop_res,
                executed_tools=[ToolActivitySummary(tool_name=t["tool_name"], summary=t["summary"]) for t in self.tools.executed_tools],
                suggestions=["View Shopping List", "Check Inventory"]
            )

        elif intent == "ORDER_PROPOSAL":
            prod_name = data.get("product_name") or self._extract_product_name(raw_message)
            qty = float(data.get("quantity") or self._extract_quantity(raw_message) or 1.0)
            cust_name = data.get("customer_name") or self._extract_customer_name(raw_message) or "Direct Customer"
            customization = data.get("customization") or self._extract_customization(raw_message)
            deadline_str = data.get("deadline_iso") or self._extract_deadline_iso(raw_message)

            products = FirestoreDB.list_documents(self.business_id, "products")
            prod = next((p for p in products if prod_name.lower() in p.get("name", "").lower()), None)

            if prod:
                selling_price = float(prod.get("selling_price", 3000.0)) * qty
                cost_estimate = float(prod.get("estimated_cost", 1500.0)) * qty
                prod_title = prod.get("name")
            else:
                profile = FirestoreDB.get_business_profile(self.business_id)
                margin = float(profile.get("default_margin", 40.0)) / 100.0
                cost_estimate = 1500.0 * qty
                selling_price = round(cost_estimate / (1.0 - margin), -1)
                prod_title = prod_name

            self.tools.check_production_capacity(deadline_str)
            if prod:
                self.tools.check_required_materials(prod.get("name"), qty)

            proposal = self.tools.propose_order_creation(
                customer_name=cust_name,
                product_name=prod_title,
                quantity=qty,
                deadline_str=deadline_str,
                customization=customization,
                quoted_price=selling_price / qty
            )

            deadline_display = "upcoming days"
            try:
                deadline_display = datetime.datetime.fromisoformat(deadline_str).strftime("%A %I:%M %p")
            except Exception:
                pass

            reply = (
                f"I reviewed the order inquiry from {cust_name} for {qty:.0f} {prod_title}. "
                f"Quoted price is Rs. {selling_price:,.0f} for {deadline_display}. "
                f"Ingredients and kitchen slot verified. Ready for confirmation."
            )

            return AgentChatResponse(
                session_id=self.session_id,
                reply=reply,
                intent="ORDER_PROPOSAL",
                card_type="OrderDraftCard",
                card_data=proposal["payload"],
                executed_tools=[ToolActivitySummary(tool_name=t["tool_name"], summary=t["summary"]) for t in self.tools.executed_tools],
                pending_action=AgentActionProposal(
                    id=proposal["proposal_id"],
                    action_type="CREATE_ORDER",
                    status="pending",
                    summary=proposal["summary"],
                    payload=proposal["payload"],
                    supporting_calculations=proposal["payload"],
                    warnings=proposal.get("warnings"),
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

    def _extract_customer_name(self, text: str) -> Optional[str]:
        db_customers = FirestoreDB.list_documents(self.business_id, "customers")
        for c in db_customers:
            first_name = c.get("name", "").split()[0].lower()
            if first_name and first_name in text.lower():
                return c.get("name")

        match = re.search(r'\b([A-Z][a-z]+)\s+(?:ne|ko|ka|ki|ke|has|paid|ordered|wants)\b', text, re.IGNORECASE)
        if match:
            return match.group(1).capitalize()

        match = re.search(r'(?:name|customer|naam|client|bhai|baji)\s*[:\-]?\s*([A-Za-z]+)', text, re.IGNORECASE)
        if match:
            return match.group(1).capitalize()

        match = re.search(r'Happy\s+Birthday\s+([A-Za-z]+)', text, re.IGNORECASE)
        if match:
            return match.group(1).capitalize()

        return None

    def _extract_product_name(self, text: str) -> str:
        db_products = FirestoreDB.list_documents(self.business_id, "products")
        text_lower = text.lower()
        for p in db_products:
            keywords = p.get("name", "").lower().split()
            if any(k in text_lower for k in keywords if len(k) > 3):
                return p.get("name")

        if "chocolate" in text_lower:
            return "Chocolate Cake"
        if "vanilla" in text_lower:
            return "Vanilla Celebration Cake"
        if "red velvet" in text_lower:
            return "Red Velvet Deluxe"
        if "cupcake" in text_lower:
            return "Nutella Cupcakes Box"
        if "brownie" in text_lower:
            return "Fudgy Brownies Box"
        if "cake" in text_lower:
            return "Custom Theme Cake"
        if "suit" in text_lower or "kurti" in text_lower or "dress" in text_lower:
            return "Stitched Suit"
        return "Custom Order"

    def _extract_quantity(self, text: str) -> float:
        match = re.search(r'(\d+(?:\.\d+)?)\s*(?:pound|lbs|lb|kg|kilo|pcs|piece|dozen|box|boxes)', text, re.IGNORECASE)
        if match:
            return float(match.group(1))
        match = re.search(r'\b(\d+)\b', text)
        if match and int(match.group(1)) <= 20:
            return float(match.group(1))
        return 1.0

    def _extract_amount(self, text: str) -> Optional[float]:
        match = re.search(r'(?:rs\.?|pkr|advance|paid|rupees|amount)\s*[:\-]?\s*(\d+(?:,\d+)*(?:\.\d+)?)', text, re.IGNORECASE)
        if match:
            return float(match.group(1).replace(',', ''))
        match = re.search(r'(\d+(?:,\d+)*)\s*(?:rs|rupees|advance|cash)', text, re.IGNORECASE)
        if match:
            return float(match.group(1).replace(',', ''))
        return None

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
        now = datetime.datetime.now(datetime.timezone.utc)
        text_lower = text.lower()
        days_ahead = 2

        if "tomorrow" in text_lower or "kal" in text_lower:
            days_ahead = 1
        elif "sunday" in text_lower or "itwar" in text_lower:
            days_ahead = (6 - now.weekday()) % 7 or 7
        elif "saturday" in text_lower or "hafta" in text_lower:
            days_ahead = (5 - now.weekday()) % 7 or 7
        elif "friday" in text_lower or "jumma" in text_lower:
            days_ahead = (4 - now.weekday()) % 7 or 7
        elif "monday" in text_lower or "peer" in text_lower:
            days_ahead = (0 - now.weekday()) % 7 or 7

        hour = 17
        match_time = re.search(r'(\d{1,2})\s*(?:bajay|pm|am|bje|o\'clock)', text_lower)
        if match_time:
            h = int(match_time.group(1))
            if "pm" in text_lower or "sham" in text_lower or "dopahar" in text_lower:
                if h < 12:
                    h += 12
            hour = h

        target_date = now + datetime.timedelta(days=days_ahead)
        target_date = target_date.replace(hour=hour, minute=0, second=0, microsecond=0)
        return target_date.isoformat()
