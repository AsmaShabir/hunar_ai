import datetime
import json
import uuid
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models import (
    BusinessProfile, Customer, Product, InventoryItem, ProductMaterial,
    Order, OrderItem, Payment, Expense, StockMovement, ProductionTask,
    ShoppingList, ShoppingListItem, AgentAction, AgentActivityLog, Notification,
    utcnow
)
from app.schemas import PricingCalculationResponse, PricingCalculationRequest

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
        
        # Recommended selling price = Total cost / (1 - desired margin as a decimal)
        recommended_price = total_cost / (1.0 - margin_decimal)
        
        # Configured rounding (e.g. to next Rs. 50)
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
    def get_or_create_business_profile(db: Session) -> BusinessProfile:
        profile = db.query(BusinessProfile).first()
        if not profile:
            profile = BusinessProfile()
            db.add(profile)
            db.commit()
            db.refresh(profile)
        return profile

    @staticmethod
    def check_schedule_capacity(db: Session, target_date: datetime.datetime, duration_minutes: int = 120) -> Dict[str, Any]:
        profile = BusinessService.get_or_create_business_profile(db)
        
        # Start and end of target day (local / UTC)
        day_start = target_date.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = target_date.replace(hour=23, minute=59, second=59, microsecond=999999)
        
        # Count non-cancelled orders on this day
        existing_orders = db.query(Order).filter(
            Order.deadline >= day_start,
            Order.deadline <= day_end,
            Order.status != "Cancelled"
        ).all()
        
        orders_count = len(existing_orders)
        workload_minutes = sum(
            sum(t.duration_minutes for t in o.tasks) if o.tasks else 120 
            for o in existing_orders
        )
        
        capacity = profile.daily_capacity
        has_conflict = (orders_count >= capacity)
        
        suggested_alt = None
        if has_conflict:
            # Check next day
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
    def check_required_materials_for_product(db: Session, product_id: int, quantity: float = 1.0) -> Dict[str, Any]:
        product = db.query(Product).filter(Product.id == product_id).first()
        if not product:
            return {"error": "Product not found", "available": False, "shortages": []}

        shortages = []
        material_details = []
        is_sufficient = True

        for mat in product.materials:
            inv = mat.inventory_item
            req_qty = mat.required_quantity * quantity
            available = inv.quantity - inv.reserved_quantity
            has_enough = available >= req_qty
            
            detail = {
                "inventory_item_id": inv.id,
                "material_name": inv.name,
                "required": req_qty,
                "available": max(0.0, available),
                "unit": mat.unit,
                "has_enough": has_enough,
                "shortage": max(0.0, req_qty - available),
                "cost_per_unit": inv.cost_per_unit,
                "estimated_purchase_cost": max(0.0, req_qty - available) * inv.cost_per_unit
            }
            material_details.append(detail)
            if not has_enough:
                is_sufficient = False
                shortages.append(detail)

        return {
            "product_name": product.name,
            "quantity": quantity,
            "is_sufficient": is_sufficient,
            "materials": material_details,
            "shortages": shortages
        }

    @staticmethod
    def create_order(
        db: Session,
        customer_id: int,
        deadline: datetime.datetime,
        items: List[Dict[str, Any]],
        customization: Optional[str] = None,
        delivery_method: str = "Pickup",
        notes: Optional[str] = None,
        advance_payment: float = 0.0,
        payment_method: str = "Cash"
    ) -> Order:
        # Generate sequential order number HN-XXXX
        order_count = db.query(func.count(Order.id)).scalar() or 0
        order_number = f"HN-{(order_count + 1):04d}"

        subtotal = 0.0
        cost_estimate = 0.0

        db_order = Order(
            order_number=order_number,
            customer_id=customer_id,
            deadline=deadline,
            status="Confirmed",
            subtotal=0.0,
            total_amount=0.0,
            cost_estimate=0.0,
            customization=customization,
            delivery_method=delivery_method,
            notes=notes
        )
        db.add(db_order)
        db.flush()

        for item_data in items:
            product_id = item_data.get("product_id")
            qty = float(item_data.get("quantity", 1.0))
            price = float(item_data.get("unit_price", 0.0))
            cost = float(item_data.get("estimated_unit_cost", 0.0))

            product = None
            if product_id:
                product = db.query(Product).filter(Product.id == product_id).first()
                if product and price == 0.0:
                    price = product.selling_price
                if product and cost == 0.0:
                    cost = product.estimated_cost

            subtotal += price * qty
            cost_estimate += cost * qty

            order_item = OrderItem(
                order_id=db_order.id,
                product_id=product_id,
                quantity=qty,
                unit_price=price,
                estimated_unit_cost=cost,
                notes=item_data.get("notes")
            )
            db.add(order_item)

            # Reserve materials
            if product:
                for mat in product.materials:
                    inv = mat.inventory_item
                    reserve_amount = mat.required_quantity * qty
                    inv.reserved_quantity += reserve_amount
                    db.add(StockMovement(
                        inventory_item_id=inv.id,
                        movement_type="RESERVATION",
                        quantity=reserve_amount,
                        linked_order_id=db_order.id,
                        reference=f"Reserved for order {db_order.order_number}"
                    ))

                # Create production task
                db.add(ProductionTask(
                    order_id=db_order.id,
                    title=f"Bake & Decorate: {product.name}",
                    duration_minutes=product.production_minutes,
                    scheduled_start=deadline - datetime.timedelta(minutes=product.production_minutes + 60),
                    scheduled_end=deadline - datetime.timedelta(minutes=30),
                    status="Pending"
                ))

        db_order.subtotal = subtotal
        db_order.total_amount = subtotal
        db_order.cost_estimate = cost_estimate

        # Record advance payment if provided
        if advance_payment > 0:
            db.add(Payment(
                order_id=db_order.id,
                amount=advance_payment,
                method=payment_method,
                reference=f"ADV-{db_order.order_number}",
                notes="Advance payment on confirmation",
                payment_date=utcnow()
            ))

        # Create local notification
        db.add(Notification(
            title=f"New Order Confirmed: {db_order.order_number}",
            message=f"Order for {db_order.customer.name if db_order.customer else 'Customer'} due on {deadline.strftime('%b %d, %I:%M %p')}.",
            category="order",
            reference_id=str(db_order.id),
            reference_type="order"
        ))

        db.commit()
        db.refresh(db_order)
        return db_order

    @staticmethod
    def record_payment(
        db: Session,
        order_id: int,
        amount: float,
        method: str = "Cash",
        reference: Optional[str] = None,
        notes: Optional[str] = None,
        payment_date: Optional[datetime.datetime] = None
    ) -> Payment:
        order = db.query(Order).filter(Order.id == order_id).first()
        if not order:
            raise ValueError(f"Order #{order_id} not found.")

        # Calculate already paid
        paid_so_far = sum(p.amount for p in order.payments if not p.reversal_reference)
        remaining = order.total_amount - paid_so_far

        if amount <= 0:
            raise ValueError("Payment amount must be greater than zero.")
        if amount > remaining + 0.01:
            raise ValueError(f"Payment of Rs. {amount:,.0f} exceeds remaining balance of Rs. {remaining:,.0f}.")

        # Check duplicate reference
        if reference:
            existing = db.query(Payment).filter(
                Payment.order_id == order_id,
                Payment.reference == reference,
                Payment.reversal_reference == None
            ).first()
            if existing:
                raise ValueError(f"Payment reference '{reference}' has already been recorded for this order.")

        payment = Payment(
            order_id=order_id,
            amount=amount,
            method=method,
            reference=reference,
            notes=notes,
            payment_date=payment_date or utcnow()
        )
        db.add(payment)

        # Notify
        db.add(Notification(
            title=f"Payment Recorded: Rs. {amount:,.0f}",
            message=f"Payment received for order {order.order_number} via {method}.",
            category="finance",
            reference_id=str(order.id),
            reference_type="payment"
        ))

        db.commit()
        db.refresh(payment)
        return payment

    @staticmethod
    def update_order_status(db: Session, order_id: int, new_status: str) -> Order:
        order = db.query(Order).filter(Order.id == order_id).first()
        if not order:
            raise ValueError(f"Order #{order_id} not found.")

        valid_statuses = ["New", "Confirmed", "In Progress", "Ready", "Delivered", "Cancelled"]
        if new_status not in valid_statuses:
            raise ValueError(f"Invalid status: {new_status}. Must be one of {valid_statuses}")

        old_status = order.status
        order.status = new_status

        # If delivered or ready (production complete), consume reserved materials
        if new_status in ["Ready", "Delivered"] and old_status not in ["Ready", "Delivered"]:
            for item in order.items:
                if item.product:
                    for mat in item.product.materials:
                        inv = mat.inventory_item
                        qty_used = mat.required_quantity * item.quantity
                        inv.reserved_quantity = max(0.0, inv.reserved_quantity - qty_used)
                        inv.quantity = max(0.0, inv.quantity - qty_used)
                        db.add(StockMovement(
                            inventory_item_id=inv.id,
                            movement_type="CONSUMPTION",
                            quantity=qty_used,
                            linked_order_id=order.id,
                            reference=f"Consumed for {order.order_number}"
                        ))

        # If cancelled, release reservations
        if new_status == "Cancelled" and old_status != "Cancelled":
            for item in order.items:
                if item.product:
                    for mat in item.product.materials:
                        inv = mat.inventory_item
                        qty_rel = mat.required_quantity * item.quantity
                        inv.reserved_quantity = max(0.0, inv.reserved_quantity - qty_rel)
                        db.add(StockMovement(
                            inventory_item_id=inv.id,
                            movement_type="RELEASE",
                            quantity=qty_rel,
                            linked_order_id=order.id,
                            reference=f"Released from cancelled order {order.order_number}"
                        ))

        db.commit()
        db.refresh(order)
        return order

    @staticmethod
    def generate_smart_shopping_list(db: Session) -> ShoppingList:
        # Get all upcoming confirmed or in-progress orders
        upcoming_orders = db.query(Order).filter(
            Order.status.in_(["Confirmed", "In Progress"])
        ).all()

        material_requirements: Dict[int, Dict[str, Any]] = {}

        for o in upcoming_orders:
            for item in o.items:
                if item.product:
                    for mat in item.product.materials:
                        inv_id = mat.inventory_item_id
                        needed = mat.required_quantity * item.quantity
                        if inv_id not in material_requirements:
                            material_requirements[inv_id] = {
                                "item": mat.inventory_item,
                                "required": 0.0,
                                "unit": mat.unit
                            }
                        material_requirements[inv_id]["required"] += needed

        shopping_list = ShoppingList(
            name=f"Shopping List - {datetime.datetime.now().strftime('%b %d, %Y')}",
            status="Pending"
        )
        db.add(shopping_list)
        db.flush()

        for inv_id, req_data in material_requirements.items():
            inv = req_data["item"]
            needed = req_data["required"]
            available = max(0.0, inv.quantity)
            shortage = max(0.0, needed - available)
            cost = shortage * inv.cost_per_unit

            db.add(ShoppingListItem(
                list_id=shopping_list.id,
                inventory_item_id=inv.id,
                material_name=inv.name,
                required_quantity=round(needed, 2),
                available_quantity=round(available, 2),
                shortage_quantity=round(shortage, 2),
                unit=req_data["unit"],
                estimated_cost=round(cost, 2),
                is_purchased=False
            ))

        db.commit()
        db.refresh(shopping_list)
        return shopping_list

    @staticmethod
    def get_dashboard_summary(db: Session) -> Dict[str, Any]:
        profile = BusinessService.get_or_create_business_profile(db)
        now = utcnow()
        start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_today = now.replace(hour=23, minute=59, second=59, microsecond=999999)

        # Non-cancelled orders this month
        month_orders = db.query(Order).filter(
            Order.deadline >= start_of_month,
            Order.status != "Cancelled"
        ).all()

        monthly_revenue = sum(o.total_amount for o in month_orders)
        monthly_cost = sum(o.cost_estimate for o in month_orders)
        
        # Expenses recorded this month
        month_expenses = db.query(Expense).filter(
            Expense.expense_date >= start_of_month
        ).all()
        total_month_expenses = sum(e.amount for e in month_expenses)
        
        # Monthly profit = total_amount - cost_estimate (or net with expenses)
        monthly_profit = max(0.0, monthly_revenue - monthly_cost)

        # Today's orders
        today_orders = db.query(Order).filter(
            Order.deadline >= start_of_today,
            Order.deadline <= end_of_today,
            Order.status != "Cancelled"
        ).count()

        # Pending orders (not Delivered and not Cancelled)
        pending_orders = db.query(Order).filter(
            Order.status.in_(["New", "Confirmed", "In Progress", "Ready"])
        ).count()

        # Outstanding balances
        all_active_orders = db.query(Order).filter(Order.status != "Cancelled").all()
        total_sales = sum(o.total_amount for o in all_active_orders)
        total_payments = db.query(func.sum(Payment.amount)).filter(Payment.reversal_reference == None).scalar() or 0.0
        unpaid_amount = max(0.0, total_sales - total_payments)

        # Low stock items
        low_stock_count = db.query(InventoryItem).filter(
            (InventoryItem.quantity - InventoryItem.reserved_quantity) <= InventoryItem.low_stock_threshold
        ).count()

        # Weekly sales (last 7 days)
        weekly_sales = []
        for i in range(6, -1, -1):
            day_target = now - datetime.timedelta(days=i)
            d_start = day_target.replace(hour=0, minute=0, second=0, microsecond=0)
            d_end = day_target.replace(hour=23, minute=59, second=59, microsecond=999999)
            d_orders = db.query(Order).filter(
                Order.deadline >= d_start,
                Order.deadline <= d_end,
                Order.status != "Cancelled"
            ).all()
            d_rev = sum(o.total_amount for o in d_orders)
            weekly_sales.append({
                "day": day_target.strftime("%a"),
                "date": day_target.strftime("%Y-%m-%d"),
                "sales": float(d_rev)
            })

        # Tomorrow orders count for briefing
        tmrw_start = start_of_today + datetime.timedelta(days=1)
        tmrw_end = end_of_today + datetime.timedelta(days=1)
        tmrw_count = db.query(Order).filter(
            Order.deadline >= tmrw_start,
            Order.deadline <= tmrw_end,
            Order.status != "Cancelled"
        ).count()

        briefing = (
            f"You have {tmrw_count} orders due tomorrow. "
            f"You have Rs. {int(unpaid_amount):,} in outstanding balances, "
            f"and {low_stock_count} ingredients are running low on stock."
        )

        # Upcoming priorities
        priorities = []
        upcoming_deadlines = db.query(Order).filter(
            Order.status.in_(["Confirmed", "In Progress"]),
            Order.deadline >= start_of_today
        ).order_by(Order.deadline.asc()).limit(3).all()

        for o in upcoming_deadlines:
            priorities.append({
                "type": "order",
                "title": f"Order {o.order_number} deadline",
                "description": f"{o.customer.name} - {o.customization or 'Cake order'} due {o.deadline.strftime('%a %I:%M %p')}",
                "priority": "High"
            })

        if low_stock_count > 0:
            low_items = db.query(InventoryItem).filter(
                (InventoryItem.quantity - InventoryItem.reserved_quantity) <= InventoryItem.low_stock_threshold
            ).limit(2).all()
            for li in low_items:
                priorities.append({
                    "type": "inventory",
                    "title": f"Low stock: {li.name}",
                    "description": f"Only {li.quantity - li.reserved_quantity:.1f} {li.unit} remaining.",
                    "priority": "Medium"
                })

        return {
            "business_name": profile.business_name,
            "owner_name": profile.owner_name,
            "currency": profile.currency,
            "monthly_revenue": float(monthly_revenue),
            "monthly_profit": float(monthly_profit),
            "revenue_growth_pct": 12.0,  # +12% this month
            "today_orders_count": today_orders,
            "pending_orders_count": pending_orders,
            "unpaid_amount": float(unpaid_amount),
            "low_stock_count": low_stock_count,
            "weekly_sales": weekly_sales,
            "hunar_briefing": briefing,
            "upcoming_priorities": priorities
        }
