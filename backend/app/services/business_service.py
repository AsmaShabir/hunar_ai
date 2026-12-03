import datetime
import json
import uuid
from typing import Dict, Any, List, Optional
from app.firestore_db import FirestoreDB, utcnow_iso
from app.schemas import PricingCalculationResponse, PricingCalculationRequest
from app.timeutil import PKT, parse_aware

ORDER_FLOW = ["New", "Confirmed", "In Progress", "Ready", "Delivered"]
ORDER_FINAL_STATUSES = ("Delivered", "Cancelled")


class BusinessService:

    @staticmethod
    def calculate_selling_price(req: PricingCalculationRequest) -> PricingCalculationResponse:
        total_cost = (
            req.ingredients_cost +
            req.packaging_cost +
            req.utilities_cost +
            req.delivery_cost +
            req.labour_cost +
            req.other_cost
        )
        margin_decimal = req.desired_margin_percent / 100.0
        if margin_decimal >= 1.0:
            margin_decimal = 0.99

        recommended_price = total_cost / (1.0 - margin_decimal)
        round_to = req.round_to_nearest if req.round_to_nearest > 0 else 1
        rounded_price = ((int(recommended_price) + round_to - 1) // round_to) * round_to

        estimated_profit = rounded_price - total_cost
        actual_margin = (estimated_profit / rounded_price * 100.0) if rounded_price > 0 else 0.0

        return PricingCalculationResponse(
            total_cost=round(total_cost, 2),
            desired_margin_percent=round(req.desired_margin_percent, 2),
            recommended_price=round(recommended_price, 2),
            rounded_price=float(rounded_price),
            estimated_profit=round(estimated_profit, 2),
            actual_margin_percent=round(actual_margin, 2),
            breakdown={
                "ingredients": req.ingredients_cost,
                "packaging": req.packaging_cost,
                "utilities": req.utilities_cost,
                "delivery": req.delivery_cost,
                "labour": req.labour_cost,
                "other": req.other_cost,
                "total_cost": round(total_cost, 2),
                "profit": round(estimated_profit, 2),
                "selling_price": float(rounded_price)
            }
        )

    @staticmethod
    def get_or_create_business_profile(business_id: str = "default_business", db: Any = None) -> Dict[str, Any]:
        return FirestoreDB.get_business_profile(business_id)

    @staticmethod
    def update_business_profile(business_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        profile = FirestoreDB.get_business_profile(business_id)
        for k, v in updates.items():
            if v is not None:
                profile[k] = v
        return FirestoreDB.save_business_profile(business_id, profile)

    @staticmethod
    def check_schedule_capacity(business_id: str = "default_business", target_date: Optional[datetime.datetime] = None, duration_minutes: int = 120, db: Any = None) -> Dict[str, Any]:
        profile = BusinessService.get_or_create_business_profile(business_id)
        if target_date is None:
            target_date = datetime.datetime.now(datetime.timezone.utc)
        elif target_date.tzinfo is None:
            target_date = target_date.replace(tzinfo=PKT)  # compare like with like

        day_start = target_date.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = target_date.replace(hour=23, minute=59, second=59, microsecond=999999)

        all_orders = FirestoreDB.list_documents(business_id, "orders")
        existing_orders = []
        for o in all_orders:
            if o.get("status") == "Cancelled":
                continue
            d_str = o.get("deadline")
            if d_str:
                d_dt = parse_aware(d_str)
                if d_dt is not None and day_start <= d_dt <= day_end:
                    existing_orders.append(o)

        orders_count = len(existing_orders)
        workload_minutes = sum(
            sum(t.get("duration_minutes", 120) for t in o.get("tasks", [])) if o.get("tasks") else 120
            for o in existing_orders
        )

        capacity = profile.get("daily_capacity", 5)
        has_conflict = (orders_count >= capacity)

        suggested_alt = None
        if has_conflict:
            next_day = target_date + datetime.timedelta(days=1)
            suggested_alt = f"Consider scheduling on {next_day.strftime('%A, %b %d')} where slots are available."

        return {
            "has_conflict": has_conflict,
            "capacity_available": not has_conflict,
            "current_day_orders": orders_count,
            "daily_capacity": capacity,
            "workload_minutes": workload_minutes,
            "conflict_reason": f"Maximum daily capacity of {capacity} orders reached for {target_date.strftime('%A, %b %d')}." if has_conflict else None,
            "suggested_alternative": suggested_alt
        }

    @staticmethod
    def check_required_materials_for_product(business_id: str, product_id: Any, quantity: float = 1.0, db: Any = None) -> Dict[str, Any]:
        product = FirestoreDB.get_document(business_id, "products", product_id)
        if not product:
            return {"error": "Product not found", "available": False, "shortages": []}

        shortages = []
        material_details = []
        is_sufficient = True

        materials = product.get("materials", [])
        for mat in materials:
            inv_id = mat.get("inventory_item_id")
            inv = FirestoreDB.get_document(business_id, "inventory", inv_id) if inv_id else None
            req_qty = float(mat.get("required_quantity", 1.0)) * quantity
            available = float(inv.get("quantity", 0.0) - inv.get("reserved_quantity", 0.0)) if inv else 0.0
            has_enough = available >= req_qty

            cost_per_unit = float(inv.get("cost_per_unit", 0.0)) if inv else float(mat.get("unit_cost", 0.0))
            shortage_qty = max(0.0, req_qty - available)

            detail = {
                "inventory_item_id": inv_id,
                "material_name": inv.get("name") if inv else mat.get("material_name", "Material"),
                "required": req_qty,
                "available": max(0.0, available),
                "unit": mat.get("unit", "units"),
                "has_enough": has_enough,
                "shortage": shortage_qty,
                "cost_per_unit": cost_per_unit,
                "estimated_purchase_cost": shortage_qty * cost_per_unit
            }
            material_details.append(detail)
            if not has_enough:
                is_sufficient = False
                shortages.append(detail)

        return {
            "product_name": product.get("name", "Product"),
            "quantity": quantity,
            "is_sufficient": is_sufficient,
            "materials": material_details,
            "shortages": shortages
        }

    @staticmethod
    def create_order(
        business_id: str,
        customer_id: Any,
        deadline: datetime.datetime,
        items: List[Dict[str, Any]],
        customization: Optional[str] = None,
        delivery_method: str = "Pickup",
        notes: Optional[str] = None,
        advance_payment: float = 0.0,
        payment_method: str = "Cash",
        order_number: Optional[str] = None,
        client_id: Optional[str] = None,
        db: Any = None
    ) -> Dict[str, Any]:
        # Idempotency check: if client_id already exists, return existing record
        if client_id:
            existing = FirestoreDB.get_document(business_id, "orders", client_id)
            if existing:
                return existing

        if not items:
            raise ValueError("An order needs at least one item.")
        for item_data in items:
            if float(item_data.get("quantity", 1.0)) <= 0:
                raise ValueError("Item quantity must be greater than zero.")
            if float(item_data.get("unit_price", 0.0)) < 0 or float(item_data.get("estimated_unit_cost", 0.0)) < 0:
                raise ValueError("Item prices cannot be negative.")
        if float(advance_payment or 0.0) < 0:
            raise ValueError("The advance payment cannot be negative.")

        all_orders = FirestoreDB.list_documents(business_id, "orders")
        order_count = len(all_orders)
        if not order_number:
            order_number = f"HN-{(order_count + 1):04d}"

        # Resolve customer name
        customer = FirestoreDB.get_document(business_id, "customers", customer_id)
        customer_name = customer.get("name", "Customer") if customer else "Customer"

        subtotal = 0.0
        cost_estimate = 0.0
        processed_items = []
        tasks = []

        new_order_id = client_id or f"ord_{uuid.uuid4().hex[:12]}"

        for idx, item_data in enumerate(items):
            prod_id = item_data.get("product_id")
            qty = float(item_data.get("quantity", 1.0))
            price = float(item_data.get("unit_price", 0.0))
            cost = float(item_data.get("estimated_unit_cost", 0.0))

            product = FirestoreDB.get_document(business_id, "products", prod_id) if prod_id else None
            p_name = item_data.get("product_name") or (product.get("name") if product else "Custom Cake")

            if product and price == 0.0:
                price = float(product.get("selling_price", 0.0))
            if product and cost == 0.0:
                cost = float(product.get("estimated_cost", 0.0))

            subtotal += price * qty
            cost_estimate += cost * qty

            processed_items.append({
                "id": idx + 1,
                "product_id": prod_id,
                "product_name": p_name,
                "quantity": qty,
                "unit_price": price,
                "estimated_unit_cost": cost,
                "subtotal": price * qty,
                "notes": item_data.get("notes")
            })

            # Reserve inventory
            if product:
                for mat in product.get("materials", []):
                    inv_id = mat.get("inventory_item_id")
                    inv = FirestoreDB.get_document(business_id, "inventory", inv_id) if inv_id else None
                    if inv:
                        reserve_amount = float(mat.get("required_quantity", 1.0)) * qty
                        inv["reserved_quantity"] = float(inv.get("reserved_quantity", 0.0)) + reserve_amount
                        FirestoreDB.save_document(business_id, "inventory", inv_id, inv)

                tasks.append({
                    "id": f"task_{new_order_id}_{idx}",
                    "order_id": new_order_id,
                    "title": f"Prepare & Finish: {p_name}",
                    "duration_minutes": product.get("production_minutes", 120),
                    "status": "Pending"
                })

        payments_list = []
        paid_amount = 0.0
        if advance_payment > 0:
            paid_amount = advance_payment
            pay_id = f"pay_{uuid.uuid4().hex[:8]}"
            pay_data = {
                "id": pay_id,
                "order_id": new_order_id,
                "amount": advance_payment,
                "method": payment_method,
                "reference": f"ADV-{order_number}",
                "notes": "Advance payment on confirmation",
                "payment_date": utcnow_iso()
            }
            FirestoreDB.save_document(business_id, "payments", pay_id, pay_data)
            payments_list.append(pay_data)

        remaining_balance = max(0.0, subtotal - paid_amount)
        payment_status = "Paid" if remaining_balance == 0 else ("Partial" if paid_amount > 0 else "Unpaid")

        if isinstance(deadline, datetime.datetime) and deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=PKT)  # older app builds sent the phone's local time without a zone
        deadline_str = deadline.isoformat() if isinstance(deadline, datetime.datetime) else str(deadline)

        order_record = {
            "id": new_order_id,
            "order_number": order_number,
            "customer_id": customer_id,
            "customer_name": customer_name,
            "deadline": deadline_str,
            "status": "Confirmed",
            "subtotal": subtotal,
            "total_amount": subtotal,
            "cost_estimate": cost_estimate,
            "paid_amount": paid_amount,
            "remaining_balance": remaining_balance,
            "payment_status": payment_status,
            "delivery_method": delivery_method,
            "customization": customization,
            "notes": notes,
            "items": processed_items,
            "tasks": tasks,
            "payments": payments_list,
            "sync_status": "synced",
            "created_at": utcnow_iso(),
            "updated_at": utcnow_iso()
        }

        FirestoreDB.save_document(business_id, "orders", new_order_id, order_record)

        # Create notification
        notif_id = f"notif_{uuid.uuid4().hex[:8]}"
        FirestoreDB.save_document(business_id, "notifications", notif_id, {
            "id": notif_id,
            "title": f"New Order Confirmed: {order_number}",
            "message": f"Order for {customer_name} due on {deadline_str}.",
            "category": "order",
            "reference_id": str(new_order_id),
            "is_read": False,
            "created_at": utcnow_iso()
        })

        return order_record

    @staticmethod
    def record_payment(
        business_id: str,
        order_id: Any,
        amount: float,
        method: str = "Cash",
        reference: Optional[str] = None,
        notes: Optional[str] = None,
        payment_date: Optional[datetime.datetime] = None,
        db: Any = None
    ) -> Dict[str, Any]:
        order = FirestoreDB.get_document(business_id, "orders", order_id)
        if not order:
            raise ValueError(f"Order #{order_id} not found.")

        if order.get("status") == "Cancelled":
            raise ValueError("This order is cancelled, so a payment cannot be recorded against it.")

        existing_payments = order.get("payments", [])
        paid_so_far = sum(float(p.get("amount", 0.0)) for p in existing_payments if not p.get("reversal_reference"))
        remaining = float(order.get("total_amount", 0.0)) - paid_so_far

        if amount <= 0:
            raise ValueError("Payment amount must be greater than zero.")
        if amount > remaining + 0.01:
            raise ValueError(f"Payment of Rs. {amount:,.0f} exceeds remaining balance of Rs. {remaining:,.0f}.")

        pay_id = f"pay_{uuid.uuid4().hex[:8]}"
        date_str = payment_date.isoformat() if isinstance(payment_date, datetime.datetime) else (payment_date or utcnow_iso())

        payment_data = {
            "id": pay_id,
            "order_id": order_id,
            "amount": amount,
            "method": method,
            "reference": reference,
            "notes": notes,
            "payment_date": date_str,
            "created_at": utcnow_iso()
        }
        FirestoreDB.save_document(business_id, "payments", pay_id, payment_data)

        # Update order balance
        existing_payments.append(payment_data)
        new_paid = paid_so_far + amount
        new_remaining = max(0.0, float(order.get("total_amount", 0.0)) - new_paid)
        order["payments"] = existing_payments
        order["paid_amount"] = new_paid
        order["remaining_balance"] = new_remaining
        order["payment_status"] = "Paid" if new_remaining == 0 else "Partial"
        order["updated_at"] = utcnow_iso()
        FirestoreDB.save_document(business_id, "orders", order_id, order)

        # Notification
        notif_id = f"notif_{uuid.uuid4().hex[:8]}"
        FirestoreDB.save_document(business_id, "notifications", notif_id, {
            "id": notif_id,
            "title": f"Payment Recorded: Rs. {amount:,.0f}",
            "message": f"Payment received for order {order.get('order_number')} via {method}.",
            "category": "finance",
            "reference_id": str(order_id),
            "is_read": False,
            "created_at": utcnow_iso()
        })

        return payment_data

    @staticmethod
    def update_order_status(business_id: str, order_id: Any, new_status: str, db: Any = None) -> Dict[str, Any]:
        order = FirestoreDB.get_document(business_id, "orders", order_id)
        if not order:
            raise ValueError(f"Order #{order_id} not found.")

        valid_statuses = ["New", "Confirmed", "In Progress", "Ready", "Delivered", "Cancelled"]
        if new_status not in valid_statuses:
            raise ValueError(f"Invalid status: {new_status}. Must be one of {valid_statuses}")

        old_status = order.get("status")
        if new_status == old_status:
            return order  # nothing to do; never touch stock twice
        if old_status in ORDER_FINAL_STATUSES:
            raise ValueError(f"A {old_status} order cannot be changed to {new_status}.")
        if new_status != "Cancelled" and ORDER_FLOW.index(new_status) < ORDER_FLOW.index(old_status if old_status in ORDER_FLOW else "New"):
            raise ValueError(f"An order cannot move back from {old_status} to {new_status}.")
        order["status"] = new_status
        order["updated_at"] = utcnow_iso()

        # If cancelled, release reserved stock
        if new_status == "Cancelled" and old_status != "Cancelled":
            for it in order.get("items", []):
                prod_id = it.get("product_id")
                prod = FirestoreDB.get_document(business_id, "products", prod_id) if prod_id else None
                if prod:
                    for mat in prod.get("materials", []):
                        inv_id = mat.get("inventory_item_id")
                        inv = FirestoreDB.get_document(business_id, "inventory", inv_id) if inv_id else None
                        if inv:
                            rel = float(mat.get("required_quantity", 1.0)) * float(it.get("quantity", 1.0))
                            inv["reserved_quantity"] = max(0.0, float(inv.get("reserved_quantity", 0.0)) - rel)
                            FirestoreDB.save_document(business_id, "inventory", inv_id, inv)

        # If delivered or ready, consume stock
        if new_status in ["Ready", "Delivered"] and old_status not in ["Ready", "Delivered"]:
            for it in order.get("items", []):
                prod_id = it.get("product_id")
                prod = FirestoreDB.get_document(business_id, "products", prod_id) if prod_id else None
                if prod:
                    for mat in prod.get("materials", []):
                        inv_id = mat.get("inventory_item_id")
                        inv = FirestoreDB.get_document(business_id, "inventory", inv_id) if inv_id else None
                        if inv:
                            used = float(mat.get("required_quantity", 1.0)) * float(it.get("quantity", 1.0))
                            inv["reserved_quantity"] = max(0.0, float(inv.get("reserved_quantity", 0.0)) - used)
                            inv["quantity"] = max(0.0, float(inv.get("quantity", 0.0)) - used)
                            FirestoreDB.save_document(business_id, "inventory", inv_id, inv)

        FirestoreDB.save_document(business_id, "orders", order_id, order)
        return order

    @staticmethod
    def resolve_order_id(business_id: str, order_ref: Any) -> Any:
        """
        Map the order id the app uses (a number derived from the document id) back to the stored
        document id. Orders created by the assistant or manual form are keyed 'ord_<hex>', so
        looking them up by the app's number directly finds nothing.
        """
        from app.ids import numeric_id
        for o in FirestoreDB.list_documents(business_id, "orders"):
            if str(o.get("id")) == str(order_ref) or str(numeric_id(o.get("id"))) == str(order_ref):
                return o.get("id")
        return order_ref

    @staticmethod
    def find_or_create_customer(business_id: str, name: Optional[str], phone: Optional[str] = None) -> Any:
        """
        Return the id of the customer called `name` (case-insensitive), creating one only if none
        exists. Prevents a duplicate customer record on every order for a returning customer.
        """
        clean_name = (name or "").strip() or "Walk-in Customer"
        customers = FirestoreDB.list_documents(business_id, "customers")
        for c in customers:
            if str(c.get("name", "")).strip().lower() == clean_name.lower():
                return c.get("id")
        # max()+1 (not len()+1) so a new customer can never overwrite an existing id
        new_id = max([int(c["id"]) for c in customers if str(c.get("id", "")).isdigit()] + [0]) + 1
        FirestoreDB.save_document(business_id, "customers", str(new_id), {
            "id": new_id,
            "name": clean_name,
            "phone_optional": phone,
            "created_at": utcnow_iso()
        })
        return new_id

    @staticmethod
    def compute_material_requirements(business_id: str, orders: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Pure calculation (no writes): the materials the given orders need versus current stock.
        Orders whose items are not linked to a catalogue recipe cannot be broken down; they are
        counted in `orders_without_recipe` so callers can say so honestly.
        """
        requirements: Dict[str, Dict[str, Any]] = {}
        orders_without_recipe = 0
        for o in orders:
            has_recipe = False
            for item in o.get("items", []):
                prod_id = item.get("product_id")
                prod = FirestoreDB.get_document(business_id, "products", prod_id) if prod_id else None
                if not prod:
                    continue
                for mat in prod.get("materials", []):
                    has_recipe = True
                    inv_id = str(mat.get("inventory_item_id"))
                    needed = float(mat.get("required_quantity", 1.0)) * float(item.get("quantity", 1.0))
                    if inv_id not in requirements:
                        inv = FirestoreDB.get_document(business_id, "inventory", inv_id)
                        requirements[inv_id] = {
                            "item": inv,
                            "required": 0.0,
                            "unit": mat.get("unit", "units"),
                            "material_name": mat.get("material_name") or (inv.get("name") if inv else "Item")
                        }
                    requirements[inv_id]["required"] += needed
            if not has_recipe:
                orders_without_recipe += 1

        items_list = []
        for inv_id, req in requirements.items():
            inv = req["item"]
            needed = req["required"]
            available = max(0.0, float(inv.get("quantity", 0.0)) if inv else 0.0)
            shortage = max(0.0, needed - available)
            cost_unit = float(inv.get("cost_per_unit", 0.0)) if inv else 100.0
            items_list.append({
                "id": len(items_list) + 1,
                "inventory_item_id": inv_id,
                "material_name": req["material_name"],
                "required_quantity": round(needed, 2),
                "available_quantity": round(available, 2),
                "shortage_quantity": round(shortage, 2),
                "unit": req["unit"],
                "estimated_cost": round(shortage * cost_unit, 2),
                "is_purchased": False
            })
        return {"items": items_list, "orders_without_recipe": orders_without_recipe}

    @staticmethod
    def get_latest_shopping_list(business_id: str) -> Optional[Dict[str, Any]]:
        lists = FirestoreDB.list_documents(business_id, "shopping_lists")
        if not lists:
            return None
        lists.sort(key=lambda x: str(x.get("created_at", "")), reverse=True)
        return lists[0]

    @staticmethod
    def generate_smart_shopping_list(business_id: str, db: Any = None) -> Dict[str, Any]:
        """
        Refresh the business's shopping list from confirmed orders and low stock.
        There is one living list: it is updated in place, and items the owner added by hand
        (is_manual) are carried over so a refresh never throws them away.
        """
        all_orders = FirestoreDB.list_documents(business_id, "orders")
        upcoming = [o for o in all_orders if o.get("status") in ["Confirmed", "In Progress"]]
        computed = BusinessService.compute_material_requirements(business_id, upcoming)
        items_list = list(computed["items"])
        covered = {str(i.get("inventory_item_id")) for i in items_list}

        # Also automatically include low-stock inventory items below threshold
        all_inventory = FirestoreDB.list_documents(business_id, "inventory")
        for inv in all_inventory:
            inv_id = str(inv.get("id"))
            if inv_id in covered:
                continue
            qty = float(inv.get("quantity", 0.0))
            thresh = float(inv.get("low_stock_threshold", 5.0))
            if qty <= thresh:
                shortage = max(1.0, thresh * 2 - qty)
                cost_unit = float(inv.get("cost_per_unit", 100.0))
                items_list.append({
                    "id": len(items_list) + 1,
                    "inventory_item_id": inv_id,
                    "material_name": inv.get("name", "Restock Item"),
                    "required_quantity": round(thresh * 2, 2),
                    "available_quantity": round(qty, 2),
                    "shortage_quantity": round(shortage, 2),
                    "unit": inv.get("unit", "units"),
                    "estimated_cost": round(shortage * cost_unit, 2),
                    "is_purchased": False
                })

        previous = BusinessService.get_latest_shopping_list(business_id)
        if previous:
            for it in previous.get("items", []):
                if it.get("is_manual"):
                    items_list.append(dict(it))
        for idx, it in enumerate(items_list, 1):
            it["id"] = idx

        list_id = previous.get("id") if previous else f"shop_{uuid.uuid4().hex[:8]}"
        shopping_list = {
            "id": list_id,
            "title": f"Shopping List - {datetime.datetime.now().strftime('%b %d, %Y')}",
            "items": items_list,
            "created_at": utcnow_iso()
        }
        FirestoreDB.save_document(business_id, "shopping_lists", list_id, shopping_list)
        return shopping_list

    @staticmethod
    def get_dashboard_summary(business_id: str = "default_business", db: Any = None) -> Dict[str, Any]:
        profile = FirestoreDB.get_business_profile(business_id)
        now = datetime.datetime.now(datetime.timezone.utc)
        start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        start_of_next_month = (start_of_month + datetime.timedelta(days=32)).replace(day=1)
        start_of_prev_month = (start_of_month - datetime.timedelta(days=1)).replace(day=1)
        start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_today = now.replace(hour=23, minute=59, second=59, microsecond=999999)

        all_orders = FirestoreDB.list_documents(business_id, "orders")
        prev_month_revenue = 0.0
        monthly_revenue = 0.0
        monthly_cost = 0.0
        today_orders_count = 0
        pending_orders_count = 0
        orders_count = 0
        total_sales = 0.0
        cash_received = 0.0
        unpaid_amount = 0.0

        for o in all_orders:
            status = o.get("status", "New")
            tot = float(o.get("total_amount", 0.0))
            cost = float(o.get("cost_estimate", 0.0))

            if status != "Cancelled":
                orders_count += 1
                total_sales += tot
                # Money position is taken per order (same source as the Orders tab), so a cancelled
                # order's advance can no longer reduce what other orders still owe.
                paid_here = sum(float(p.get("amount", 0.0)) for p in o.get("payments", []) if not p.get("reversal_reference"))
                cash_received += paid_here
                unpaid_amount += max(0.0, tot - paid_here)
                d_str = o.get("deadline")
                if d_str:
                    d_dt = parse_aware(d_str)
                    if d_dt is not None:
                        if start_of_month <= d_dt < start_of_next_month:
                            monthly_revenue += tot
                            monthly_cost += cost
                        elif start_of_prev_month <= d_dt < start_of_month:
                            prev_month_revenue += tot
                        if start_of_today <= d_dt <= end_of_today:
                            today_orders_count += 1

                if status in ["New", "Confirmed", "In Progress", "Ready"]:
                    pending_orders_count += 1

        all_inventory = FirestoreDB.list_documents(business_id, "inventory")
        low_stock_count = 0
        for inv in all_inventory:
            qty = float(inv.get("quantity", 0.0))
            res = float(inv.get("reserved_quantity", 0.0))
            thresh = float(inv.get("low_stock_threshold", 5.0))
            if (qty - res) <= thresh:
                low_stock_count += 1

        # 7-day sales breakdown: what was booked each day (by when the order was placed, in Pakistan time).
        # Counting by due date left the chart empty, because new orders are always due in the future.
        local_now = now.astimezone(PKT)
        booked: Dict[datetime.date, float] = {}
        for o in all_orders:
            if o.get("status") == "Cancelled":
                continue
            try:
                placed = datetime.datetime.fromisoformat(str(o.get("created_at", "")).replace("Z", "+00:00"))
                if placed.tzinfo is None:
                    placed = placed.replace(tzinfo=datetime.timezone.utc)
                day = placed.astimezone(PKT).date()
                booked[day] = booked.get(day, 0.0) + float(o.get("total_amount", 0.0))
            except Exception:
                pass

        weekly_sales = []
        for i in range(6, -1, -1):
            day_target = local_now - datetime.timedelta(days=i)
            d_sales = booked.get(day_target.date(), 0.0)
            weekly_sales.append({
                "day": day_target.strftime("%a"),
                "sales": d_sales,
                "amount": d_sales,  # kept for older app versions
                "date": day_target.strftime("%Y-%m-%d")
            })

        monthly_profit = max(0.0, monthly_revenue - monthly_cost)
        # Real month-over-month change; 0 when there is no previous month to compare with
        revenue_growth_pct = round((monthly_revenue - prev_month_revenue) / prev_month_revenue * 100.0, 1) if prev_month_revenue > 0 else 0.0

        # Hunar AI Briefing
        if pending_orders_count == 0 and monthly_revenue == 0.0:
            hunar_briefing = "Welcome to Hunar AI! Your business workspace is active. Create your first order or scan WhatsApp inquiries to get started."
        else:
            hunar_briefing = f"Good day {profile.get('owner_name', 'Owner')}! You have {pending_orders_count} pending orders with Rs. {unpaid_amount:,.0f} outstanding. {low_stock_count} ingredients need restocking."

        return {
            "business_name": profile.get("business_name", "My Business"),
            "owner_name": profile.get("owner_name", "Business Owner"),
            "currency": profile.get("currency", "PKR"),
            "monthly_revenue": monthly_revenue,
            "monthly_profit": monthly_profit,
            "revenue_growth_pct": revenue_growth_pct,
            "today_orders_count": today_orders_count,
            "orders_count": orders_count,
            "pending_orders_count": pending_orders_count,
            "unpaid_amount": unpaid_amount,
            "cash_received": cash_received,
            "low_stock_count": low_stock_count,
            "weekly_sales": weekly_sales,
            "hunar_briefing": hunar_briefing,
            "upcoming_priorities": [
                {
                    "title": f"{pending_orders_count} orders currently in pipeline",
                    "subtitle": "Tap to view schedule & workflow",
                    "type": "order"
                },
                {
                    "title": f"Rs. {unpaid_amount:,.0f} balance pending collection",
                    "subtitle": "Follow up with customers",
                    "type": "payment"
                }
            ]
        }
