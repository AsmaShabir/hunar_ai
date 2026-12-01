import datetime
import json
import uuid
from typing import Dict, Any, List, Optional
from app.firestore_db import FirestoreDB, utcnow_iso
from app.services.business_service import BusinessService
from app.schemas import PricingCalculationRequest
from app.agents.intent import names_match

class AgentToolRegistry:

    def __init__(self, business_id: str = "default_business", db: Any = None, session_id: Optional[str] = None):
        self.business_id = business_id
        self.db = db
        self.session_id = session_id
        self.executed_tools: List[Dict[str, Any]] = []

    def _log_tool_call(self, tool_name: str, tool_input: Any, tool_result: Any, summary: str):
        self.executed_tools.append({
            "tool_name": tool_name,
            "summary": summary,
            "status": "success"
        })
        log_id = f"log_{uuid.uuid4().hex[:8]}"
        FirestoreDB.save_document(self.business_id, "agent_logs", log_id, {
            "id": log_id,
            "session_id": self.session_id,
            "tool_name": tool_name,
            "tool_input": json.dumps(tool_input) if isinstance(tool_input, (dict, list)) else str(tool_input),
            "tool_result": json.dumps(tool_result)[:1000] if isinstance(tool_result, (dict, list)) else str(tool_result)[:1000],
            "summary": summary,
            "created_at": utcnow_iso()
        })

    # --- ORDER TOOLS ---

    def find_customer(self, query: str) -> Dict[str, Any]:
        """Find customer by name or phone."""
        customers = FirestoreDB.list_documents(self.business_id, "customers")
        q_lower = query.lower()
        matched = []
        for c in customers:
            if names_match(query, c.get("name", "")) or q_lower in (c.get("phone_optional") or "").lower():
                matched.append({
                    "id": c.get("id"),
                    "name": c.get("name"),
                    "phone": c.get("phone_optional"),
                    "notes": c.get("notes")
                })

        summary = f"Found {len(matched)} customer(s) matching '{query}'" if matched else f"No customer found for '{query}'"
        self._log_tool_call("find_customer", {"query": query}, matched, summary)
        return {"count": len(matched), "customers": matched}

    def get_product_details(self, product_name: str) -> Dict[str, Any]:
        """Look up product details and pricing in the catalogue."""
        products = FirestoreDB.list_documents(self.business_id, "products")
        p_lower = product_name.lower()
        product = None
        for p in products:
            if p_lower in p.get("name", "").lower():
                product = p
                break

        if not product:
            res = {"found": False, "message": f"Product '{product_name}' not found in catalogue."}
            self._log_tool_call("get_product_details", {"product_name": product_name}, res, f"Product '{product_name}' not found")
            return res

        materials = [
            {"name": m.get("material_name", "Material"), "qty": m.get("required_quantity", 1), "unit": m.get("unit", "units")}
            for m in product.get("materials", [])
        ]
        res = {
            "found": True,
            "id": product.get("id"),
            "name": product.get("name"),
            "selling_price": float(product.get("selling_price", 0.0)),
            "estimated_cost": float(product.get("estimated_cost", 0.0)),
            "production_minutes": int(product.get("production_minutes", 120)),
            "materials": materials
        }
        self._log_tool_call("get_product_details", {"product_name": product_name}, res, f"Product catalogue checked: {product.get('name')} (Rs. {res['selling_price']:,.0f})")
        return res

    def get_upcoming_orders(self, days: int = 7) -> Dict[str, Any]:
        """Get upcoming orders within specified days."""
        now = datetime.datetime.now(datetime.timezone.utc)
        target = now + datetime.timedelta(days=days)
        orders = FirestoreDB.list_documents(self.business_id, "orders")

        results = []
        for o in orders:
            if o.get("status") == "Cancelled":
                continue
            d_str = o.get("deadline")
            if d_str:
                try:
                    d_dt = datetime.datetime.fromisoformat(d_str.replace("Z", "+00:00"))
                    if now.replace(hour=0, minute=0, second=0) <= d_dt <= target:
                        paid = float(o.get("paid_amount", 0.0))
                        tot = float(o.get("total_amount", 0.0))
                        results.append({
                            "id": o.get("id"),
                            "order_number": o.get("order_number"),
                            "customer": o.get("customer_name"),
                            "deadline": d_dt.strftime("%Y-%m-%d %H:%M"),
                            "status": o.get("status"),
                            "total": tot,
                            "paid": paid,
                            "remaining": max(0.0, tot - paid)
                        })
                except Exception:
                    pass

        summary = f"Retrieved {len(results)} upcoming orders for next {days} days"
        self._log_tool_call("get_upcoming_orders", {"days": days}, results, summary)
        return {"orders": results, "count": len(results)}

    def check_production_capacity(self, date_str: str, duration_minutes: int = 120) -> Dict[str, Any]:
        """Check available production slots and conflicts for a given date."""
        try:
            target_date = datetime.datetime.fromisoformat(date_str)
        except Exception:
            target_date = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)

        capacity_info = BusinessService.check_schedule_capacity(self.business_id, target_date, duration_minutes)
        summary = "Production availability checked: Capacity available" if capacity_info["capacity_available"] else "Schedule conflict detected: Capacity reached"
        self._log_tool_call("check_production_capacity", {"date": date_str, "duration": duration_minutes}, capacity_info, summary)
        return capacity_info

    def check_required_materials(self, product_name: str, quantity: float = 1.0) -> Dict[str, Any]:
        """Check stock availability for required recipe ingredients."""
        products = FirestoreDB.list_documents(self.business_id, "products")
        p_lower = product_name.lower()
        prod = None
        for p in products:
            if p_lower in p.get("name", "").lower():
                prod = p
                break

        if not prod:
            res = {"is_sufficient": False, "error": f"Product '{product_name}' not found."}
            self._log_tool_call("check_required_materials", {"product": product_name}, res, "Product not found")
            return res

        stock_check = BusinessService.check_required_materials_for_product(self.business_id, prod.get("id"), quantity)
        status = "All ingredients available in stock" if stock_check["is_sufficient"] else f"Shortage of {len(stock_check['shortages'])} ingredient(s)"
        self._log_tool_call("check_required_materials", {"product": prod.get("name"), "qty": quantity}, stock_check, status)
        return stock_check

    def propose_order_creation(
        self,
        customer_name: str,
        product_name: str,
        quantity: float,
        deadline_str: Optional[str],
        customization: str = "",
        delivery_method: str = "Pickup",
        notes: str = "",
        quoted_price: Optional[float] = None,
        customer_phone: Optional[str] = None,
        advance_payment: float = 0.0,
        deadline_hint: Optional[str] = None,
        estimated_unit_cost: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Propose an order for human confirmation. `deadline_str` is None when the owner did not say
        when the order is due: the proposal is then incomplete and the due date/time must be chosen
        before it can be confirmed (nothing is guessed).
        """
        customers = FirestoreDB.list_documents(self.business_id, "customers")
        cust = next((c for c in customers if names_match(customer_name, c.get("name", ""))), None)
        cust_id = cust.get("id") if cust else None

        products = FirestoreDB.list_documents(self.business_id, "products")
        product = next((p for p in products if product_name.lower() in p.get("name", "").lower()), None)
        prod_id = product.get("id") if product else None

        unit_price = quoted_price or (float(product.get("selling_price", 4500.0)) if product else 4500.0)
        total_price = unit_price * quantity
        if estimated_unit_cost is not None:
            estimated_cost = estimated_unit_cost * quantity
        else:
            estimated_cost = (float(product.get("estimated_cost", 2200.0)) if product else 2200.0) * quantity

        deadline = None
        if deadline_str:
            try:
                deadline = datetime.datetime.fromisoformat(deadline_str)
            except Exception:
                deadline = None

        warnings = []
        if deadline is not None:
            cap_check = BusinessService.check_schedule_capacity(self.business_id, deadline)
            if cap_check["has_conflict"]:
                warnings.append(cap_check["conflict_reason"])

        if prod_id:
            mat_check = BusinessService.check_required_materials_for_product(self.business_id, prod_id, quantity)
            if not mat_check.get("is_sufficient"):
                warnings.append(f"Insufficient stock for {len(mat_check.get('shortages', []))} ingredient(s).")

        payload = {
            "customer_id": cust_id,
            "customer_name": customer_name,
            "customer_phone": customer_phone or (cust.get("phone_optional") if cust else None),
            "product_id": prod_id,
            "product_name": product.get("name") if product else product_name,
            "quantity": quantity,
            "unit_price": unit_price,
            "total_price": total_price,
            "cost_estimate": estimated_cost,
            "deadline": deadline.isoformat() if deadline else None,
            "customization": customization,
            "delivery_method": delivery_method,
            "notes": notes
        }
        if advance_payment and advance_payment > 0:
            payload["advance_payment"] = advance_payment
        if deadline is None and deadline_hint:
            payload["deadline_hint"] = deadline_hint  # the day was stated but not the time

        action_id = str(uuid.uuid4())
        due_text = deadline.strftime('%A, %b %d %I:%M %p') if deadline else "(due date & time to be set)"
        summary = f"Create Order for {customer_name}: {quantity:.0f}x {product_name} (Rs. {total_price:,.0f}) due {due_text}"

        action_data = {
            "id": action_id,
            "session_id": self.session_id,
            "action_type": "CREATE_ORDER",
            "status": "pending",
            "summary": summary,
            "payload": json.dumps(payload),
            "supporting_calculations": json.dumps({
                "subtotal": total_price,
                "cost_estimate": estimated_cost,
                "estimated_profit": total_price - estimated_cost,
                "margin_pct": round(((total_price - estimated_cost) / total_price * 100), 1) if total_price > 0 else 0
            }),
            "warnings": json.dumps(warnings) if warnings else None,
            "expiry_time": (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=24)).isoformat(),
            "created_at": utcnow_iso()
        }
        FirestoreDB.save_document(self.business_id, "agent_actions", action_id, action_data)

        self._log_tool_call("propose_order_creation", payload, {"action_id": action_id}, f"Order proposal prepared: {summary}")
        return {
            "proposal_id": action_id,
            "summary": summary,
            "payload": payload,
            "warnings": warnings,
            "status": "pending"
        }

    # --- FINANCE TOOLS ---

    def calculate_selling_price(
        self,
        ingredients_cost: float,
        packaging_cost: float = 0.0,
        utilities_cost: float = 0.0,
        delivery_cost: float = 0.0,
        labour_cost: float = 0.0,
        desired_margin_percent: float = 40.0
    ) -> Dict[str, Any]:
        """Deterministic pricing calculation based on desired margin percentage."""
        req = PricingCalculationRequest(
            ingredients_cost=ingredients_cost,
            packaging_cost=packaging_cost,
            utilities_cost=utilities_cost,
            delivery_cost=delivery_cost,
            labour_cost=labour_cost,
            desired_margin_percent=desired_margin_percent
        )
        calc = BusinessService.calculate_selling_price(req)
        res = calc.model_dump()
        self._log_tool_call(
            "calculate_selling_price",
            {"cost": calc.total_cost, "margin": desired_margin_percent},
            res,
            f"Pricing calculator executed: Cost Rs. {calc.total_cost:,.0f} -> Recommended Rs. {calc.rounded_price:,.0f} ({calc.actual_margin_percent:.1f}% margin)"
        )
        return res

    def get_financial_summary(self) -> Dict[str, Any]:
        """Get revenue, profit and balance overview."""
        dash = BusinessService.get_dashboard_summary(self.business_id)
        res = {
            "monthly_revenue": dash["monthly_revenue"],
            "monthly_profit": dash["monthly_profit"],
            "unpaid_amount": dash["unpaid_amount"],
            "pending_orders": dash["pending_orders_count"]
        }
        self._log_tool_call("get_financial_summary", {}, res, f"Financial summary: Rs. {dash['monthly_revenue']:,.0f} revenue, Rs. {dash['unpaid_amount']:,.0f} unpaid")
        return res

    def get_order_balance(self, order_id_or_number: str) -> Dict[str, Any]:
        """Look up payment status and balance for an order."""
        orders = FirestoreDB.list_documents(self.business_id, "orders")
        order = None
        for o in orders:
            if str(o.get("id")) == str(order_id_or_number) or o.get("order_number", "").lower() == str(order_id_or_number).lower():
                order = o
                break

        if not order:
            res = {"found": False, "message": f"Order '{order_id_or_number}' not found."}
            self._log_tool_call("get_order_balance", {"order": order_id_or_number}, res, "Order not found")
            return res

        paid = float(order.get("paid_amount", 0.0))
        tot = float(order.get("total_amount", 0.0))
        rem = max(0.0, tot - paid)
        status = "Paid" if rem == 0 else ("Partial" if paid > 0 else "Unpaid")

        res = {
            "found": True,
            "order_id": order.get("id"),
            "order_number": order.get("order_number"),
            "customer_name": order.get("customer_name"),
            "total_amount": tot,
            "paid_amount": paid,
            "remaining_balance": rem,
            "payment_status": status
        }
        self._log_tool_call("get_order_balance", {"order": order_id_or_number}, res, f"Balance for {order.get('order_number')}: Rs. {rem:,.0f} remaining")
        return res

    def propose_payment_record(
        self,
        order_number_or_customer: str,
        amount: float,
        payment_method: str = "Cash",
        notes: str = ""
    ) -> Dict[str, Any]:
        """Propose recording a payment for an order."""
        orders = FirestoreDB.list_documents(self.business_id, "orders")
        target_order = None
        for o in orders:
            if o.get("order_number", "").lower() == order_number_or_customer.lower() or names_match(order_number_or_customer, o.get("customer_name", "")):
                target_order = o
                break

        if not target_order:
            res = {"status": "error", "message": f"No active order found matching '{order_number_or_customer}'."}
            self._log_tool_call("propose_payment_record", {"target": order_number_or_customer}, res, "Order not found")
            return res

        order_id = target_order.get("id")
        tot = float(target_order.get("total_amount", 0.0))
        paid = float(target_order.get("paid_amount", 0.0))
        remaining = max(0.0, tot - paid)

        if amount > remaining + 0.01:
            res = {
                "status": "error",
                "message": f"Payment amount Rs. {amount:,.0f} exceeds remaining balance Rs. {remaining:,.0f}."
            }
            self._log_tool_call("propose_payment_record", {"amount": amount}, res, "Overpayment rejected")
            return res

        action_id = str(uuid.uuid4())
        summary = f"Record Payment of Rs. {amount:,.0f} ({payment_method}) for Order {target_order.get('order_number')} ({target_order.get('customer_name')})"

        payload = {
            "order_id": order_id,
            "order_number": target_order.get("order_number"),
            "customer_name": target_order.get("customer_name"),
            "amount": amount,
            "method": payment_method,
            "notes": notes,
            "order_total": tot,
            "remaining_after": max(0.0, remaining - amount)
        }

        action_data = {
            "id": action_id,
            "session_id": self.session_id,
            "action_type": "RECORD_PAYMENT",
            "status": "pending",
            "summary": summary,
            "payload": json.dumps(payload),
            "supporting_calculations": json.dumps({
                "previous_paid": paid,
                "order_total": tot,
                "remaining_after": max(0.0, remaining - amount)
            }),
            "warnings": None,
            "expiry_time": (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=24)).isoformat(),
            "created_at": utcnow_iso()
        }
        FirestoreDB.save_document(self.business_id, "agent_actions", action_id, action_data)

        self._log_tool_call("propose_payment_record", payload, {"action_id": action_id}, f"Payment proposal prepared: {summary}")
        return {
            "proposal_id": action_id,
            "summary": summary,
            "payload": payload,
            "status": "pending"
        }

    # --- INVENTORY TOOLS ---

    def get_inventory(self) -> Dict[str, Any]:
        """List all inventory items and stock levels."""
        items = FirestoreDB.list_documents(self.business_id, "inventory")
        results = [
            {
                "id": i.get("id"),
                "name": i.get("name"),
                "quantity": float(i.get("quantity", 0.0)),
                "unit": i.get("unit"),
                "available": max(0.0, float(i.get("quantity", 0.0)) - float(i.get("reserved_quantity", 0.0))),
                "is_low": (float(i.get("quantity", 0.0)) - float(i.get("reserved_quantity", 0.0))) <= float(i.get("low_stock_threshold", 5.0))
            } for i in items
        ]
        self._log_tool_call("get_inventory", {}, results, f"Inventory checked: {len(results)} items tracked")
        return {"items": results, "count": len(results)}

    def get_low_stock_items(self) -> Dict[str, Any]:
        """Get items currently at or below minimum threshold."""
        items = FirestoreDB.list_documents(self.business_id, "inventory")
        low = []
        for i in items:
            avail = max(0.0, float(i.get("quantity", 0.0)) - float(i.get("reserved_quantity", 0.0)))
            thresh = float(i.get("low_stock_threshold", 5.0))
            if avail <= thresh:
                low.append({
                    "id": i.get("id"),
                    "name": i.get("name"),
                    "available": avail,
                    "threshold": thresh,
                    "unit": i.get("unit")
                })
        self._log_tool_call("get_low_stock_items", {}, low, f"Low stock check: {len(low)} item(s) below threshold")
        return {"low_stock_items": low, "count": len(low)}

    def generate_shopping_list(self) -> Dict[str, Any]:
        """Generate smart shopping list based on upcoming orders and current stock."""
        shopping_list = BusinessService.generate_smart_shopping_list(self.business_id)
        items = shopping_list.get("items", [])
        total_cost = sum(float(i.get("estimated_cost", 0.0)) for i in items)
        res = {
            "list_id": shopping_list.get("id"),
            "items_count": len(items),
            "estimated_total_cost": total_cost,
            "items": items
        }
        self._log_tool_call("generate_shopping_list", {}, res, f"Smart shopping list generated: {len(items)} items (Est. Rs. {total_cost:,.0f})")
        return res

    # --- COMMUNICATION TOOLS ---

    def draft_order_confirmation(self, customer_name: str, product_name: str, deadline_str: str, total_price: float, advance: float = 0.0) -> Dict[str, Any]:
        """Draft a polite WhatsApp confirmation message for the customer."""
        profile = FirestoreDB.get_business_profile(self.business_id)
        b_name = profile.get("business_name") or "Hunar"
        balance = total_price - advance
        msg = (
            f"Assalam o Alaikum {customer_name}! 🌸\n\n"
            f"Thank you for your order with {b_name}! Your order for *{product_name}* has been confirmed for *{deadline_str}*.\n\n"
            f"• Total Amount: Rs. {total_price:,.0f}\n"
        )
        if advance > 0:
            msg += f"• Advance Received: Rs. {advance:,.0f}\n• Remaining Balance: Rs. {balance:,.0f} (due on pickup/delivery)\n\n"
        else:
            msg += f"• Balance Due: Rs. {balance:,.0f}\n\n"
        msg += "We will ensure your order is freshly prepared with perfection! Let us know if you need any adjustments."

        res = {"customer_name": customer_name, "message": msg}
        self._log_tool_call("draft_order_confirmation", {"customer": customer_name}, res, "Customer confirmation drafted")
        return res

    def draft_payment_reminder(self, customer_name: str, order_number: str, balance: float) -> Dict[str, Any]:
        """Draft a gentle WhatsApp payment reminder message."""
        profile = FirestoreDB.get_business_profile(self.business_id)
        b_name = profile.get("business_name") or "Hunar"
        msg = (
            f"Assalam o Alaikum {customer_name}! Hope you are having a wonderful day. 🧁\n\n"
            f"This is a gentle reminder regarding Order *{order_number}* from {b_name}. "
            f"The remaining balance of *Rs. {balance:,.0f}* is pending. Kindly let us know once transferred.\n\n"
            f"JazakAllah Khair! ✨"
        )
        res = {"customer_name": customer_name, "order_number": order_number, "message": msg}
        self._log_tool_call("draft_payment_reminder", {"customer": customer_name, "balance": balance}, res, "Payment reminder drafted")
        return res

    def get_todays_priorities(self) -> Dict[str, Any]:
        """Get prioritized tasks and orders for today."""
        now = datetime.datetime.now(datetime.timezone.utc)
        d_start = now.replace(hour=0, minute=0, second=0)
        d_end = now.replace(hour=23, minute=59, second=59)

        orders = FirestoreDB.list_documents(self.business_id, "orders")
        today_orders = []
        for o in orders:
            d_str = o.get("deadline")
            if d_str and o.get("status") != "Cancelled":
                try:
                    d_dt = datetime.datetime.fromisoformat(d_str.replace("Z", "+00:00"))
                    if d_start <= d_dt <= d_end:
                        today_orders.append(o)
                except Exception:
                    pass

        low_stock = self.get_low_stock_items()["low_stock_items"]
        priorities = [f"Deliver {o.get('order_number')} to {o.get('customer_name')}" for o in today_orders]
        if low_stock:
            priorities.append(f"Restock {len(low_stock)} ingredients: {', '.join(i['name'] for i in low_stock[:3])}")

        res = {
            "today_orders_count": len(today_orders),
            "low_stock_count": len(low_stock),
            "priorities": priorities
        }
        self._log_tool_call("get_todays_priorities", {}, res, f"Today's priorities: {len(priorities)} action items")
        return res
