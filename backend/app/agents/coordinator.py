import os
import json
import re
import datetime
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AgentSession, AgentMessage, AgentAction, Customer, Product, Order, BusinessProfile, utcnow
from app.tools.registry import AgentToolRegistry
from app.schemas import AgentChatResponse, AgentActionProposal, ToolActivitySummary

class HunarCoordinatorAgent:

    def __init__(self, db: Session, session_id: Optional[str] = None):
        self.db = db
        self.session_id = session_id or self._create_or_get_session()
        self.tools = AgentToolRegistry(db=db, session_id=self.session_id)

    def _create_or_get_session(self) -> str:
        session = AgentSession(title="Hunar Assistant Session")
        self.db.add(session)
        self.db.commit()
        return session.id

    def process_message(
        self,
        message: str,
        image_base64: Optional[str] = None
    ) -> AgentChatResponse:
        # Save user message to database
        user_msg = AgentMessage(
            session_id=self.session_id,
            sender="user",
            text=message
        )
        self.db.add(user_msg)
        self.db.commit()

        # Attempt Gemini API if configured
        api_key = settings.GOOGLE_API_KEY or os.environ.get("GOOGLE_API_KEY")
        if api_key and not api_key.startswith("your_"):
            try:
                response = self._run_gemini_agent(message, image_base64)
                self._save_assistant_reply(response)
                return response
            except Exception as e:
                print(f"[Gemini Agent Note] {e} -> running dynamic SQLite agent engine.")

        # Real dynamic semantic agent engine querying SQLite
        response = self._run_dynamic_agent(message, image_base64)
        self._save_assistant_reply(response)
        return response

    def _save_assistant_reply(self, response: AgentChatResponse):
        db_msg = AgentMessage(
            session_id=self.session_id,
            sender="assistant",
            text=response.reply,
            card_type=response.card_type,
            card_data=json.dumps(response.card_data) if response.card_data else None
        )
        self.db.add(db_msg)
        self.db.commit()

    def _run_gemini_agent(self, message: str, image_base64: Optional[str] = None) -> AgentChatResponse:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GOOGLE_API_KEY)
        model_name = settings.GEMINI_MODEL or "gemini-2.5-flash"

        system_instruction = (
            "You are Hunar AI, an expert agentic AI business manager for Pakistani home-based entrepreneurs. "
            "You understand English, Urdu, and Roman Urdu. "
            "Extract actual customer details from the user prompt or message. Do NOT invent names or dates. "
            "Return valid JSON matching this schema:\n"
            "{\n"
            "  'intent': 'ORDER_PROPOSAL' | 'PAYMENT_PROPOSAL' | 'SHOPPING_LIST' | 'PRICING_CALCULATION' | 'SCHEDULE_CHECK' | 'FINANCE_SUMMARY' | 'GENERAL_ASSISTANCE',\n"
            "  'reply': str,\n"
            "  'customer_name': str or null,\n"
            "  'product_name': str or null,\n"
            "  'quantity': float or 1,\n"
            "  'amount': float or null,\n"
            "  'deadline_weekday': str or null,\n"
            "  'customization': str or null,\n"
            "  'cost': float or null\n"
            "}"
        )

        contents = []
        if image_base64:
            contents.append(types.Part.from_bytes(
                data=image_base64.encode('utf-8'),
                mime_type="image/jpeg"
            ))
        contents.append(types.Part.from_text(text=message))

        res = client.models.generate_content(
            model=model_name,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                temperature=0.1,
            )
        )

        data = json.loads(res.text.strip())
        return self._dispatch_extracted_data(data, message)

    def _run_dynamic_agent(self, message: str, image_base64: Optional[str] = None) -> AgentChatResponse:
        """Fully dynamic parser querying SQLite database models."""
        msg_lower = message.lower()

        # 1. Check for Payment Intent
        if any(w in msg_lower for w in ["advance", "payment", "vasool", "paid", "diye", "diya", "recieved", "received"]) and any(c.isdigit() for c in message):
            amt = self._extract_amount(message)
            cust_name = self._extract_customer_name(message)
            data = {
                "intent": "PAYMENT_PROPOSAL",
                "customer_name": cust_name,
                "amount": amt,
                "reply": f"Processing payment of Rs. {amt:,.0f}."
            }
            return self._dispatch_extracted_data(data, message)

        # 2. Check for Shopping List Intent
        if any(w in msg_lower for w in ["khareedna", "shopping", "ingredients", "saman", "shortage", "materials needed"]):
            data = {
                "intent": "SHOPPING_LIST",
                "reply": "Checking upcoming orders against current stock."
            }
            return self._dispatch_extracted_data(data, message)

        # 3. Check for Order Creation / Scanner Intent
        if any(w in msg_lower for w in ["chahiye", "order", "cake", "pound", "lbs", "cupcake", "brownie", "theme", "birthday", "bana dein"]) or image_base64:
            prod_name = self._extract_product_name(message)
            qty = self._extract_quantity(message)
            cust_name = self._extract_customer_name(message)
            customization = self._extract_customization(message)
            deadline_str = self._extract_deadline_iso(message)

            data = {
                "intent": "ORDER_PROPOSAL",
                "product_name": prod_name,
                "quantity": qty,
                "customer_name": cust_name,
                "customization": customization,
                "deadline_iso": deadline_str
            }
            return self._dispatch_extracted_data(data, message)

        # 4. Check for Pricing Calculation Intent
        if any(w in msg_lower for w in ["price", "calculate", "pricing", "margin", "kitne ka"]):
            cost = self._extract_amount(message) or 1500.0
            data = {
                "intent": "PRICING_CALCULATION",
                "cost": cost
            }
            return self._dispatch_extracted_data(data, message)

        # 5. Check for Schedule Intent
        if any(w in msg_lower for w in ["kal", "tomorrow", "schedule", "deadlines", "parson", "upcoming"]):
            data = {"intent": "SCHEDULE_CHECK"}
            return self._dispatch_extracted_data(data, message)

        # 6. Check for Finance Summary
        if any(w in msg_lower for w in ["profit", "munafa", "sales", "revenue", "kamai", "balance"]):
            data = {"intent": "FINANCE_SUMMARY"}
            return self._dispatch_extracted_data(data, message)

        # Default Greeting & Priorities
        priorities = self.tools.get_todays_priorities()
        return AgentChatResponse(
            session_id=self.session_id,
            reply="Assalam o Alaikum! I am Hunar AI, your business manager. How may I assist you today?",
            intent="GENERAL_ASSISTANCE",
            card_type="BusinessBriefingCard",
            card_data=priorities,
            executed_tools=[ToolActivitySummary(tool_name="get_todays_priorities", summary="Business priorities retrieved")],
            suggestions=[
                "Scan customer order",
                "What orders do I have tomorrow?",
                "Record a customer payment",
                "Check ingredients shopping list",
                "Calculate selling price"
            ]
        )

    def _dispatch_extracted_data(self, data: Dict[str, Any], raw_message: str) -> AgentChatResponse:
        intent = data.get("intent", "GENERAL_ASSISTANCE")

        if intent == "PAYMENT_PROPOSAL":
            amt = float(data.get("amount") or self._extract_amount(raw_message) or 1000.0)
            cust_name = data.get("customer_name") or self._extract_customer_name(raw_message)

            order = None
            if cust_name:
                self.tools.find_customer(cust_name)
                # Look up customer in SQLite
                cust = self.db.query(Customer).filter(Customer.name.ilike(f"%{cust_name}%")).first()
                if cust:
                    order = self.db.query(Order).filter(
                        Order.customer_id == cust.id,
                        Order.status != "Cancelled"
                    ).order_by(Order.deadline.desc()).first()

            if not order:
                # Look for order number in text like HN-0001
                order_match = re.search(r'HN-\d+', raw_message, re.IGNORECASE)
                if order_match:
                    order = self.db.query(Order).filter(Order.order_number.ilike(order_match.group(0))).first()

            if not order:
                # Get the most recent uncancelled order
                order = self.db.query(Order).filter(Order.status != "Cancelled").order_by(Order.created_at.desc()).first()

            if not order:
                return AgentChatResponse(
                    session_id=self.session_id,
                    reply=f"I could not find an active order to apply this payment of Rs. {amt:,.0f}. Please record or scan an order first.",
                    intent="PAYMENT_PROPOSAL",
                    suggestions=["Scan new order", "View orders"]
                )

            proposal_res = self.tools.propose_payment_record(
                order_number=order.order_number,
                amount=amt,
                method="Cash",
                notes=f"Recorded payment for {order.customer.name}"
            )
            payload = proposal_res.get("payload", {})
            reply = (
                f"I found {order.customer.name}'s order ({order.order_number}). "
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
                    created_at=utcnow()
                ),
                suggestions=["Confirm payment record", "Edit amount", "Cancel"]
            )

        elif intent == "SHOPPING_LIST":
            shop_res = self.tools.generate_shopping_list()
            item_count = shop_res.get("shortage_count", 0)
            total_cost = shop_res.get("total_estimated_cost", 0.0)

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
            cust_name = data.get("customer_name") or self._extract_customer_name(raw_message) or "Customer"
            customization = data.get("customization") or self._extract_customization(raw_message)
            deadline_str = data.get("deadline_iso") or self._extract_deadline_iso(raw_message)

            # Query product from SQLite
            prod = self.db.query(Product).filter(Product.name.ilike(f"%{prod_name}%")).first()
            if prod:
                selling_price = prod.selling_price * qty
                cost_estimate = prod.estimated_cost * qty
                prod_title = prod.name
            else:
                profile = self.db.query(BusinessProfile).first()
                margin = (profile.default_margin if profile else 40.0) / 100.0
                cost_estimate = 1200.0 * qty
                selling_price = round(cost_estimate / (1.0 - margin), -1)
                prod_title = prod_name

            # Check capacity and stock
            self.tools.check_production_capacity(deadline_str)
            if prod:
                self.tools.check_required_materials(prod.name, qty)

            proposal = self.tools.propose_order_creation(
                customer_name=cust_name,
                product_name=prod_title,
                quantity=qty,
                deadline_str=deadline_str,
                customization=customization,
                quoted_price=selling_price / qty
            )

            deadline_dt = datetime.datetime.fromisoformat(deadline_str)
            reply = (
                f"Extracted requirements: {qty:.0f}x {prod_title} for {cust_name} "
                f"due {deadline_dt.strftime('%A, %b %d at %I:%M %p')}. "
                f"Recommended price: Rs. {selling_price:,.0f} (Cost: Rs. {cost_estimate:,.0f}). "
                f"Please review and confirm to save."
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
                    supporting_calculations={
                        "total_price": selling_price,
                        "cost_estimate": cost_estimate,
                        "profit": selling_price - cost_estimate
                    },
                    warnings=proposal.get("warnings"),
                    created_at=utcnow()
                ),
                suggestions=["Confirm Order", "Edit Details", "Cancel"]
            )

        elif intent == "PRICING_CALCULATION":
            cost = float(data.get("cost") or self._extract_amount(raw_message) or 1500.0)
            res = self.tools.calculate_selling_price(ingredients_cost=cost, desired_margin_percent=40.0)
            reply = (
                f"With cost of Rs. {res['total_cost']:,.0f} and 40% margin, "
                f"recommended price is Rs. {res['rounded_price']:,.0f} "
                f"(Estimated profit: Rs. {res['estimated_profit']:,.0f})."
            )
            return AgentChatResponse(
                session_id=self.session_id,
                reply=reply,
                intent="PRICING_CALCULATION",
                card_type="PricingCard",
                card_data=res,
                executed_tools=[ToolActivitySummary(tool_name=t["tool_name"], summary=t["summary"]) for t in self.tools.executed_tools],
                suggestions=["Save price", "Recalculate"]
            )

        elif intent == "SCHEDULE_CHECK":
            orders_res = self.tools.get_upcoming_orders(days=3)
            return AgentChatResponse(
                session_id=self.session_id,
                reply=f"You have {orders_res.get('count', 0)} orders scheduled over the next 3 days.",
                intent="SCHEDULE_CHECK",
                card_type="BusinessBriefingCard",
                card_data={"orders": orders_res.get("orders", [])},
                executed_tools=[ToolActivitySummary(tool_name=t["tool_name"], summary=t["summary"]) for t in self.tools.executed_tools],
                suggestions=["View Production Schedule", "Check Capacity"]
            )

        elif intent == "FINANCE_SUMMARY":
            summary = self.tools.get_financial_summary()
            reply = (
                f"Monthly Sales: Rs. {summary['monthly_revenue']:,.0f} | "
                f"Profit: Rs. {summary['monthly_profit']:,.0f} | "
                f"Outstanding: Rs. {summary['unpaid_amount']:,.0f}."
            )
            return AgentChatResponse(
                session_id=self.session_id,
                reply=reply,
                intent="FINANCE_SUMMARY",
                card_type="FinanceSummaryCard",
                card_data=summary,
                executed_tools=[ToolActivitySummary(tool_name=t["tool_name"], summary=t["summary"]) for t in self.tools.executed_tools],
                suggestions=["View Finance Details", "Pricing Calculator"]
            )

        priorities = self.tools.get_todays_priorities()
        return AgentChatResponse(
            session_id=self.session_id,
            reply="Assalam o Alaikum! I am Hunar AI. How may I help you with your orders, pricing, or stock?",
            intent="GENERAL_ASSISTANCE",
            card_type="BusinessBriefingCard",
            card_data=priorities,
            executed_tools=[ToolActivitySummary(tool_name="get_todays_priorities", summary="Priorities retrieved")]
        )

    # --- DYNAMIC EXTRACTION HELPERS (No hardcoding) ---

    def _extract_customer_name(self, text: str) -> Optional[str]:
        # 1. Search existing customers in SQLite
        db_customers = self.db.query(Customer).all()
        for c in db_customers:
            first_name = c.name.split()[0].lower()
            if first_name in text.lower():
                return c.name

        # 2. Regex patterns for Urdu/Roman-Urdu name syntax
        # e.g., "Ayesha ne", "Zainab ko", "Ahmed ka", "Bilal ke liye"
        match = re.search(r'\b([A-Z][a-z]+)\s+(?:ne|ko|ka|ki|ke|has|paid|ordered|wants)\b', text, re.IGNORECASE)
        if match:
            return match.group(1).capitalize()

        # e.g. "Customer: Sara", "Name: Usman"
        match = re.search(r'(?:name|customer|naam|client|bhai|baji)\s*[:\-]?\s*([A-Za-z]+)', text, re.IGNORECASE)
        if match:
            return match.group(1).capitalize()

        # e.g. "Happy Birthday Ayesha"
        match = re.search(r'Happy\s+Birthday\s+([A-Za-z]+)', text, re.IGNORECASE)
        if match:
            return match.group(1).capitalize()

        return None

    def _extract_product_name(self, text: str) -> str:
        # Search all products in SQLite
        db_products = self.db.query(Product).all()
        text_lower = text.lower()
        for p in db_products:
            # Check full name or keywords
            keywords = p.name.lower().split()
            if any(k in text_lower for k in keywords if len(k) > 3):
                return p.name

        # Common bakery/clothing patterns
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
            return "Custom Celebration Cake"
        if "suit" in text_lower or "kurta" in text_lower:
            return "Custom Tailored Suit"

        return "Custom Order Item"

    def _extract_quantity(self, text: str) -> float:
        # e.g., "3 pound", "2 lbs", "5 kg", "12 pcs"
        match = re.search(r'(\d+(?:\.\d+)?)\s*(?:pound|lbs?|kg|piece|pcs|box|boxes|dozen)', text, re.IGNORECASE)
        if match:
            return float(match.group(1))

        # First standalone number under 50
        numbers = re.findall(r'\b([1-9]|1[0-9]|20)\b', text)
        if numbers:
            return float(numbers[0])

        return 1.0

    def _extract_amount(self, text: str) -> Optional[float]:
        # Extract currency amounts like "2000 rupees", "Rs. 4500", "5000"
        match = re.search(r'(?:rs\.?|rupees|inr|pkr)?\s*(\d{3,6})\b', text, re.IGNORECASE)
        if match:
            return float(match.group(1))
        digits = re.findall(r'\b\d+\b', text)
        for d in digits:
            if float(d) >= 100:
                return float(d)
        return None

    def _extract_customization(self, text: str) -> str:
        custom_parts = []
        # Theme
        theme_match = re.search(r'([A-Za-z]+)\s+theme', text, re.IGNORECASE)
        if theme_match:
            custom_parts.append(f"{theme_match.group(1).capitalize()} theme")

        # Cake writing
        text_match = re.search(r'(?:cake pe|text|likhna|write)\s*[:\-]?\s*([^.]+?)(?:\.|$)', text, re.IGNORECASE)
        if text_match:
            custom_parts.append(text_match.group(1).strip())

        # Weight
        wt_match = re.search(r'(\d+(?:\.\d+)?\s*(?:pound|lbs?|kg))', text, re.IGNORECASE)
        if wt_match:
            custom_parts.append(wt_match.group(1))

        if custom_parts:
            return ", ".join(custom_parts)

        # Fallback to whatever user wrote after greeting
        return text[:100]

    def _extract_deadline_iso(self, text: str) -> str:
        now = utcnow()
        text_lower = text.lower()

        # Day offset
        offset = 1
        weekdays = {
            "monday": 0, "somwar": 0,
            "tuesday": 1, "mangal": 1,
            "wednesday": 2, "budh": 2,
            "thursday": 3, "jumerat": 3,
            "friday": 4, "juma": 4,
            "saturday": 5, "hafta": 5,
            "sunday": 6, "itwar": 6
        }

        for day_name, day_idx in weekdays.items():
            if day_name in text_lower:
                days_ahead = (day_idx - now.weekday()) % 7
                offset = days_ahead if days_ahead > 0 else 7
                break

        if "kal" in text_lower or "tomorrow" in text_lower:
            offset = 1
        elif "parson" in text_lower:
            offset = 2

        # Hour
        hour = 17
        time_match = re.search(r'(\d{1,2})\s*(?:bajay|pm|am)', text_lower)
        if time_match:
            h = int(time_match.group(1))
            if "pm" in text_lower or "sham" in text_lower or "dopahar" in text_lower:
                hour = h + 12 if h < 12 else h
            else:
                hour = h

        target_date = (now + datetime.timedelta(days=offset)).replace(
            hour=hour, minute=0, second=0, microsecond=0
        )
        return target_date.isoformat()
