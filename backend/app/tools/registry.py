import datetime
import json
import uuid
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models import (
    BusinessProfile, Customer, Product, InventoryItem, ProductMaterial,
    Order, OrderItem, Payment, Expense, StockMovement, ProductionTask,
    ShoppingList, ShoppingListItem, AgentAction, AgentActivityLog, Notification,
    utcnow
)
from app.services.business_service import BusinessService
from app.schemas import PricingCalculationRequest

class AgentToolRegistry:

    def __init__(self, db: Session, session_id: Optional[str] = None):
        self.db = db
        self.session_id = session_id
        self.executed_tools: List[Dict[str, Any]] = []

    def _log_tool_call(self, tool_name: str, tool_input: Any, tool_result: Any, summary: str):
        self.executed_tools.append({
            "tool_name": tool_name,
            "summary": summary,
            "status": "success"
        })
        log = AgentActivityLog(
            session_id=self.session_id,
            tool_name=tool_name,
            tool_input=json.dumps(tool_input) if isinstance(tool_input, (dict, list)) else str(tool_input),
            tool_result=json.dumps(tool_result)[:1000] if isinstance(tool_result, (dict, list)) else str(tool_result)[:1000],
            summary=summary
        )
        self.db.add(log)
        self.db.commit()

    # --- ORDER TOOLS ---

    def find_customer(self, query: str) -> Dict[str, Any]:
        """Find customer by name or phone."""
        search = f"%{query}%"
        customers = self.db.query(Customer).filter(
            (Customer.name.ilike(search)) | (Customer.phone_optional.ilike(search))
        ).all()
        result = [
            {"id": c.id, "name": c.name, "phone": c.phone_optional, "notes": c.notes}
            for c in customers
        ]
        summary = f"Found {len(result)} customer(s) matching '{query}'" if result else f"No customer found for '{query}'"
        self._log_tool_call("find_customer", {"query": query}, result, summary)
        return {"count": len(result), "customers": result}

    def get_product_details(self, product_name: str) -> Dict[str, Any]:
        """Look up product details and pricing in the catalogue."""
        search = f"%{product_name}%"
        product = self.db.query(Product).filter(Product.name.ilike(search)).first()
        if not product:
            res = {"found": False, "message": f"Product '{product_name}' not found in catalogue."}
            self._log_tool_call("get_product_details", {"product_name": product_name}, res, f"Product '{product_name}' not found")
            return res
        
        materials = [
            {"name": m.inventory_item.name, "qty": m.required_quantity, "unit": m.unit}
            for m in product.materials
        ]
        res = {
            "found": True,
            "id": product.id,
            "name": product.name,
            "selling_price": product.selling_price,
            "estimated_cost": product.estimated_cost,
            "production_minutes": product.production_minutes,
            "materials": materials
        }
        self._log_tool_call("get_product_details", {"product_name": product_name}, res, f"Product catalogue checked: {product.name} (Rs. {product.selling_price:,.0f})")
        return res

    def get_upcoming_orders(self, days: int = 7) -> Dict[str, Any]:
        """Get upcoming orders within specified days."""
        now = utcnow()
        target = now + datetime.timedelta(days=days)
        orders = self.db.query(Order).filter(
            Order.deadline >= now.replace(hour=0, minute=0, second=0),
            Order.deadline <= target,
            Order.status != "Cancelled"
        ).order_by(Order.deadline.asc()).all()

        results = []
        for o in orders:
            paid = sum(p.amount for p in o.payments if not p.reversal_reference)
            results.append({
                "id": o.id,
                "order_number": o.order_number,
                "customer": o.customer.name,
                "deadline": o.deadline.strftime("%Y-%m-%d %H:%M"),
                "status": o.status,
                "total": o.total_amount,
                "paid": paid,
                "remaining": o.total_amount - paid
            })
        summary = f"Retrieved {len(results)} upcoming orders for next {days} days"
        self._log_tool_call("get_upcoming_orders", {"days": days}, results, summary)
        return {"orders": results, "count": len(results)}

    def check_production_capacity(self, date_str: str, duration_minutes: int = 120) -> Dict[str, Any]:
        """Check available production slots and conflicts for a given date."""
        try:
            target_date = datetime.datetime.fromisoformat(date_str)
        except Exception:
            target_date = utcnow() + datetime.timedelta(days=1)

        capacity_info = BusinessService.check_schedule_capacity(self.db, target_date, duration_minutes)
        summary = "Production availability checked: Capacity available" if capacity_info["capacity_available"] else "Schedule conflict detected: Capacity reached"
        self._log_tool_call("check_production_capacity", {"date": date_str, "duration": duration_minutes}, capacity_info, summary)
        return capacity_info

    def check_required_materials(self, product_name: str, quantity: float = 1.0) -> Dict[str, Any]:
        """Check stock availability for required recipe ingredients."""
        product = self.db.query(Product).filter(Product.name.ilike(f"%{product_name}%")).first()
        if not product:
            res = {"is_sufficient": False, "error": f"Product '{product_name}' not found."}
            self._log_tool_call("check_required_materials", {"product": product_name}, res, "Product not found")
            return res

        stock_check = BusinessService.check_required_materials_for_product(self.db, product.id, quantity)
        status = "All ingredients available in stock" if stock_check["is_sufficient"] else f"Shortage of {len(stock_check['shortages'])} ingredient(s)"
        self._log_tool_call("check_required_materials", {"product": product.name, "qty": quantity}, stock_check, status)
        return stock_check

    def propose_order_creation(
        self,
        customer_name: str,
        product_name: str,
        quantity: float,
        deadline_str: str,
        customization: str = "",
        delivery_method: str = "Pickup",
        notes: str = "",
        quoted_price: Optional[float] = None,
        customer_phone: Optional[str] = None
    ) -> Dict[str, Any]:
        """Propose an order for human confirmation."""
        # Find or prepare customer
        customer = self.db.query(Customer).filter(Customer.name.ilike(f"%{customer_name}%")).first()
        cust_id = customer.id if customer else None

        product = self.db.query(Product).filter(Product.name.ilike(f"%{product_name}%")).first()
        prod_id = product.id if product else None
        unit_price = quoted_price or (product.selling_price if product else 4500.0)
        total_price = unit_price * quantity
        estimated_cost = (product.estimated_cost if product else 2200.0) * quantity

        # Resolve deadline date
        try:
            deadline = datetime.datetime.fromisoformat(deadline_str)
        except Exception:
            deadline = utcnow() + datetime.timedelta(days=2, hours=4)

        # Capacity check
        cap_check = BusinessService.check_schedule_capacity(self.db, deadline)
        warnings = []
        if cap_check["has_conflict"]:
            warnings.append(cap_check["conflict_reason"])

        # Material check
        if prod_id:
            mat_check = BusinessService.check_required_materials_for_product(self.db, prod_id, quantity)
            if not mat_check["is_sufficient"]:
                warnings.append(f"Insufficient stock for {len(mat_check['shortages'])} ingredient(s).")

        payload = {
            "customer_id": cust_id,
            "customer_name": customer_name,
            "customer_phone": customer_phone or (customer.phone_optional if customer else None),
            "product_id": prod_id,
            "product_name": product.name if product else product_name,
            "quantity": quantity,
            "unit_price": unit_price,
            "total_price": total_price,
            "cost_estimate": estimated_cost,
            "deadline": deadline.isoformat(),
            "customization": customization,
            "delivery_method": delivery_method,
            "notes": notes
        }

        action_id = str(uuid.uuid4())
        summary = f"Create Order for {customer_name}: {quantity:.0f}x {product_name} (Rs. {total_price:,.0f}) due {deadline.strftime('%A, %b %d %I:%M %p')}"
        
        action = AgentAction(
            id=action_id,
            session_id=self.session_id,
            action_type="CREATE_ORDER",
            status="pending",
            summary=summary,
            payload=json.dumps(payload),
            supporting_calculations=json.dumps({
                "subtotal": total_price,
                "cost_estimate": estimated_cost,
                "estimated_profit": total_price - estimated_cost,
                "margin_pct": round(((total_price - estimated_cost) / total_price * 100), 1) if total_price > 0 else 0
            }),
            warnings=json.dumps(warnings) if warnings else None,
            expiry_time=utcnow() + datetime.timedelta(hours=24)
        )
        self.db.add(action)
        self.db.commit()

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
        """Get revenue, profit, outstanding balances, and expenses."""
        dash = BusinessService.get_dashboard_summary(self.db)
        res = {
            "monthly_revenue": dash["monthly_revenue"],
            "monthly_profit": dash["monthly_profit"],
            "unpaid_amount": dash["unpaid_amount"],
            "today_orders": dash["today_orders_count"]
        }
        self._log_tool_call("get_financial_summary", {}, res, f"Financial summary retrieved: Revenue Rs. {dash['monthly_revenue']:,.0f}, Outstanding Rs. {dash['unpaid_amount']:,.0f}")
        return res

    def get_order_balance(self, order_id_or_number: str) -> Dict[str, Any]:
        """Get total price, payments made, and remaining balance for an order."""
        order = None
        if order_id_or_number.isdigit():
            order = self.db.query(Order).filter(Order.id == int(order_id_or_number)).first()
        if not order:
            order = self.db.query(Order).filter(Order.order_number.ilike(f"%{order_id_or_number}%")).first()

        if not order:
            res = {"found": False, "message": f"Order '{order_id_or_number}' not found."}
            self._log_tool_call("get_order_balance", {"query": order_id_or_number}, res, "Order not found")
            return res

        paid = sum(p.amount for p in order.payments if not p.reversal_reference)
        remaining = order.total_amount - paid
        res = {
            "found": True,
            "order_id": order.id,
            "order_number": order.order_number,
            "customer_name": order.customer.name,
            "total_amount": order.total_amount,
            "paid_amount": paid,
            "remaining_balance": remaining,
            "status": order.status
        }
        self._log_tool_call("get_order_balance", {"order": order.order_number}, res, f"Balance calculated for {order.order_number}: Paid Rs. {paid:,.0f}, Remaining Rs. {remaining:,.0f}")
        return res

    def propose_payment_record(
        self,
        order_number: str,
        amount: float,
        method: str = "Cash",
        reference: Optional[str] = None,
        notes: str = ""
    ) -> Dict[str, Any]:
        """Propose recording a manual payment for an order."""
        order = self.db.query(Order).filter(Order.order_number.ilike(f"%{order_number}%")).first()
        if not order:
            # Try to match by customer
            order = self.db.query(Order).join(Customer).filter(
                (Customer.name.ilike(f"%{order_number}%")) & (Order.status != "Cancelled")
            ).order_by(Order.deadline.desc()).first()

        if not order:
            return {"error": f"Could not find an active order matching '{order_number}'."}

        paid_so_far = sum(p.amount for p in order.payments if not p.reversal_reference)
        remaining = order.total_amount - paid_so_far

        warnings = []
        if amount > remaining:
            warnings.append(f"Amount Rs. {amount:,.0f} exceeds remaining balance Rs. {remaining:,.0f}.")

        payload = {
            "order_id": order.id,
            "order_number": order.order_number,
            "customer_name": order.customer.name,
            "amount": amount,
            "method": method,
            "reference": reference or f"REC-{order.order_number}-{int(utcnow().timestamp()) % 10000}",
            "notes": notes,
            "order_total": order.total_amount,
            "paid_so_far": paid_so_far,
            "remaining_after": max(0.0, remaining - amount)
        }

        action_id = str(uuid.uuid4())
        summary = f"Record Payment of Rs. {amount:,.0f} via {method} for Order {order.order_number} ({order.customer.name})"

        action = AgentAction(
            id=action_id,
            session_id=self.session_id,
            action_type="RECORD_PAYMENT",
            status="pending",
            summary=summary,
            payload=json.dumps(payload),
            supporting_calculations=json.dumps(payload),
            warnings=json.dumps(warnings) if warnings else None,
            expiry_time=utcnow() + datetime.timedelta(hours=24)
        )
        self.db.add(action)
        self.db.commit()

        self._log_tool_call("propose_payment_record", payload, {"action_id": action_id}, f"Payment proposal prepared: Rs. {amount:,.0f} for {order.order_number}")
        return {
            "proposal_id": action_id,
            "summary": summary,
            "payload": payload,
            "warnings": warnings,
            "status": "pending"
        }

    # --- INVENTORY TOOLS ---

    def get_inventory(self) -> Dict[str, Any]:
        """Get current inventory levels and unreserved quantities."""
        items = self.db.query(InventoryItem).all()
        result = [
            {
                "id": i.id,
                "name": i.name,
                "unit": i.unit,
                "quantity": i.quantity,
                "reserved": i.reserved_quantity,
                "available": max(0.0, i.quantity - i.reserved_quantity),
                "is_low": (i.quantity - i.reserved_quantity) <= i.low_stock_threshold
            }
            for i in items
        ]
        self._log_tool_call("get_inventory", {}, {"count": len(result)}, f"Inventory checked: {len(result)} items tracked")
        return {"items": result, "count": len(result)}

    def get_low_stock_items(self) -> Dict[str, Any]:
        """Get inventory items below their threshold."""
        items = self.db.query(InventoryItem).filter(
            (InventoryItem.quantity - InventoryItem.reserved_quantity) <= InventoryItem.low_stock_threshold
        ).all()
        result = [
            {
                "id": i.id,
                "name": i.name,
                "unit": i.unit,
                "available": max(0.0, i.quantity - i.reserved_quantity),
                "threshold": i.low_stock_threshold,
                "cost_per_unit": i.cost_per_unit
            }
            for i in items
        ]
        self._log_tool_call("get_low_stock_items", {}, result, f"Identified {len(result)} low-stock ingredients")
        return {"low_stock_items": result, "count": len(result)}

    def generate_shopping_list(self) -> Dict[str, Any]:
        """Generate shopping list by comparing upcoming orders against stock."""
        shopping_list = BusinessService.generate_smart_shopping_list(self.db)
        items = [
            {
                "name": it.material_name,
                "required": it.required_quantity,
                "available": it.available_quantity,
                "shortage": it.shortage_quantity,
                "unit": it.unit,
                "estimated_cost": it.estimated_cost
            }
            for it in shopping_list.items if it.shortage_quantity > 0
        ]
        total_est = sum(i["estimated_cost"] for i in items)
        res = {
            "list_id": shopping_list.id,
            "items": items,
            "total_estimated_cost": total_est,
            "shortage_count": len(items)
        }
        self._log_tool_call("generate_shopping_list", {}, res, f"Smart shopping list generated: {len(items)} items to purchase (Est: Rs. {total_est:,.0f})")
        return res

    # --- CUSTOMER COMMUNICATION TOOLS ---

    def draft_order_confirmation(self, customer_name: str, product_name: str, deadline_str: str, total_price: float, advance: float = 0.0) -> Dict[str, Any]:
        """Draft a polite WhatsApp confirmation message for the customer."""
        profile = self.db.query(BusinessProfile).first()
        b_name = profile.business_name if profile and profile.business_name else "Hunar"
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
        profile = self.db.query(BusinessProfile).first()
        b_name = profile.business_name if profile and profile.business_name else "Hunar"
        msg = (
            f"Assalam o Alaikum {customer_name}! Hope you are having a wonderful day. 🧁\n\n"
            f"This is a gentle reminder regarding Order *{order_number}* from {b_name}. "
            f"The remaining balance of *Rs. {balance:,.0f}* is pending. Kindly let us know once transferred.\n\n"
            f"JazakAllah Khair! ✨"
        )
        res = {"customer_name": customer_name, "order_number": order_number, "message": msg}
        self._log_tool_call("draft_payment_reminder", {"customer": customer_name, "balance": balance}, res, "Payment reminder drafted")
        return res

    # --- PROACTIVE BUSINESS ASSISTANT TOOLS ---

    def get_todays_priorities(self) -> Dict[str, Any]:
        """Retrieve today's urgent deadlines, pending payments, and stock alerts."""
        dash = BusinessService.get_dashboard_summary(self.db)
        res = {
            "briefing": dash["hunar_briefing"],
            "priorities": dash["upcoming_priorities"],
            "pending_orders": dash["pending_orders_count"],
            "low_stock_items": dash["low_stock_count"]
        }
        self._log_tool_call("get_todays_priorities", {}, res, "Today's business priorities analyzed")
        return res
