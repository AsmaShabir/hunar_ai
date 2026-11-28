import datetime
from sqlalchemy.orm import Session
from app.models import (
    BusinessProfile, Customer, Product, InventoryItem, ProductMaterial,
    Order, OrderItem, Payment, Expense, StockMovement, ProductionTask,
    Notification, utcnow
)

def seed_demo_data(db: Session, reset: bool = True):
    if reset:
        # Clear existing data in reverse order of foreign keys
        db.query(StockMovement).delete()
        db.query(ProductionTask).delete()
        db.query(Payment).delete()
        db.query(Expense).delete()
        db.query(OrderItem).delete()
        db.query(Order).delete()
        db.query(ProductMaterial).delete()
        db.query(Product).delete()
        db.query(InventoryItem).delete()
        db.query(Customer).delete()
        db.query(Notification).delete()
        db.query(BusinessProfile).delete()
        db.commit()

    # 1. Business Profile
    profile = BusinessProfile(
        owner_name="Fatima Khan",
        business_name="Sweet Studio by Hunar",
        business_type="Baking and food",
        city="Lahore",
        currency="PKR",
        language="en",
        working_hours="09:00 - 18:00",
        working_days="Mon,Tue,Wed,Thu,Fri,Sat,Sun",
        daily_capacity=5,  # 5 cakes/day max
        default_margin=40.0
    )
    db.add(profile)
    db.flush()

    # 2. Customers (8)
    customers_data = [
        ("Ayesha Tariq", "0300-1234567", "Prefers less sweet, loves chocolate and birthday themes"),
        ("Zainab Malik", "0321-7654321", "Regular weekend client, corporate orders"),
        ("Bilal Ahmed", "0333-9876543", "Always orders cupcakes for family events"),
        ("Hira Farooq", "0312-5551234", "Fond of customized fondant cakes"),
        ("Usman Ali", "0345-4443210", "Anniversary and birthday cakes"),
        ("Sana Mir", "0302-8889900", "Loves red velvet with cream cheese"),
        ("Omar Siddiqui", "0334-1112233", "Prefers delivery to Gulberg Lahore"),
        ("Maryam Nawaz", "0322-9998877", "High-tier customized celebration orders")
    ]
    customers = []
    for name, phone, notes in customers_data:
        c = Customer(name=name, phone_optional=phone, notes=notes)
        db.add(c)
        customers.append(c)
    db.flush()

    # 3. Inventory Materials (12)
    # Ensure at least 2 low-stock shortages (e.g. Dark Chocolate and Heavy Cream)
    materials_data = [
        ("Flour", "kg", 25.0, 4.0, 140.0, 5.0),
        ("Caster Sugar", "kg", 18.0, 3.0, 160.0, 4.0),
        ("Cocoa Powder", "kg", 5.0, 1.0, 1200.0, 1.5),
        ("Dark Chocolate", "kg", 1.8, 1.5, 1800.0, 2.5),  # Low stock! available 0.3 unreserved
        ("Eggs", "dozen", 12.0, 2.0, 360.0, 3.0),
        ("Butter", "kg", 8.0, 2.0, 1400.0, 2.0),
        ("Heavy Cream", "litres", 1.2, 1.0, 950.0, 2.0),  # Low stock! available 0.2 unreserved
        ("Vanilla Extract", "ml", 500.0, 50.0, 2.5, 100.0),
        ("Cream Cheese", "kg", 4.0, 1.0, 2200.0, 1.5),
        ("Baking Powder", "g", 800.0, 100.0, 1.2, 200.0),
        ("Cake Boxes & Boards", "pcs", 30.0, 5.0, 180.0, 10.0),
        ("Fondant (Assorted)", "kg", 6.0, 1.0, 1100.0, 2.0)
    ]
    inventory_items = {}
    for name, unit, qty, reserved, cost, threshold in materials_data:
        inv = InventoryItem(
            name=name,
            unit=unit,
            quantity=qty,
            reserved_quantity=reserved,
            cost_per_unit=cost,
            low_stock_threshold=threshold
        )
        db.add(inv)
        inventory_items[name] = inv
    db.flush()

    # 4. Products (6)
    products_data = [
        ("Chocolate Cake", "Signature moist chocolate sponge with rich fudge ganache", "Cakes", 4500.0, 2200.0, 120),
        ("Vanilla Celebration Cake", "Classic soft vanilla sponge with whipped buttercream", "Cakes", 3000.0, 1400.0, 90),
        ("Red Velvet Deluxe", "Vibrant cocoa buttermilk sponge with creamy cheese frosting", "Cakes", 4200.0, 2000.0, 120),
        ("Nutella Cupcakes Box", "6 fluffy chocolate cupcakes injected with pure Nutella", "Cupcakes", 1800.0, 850.0, 60),
        ("Fudgy Brownies Box", "8 rich Belgian dark chocolate brownies with walnuts", "Brownies", 2200.0, 1050.0, 60),
        ("Custom Fondant Theme Cake", "Hand-crafted themed celebration cake with edible toppers", "Custom", 6500.0, 3100.0, 180)
    ]
    products = {}
    for name, desc, cat, price, cost, minutes in products_data:
        p = Product(
            name=name,
            description=desc,
            category=cat,
            selling_price=price,
            estimated_cost=cost,
            production_minutes=minutes
        )
        db.add(p)
        products[name] = p
    db.flush()

    # 5. Recipe Material Mappings
    # Chocolate Cake recipe
    db.add(ProductMaterial(product_id=products["Chocolate Cake"].id, inventory_item_id=inventory_items["Flour"].id, required_quantity=0.8, unit="kg"))
    db.add(ProductMaterial(product_id=products["Chocolate Cake"].id, inventory_item_id=inventory_items["Caster Sugar"].id, required_quantity=0.6, unit="kg"))
    db.add(ProductMaterial(product_id=products["Chocolate Cake"].id, inventory_item_id=inventory_items["Cocoa Powder"].id, required_quantity=0.25, unit="kg"))
    db.add(ProductMaterial(product_id=products["Chocolate Cake"].id, inventory_item_id=inventory_items["Dark Chocolate"].id, required_quantity=0.5, unit="kg"))
    db.add(ProductMaterial(product_id=products["Chocolate Cake"].id, inventory_item_id=inventory_items["Butter"].id, required_quantity=0.4, unit="kg"))
    db.add(ProductMaterial(product_id=products["Chocolate Cake"].id, inventory_item_id=inventory_items["Heavy Cream"].id, required_quantity=0.4, unit="litres"))
    db.add(ProductMaterial(product_id=products["Chocolate Cake"].id, inventory_item_id=inventory_items["Cake Boxes & Boards"].id, required_quantity=1.0, unit="pcs"))

    # Vanilla Cake recipe
    db.add(ProductMaterial(product_id=products["Vanilla Celebration Cake"].id, inventory_item_id=inventory_items["Flour"].id, required_quantity=0.6, unit="kg"))
    db.add(ProductMaterial(product_id=products["Vanilla Celebration Cake"].id, inventory_item_id=inventory_items["Caster Sugar"].id, required_quantity=0.5, unit="kg"))
    db.add(ProductMaterial(product_id=products["Vanilla Celebration Cake"].id, inventory_item_id=inventory_items["Butter"].id, required_quantity=0.35, unit="kg"))
    db.add(ProductMaterial(product_id=products["Vanilla Celebration Cake"].id, inventory_item_id=inventory_items["Vanilla Extract"].id, required_quantity=20.0, unit="ml"))
    db.add(ProductMaterial(product_id=products["Vanilla Celebration Cake"].id, inventory_item_id=inventory_items["Cake Boxes & Boards"].id, required_quantity=1.0, unit="pcs"))

    # Red Velvet recipe
    db.add(ProductMaterial(product_id=products["Red Velvet Deluxe"].id, inventory_item_id=inventory_items["Flour"].id, required_quantity=0.7, unit="kg"))
    db.add(ProductMaterial(product_id=products["Red Velvet Deluxe"].id, inventory_item_id=inventory_items["Cream Cheese"].id, required_quantity=0.5, unit="kg"))
    db.add(ProductMaterial(product_id=products["Red Velvet Deluxe"].id, inventory_item_id=inventory_items["Butter"].id, required_quantity=0.3, unit="kg"))
    db.add(ProductMaterial(product_id=products["Red Velvet Deluxe"].id, inventory_item_id=inventory_items["Cake Boxes & Boards"].id, required_quantity=1.0, unit="pcs"))
    db.flush()

    # 6. Realistic 10 Orders relative to today
    now = utcnow()
    # 3 past delivered orders
    # 1 ready order today
    # 2 confirmed orders tomorrow (near capacity)
    # 2 confirmed orders on Sunday
    # 1 cancelled order
    # 1 in-progress order

    orders_specs = [
        # 1. Past Delivered
        ("HN-0001", customers[0].id, now - datetime.timedelta(days=6), "Delivered", products["Chocolate Cake"], 1, "Less sweet, Happy Birthday Ayesha", 4500.0, 2200.0, 4500.0, "Cash"),
        # 2. Past Delivered
        ("HN-0002", customers[1].id, now - datetime.timedelta(days=4), "Delivered", products["Vanilla Celebration Cake"], 2, "Office Anniversary party", 6000.0, 2800.0, 6000.0, "Bank Transfer"),
        # 3. Past Delivered
        ("HN-0003", customers[2].id, now - datetime.timedelta(days=3), "Delivered", products["Nutella Cupcakes Box"], 2, "Family gathering", 3600.0, 1700.0, 3600.0, "JazzCash"),
        # 4. Delivered
        ("HN-0004", customers[3].id, now - datetime.timedelta(days=2), "Delivered", products["Fudgy Brownies Box"], 1, "Warm box", 2200.0, 1050.0, 2200.0, "Cash"),
        # 5. Delivered
        ("HN-0005", customers[4].id, now - datetime.timedelta(days=1), "Delivered", products["Red Velvet Deluxe"], 1, "Silver sprinkle border", 4200.0, 2000.0, 4200.0, "Easypaisa"),
        # 6. Ready today
        ("HN-0006", customers[5].id, now.replace(hour=17, minute=0), "Ready", products["Chocolate Cake"], 1, "Gold topper, Happy Birthday Sana", 4500.0, 2200.0, 2000.0, "Easypaisa"),  # Partial: Rs 2000 paid, 2500 remaining
        # 7. In Progress tomorrow 11 AM
        ("HN-0007", customers[6].id, now + datetime.timedelta(days=1, hours=2), "In Progress", products["Vanilla Celebration Cake"], 1, "Pink flowers with text", 3000.0, 1400.0, 1500.0, "Cash"),  # Partial
        # 8. Confirmed tomorrow 4 PM
        ("HN-0008", customers[7].id, now + datetime.timedelta(days=1, hours=6), "Confirmed", products["Custom Fondant Theme Cake"], 1, "Unicorn theme pastel colors", 6500.0, 3100.0, 3000.0, "Bank Transfer"),
        # 9. Confirmed tomorrow 6 PM (Creating near-capacity schedule for tomorrow!)
        ("HN-0009", customers[1].id, now + datetime.timedelta(days=1, hours=8), "Confirmed", products["Nutella Cupcakes Box"], 3, "Kids birthday pack", 5400.0, 2550.0, 0.0, "Cash"),  # Unpaid
        # 10. Cancelled
        ("HN-0010", customers[3].id, now - datetime.timedelta(days=1), "Cancelled", products["Red Velvet Deluxe"], 1, "Customer had to travel", 4200.0, 2000.0, 0.0, "Cash"),
        # 11. Signature demo order reference for Ayesha Tariq (HN-0012)
        ("HN-0012", customers[0].id, now + datetime.timedelta(days=2, hours=4), "Confirmed", products["Chocolate Cake"], 1, "Pink theme Happy Birthday Ayesha, 3 pound", 4500.0, 2200.0, 0.0, "Cash"),
    ]

    for ord_num, cust_id, deadline, status, product, qty, custom, total, cost, paid, method in orders_specs:
        o = Order(
            order_number=ord_num,
            customer_id=cust_id,
            deadline=deadline,
            status=status,
            subtotal=total,
            total_amount=total,
            cost_estimate=cost,
            customization=custom,
            delivery_method="Pickup",
            notes=f"Order created for {ord_num}"
        )
        db.add(o)
        db.flush()

        db.add(OrderItem(
            order_id=o.id,
            product_id=product.id,
            quantity=qty,
            unit_price=product.selling_price,
            estimated_unit_cost=product.estimated_cost,
            notes=custom
        ))

        # Add production task
        db.add(ProductionTask(
            order_id=o.id,
            title=f"Prepare: {product.name}",
            duration_minutes=product.production_minutes,
            scheduled_start=deadline - datetime.timedelta(minutes=product.production_minutes + 60),
            scheduled_end=deadline - datetime.timedelta(minutes=30),
            status="Completed" if status == "Delivered" else ("In Progress" if status in ["In Progress", "Ready"] else "Pending")
        ))

        # Payments
        if paid > 0:
            db.add(Payment(
                order_id=o.id,
                amount=paid,
                method=method,
                reference=f"REC-{ord_num}",
                payment_date=deadline - datetime.timedelta(hours=12),
                notes="Recorded payment"
            ))

    # 7. Recorded Expenses
    expenses_data = [
        ("Raw Ingredients Bulk Purchase", "Ingredients", 8500.0, now - datetime.timedelta(days=5), "Operational", "Akbari Mandi bulk shopping"),
        ("Packaging Boxes & Custom Ribbons", "Packaging", 3200.0, now - datetime.timedelta(days=4), "Operational", "100 cake boxes"),
        ("Baking Gas Cylinder Refill", "Gas", 2800.0, now - datetime.timedelta(days=3), "Operational", "Kitchen LPG cylinder"),
        ("Dairy Cream & Butter", "Ingredients", 4500.0, now - datetime.timedelta(days=2), "Operational", "Fresh dairy supply"),
        ("Electricity Bill Contribution", "Electricity", 3500.0, now - datetime.timedelta(days=1), "Operational", "Monthly estimated baking allocation")
    ]
    for title, cat, amt, exp_date, acc_type, notes in expenses_data:
        db.add(Expense(
            title=title,
            category=cat,
            amount=amt,
            expense_date=exp_date,
            accounting_type=acc_type,
            notes=notes
        ))

    # 8. Notifications
    db.add(Notification(
        title="Welcome to Hunar AI",
        message="Sweet Studio by Hunar workspace is active and ready to assist you.",
        category="briefing",
        is_read=False
    ))
    db.add(Notification(
        title="Low Stock Warning",
        message="Dark Chocolate is below safe buffer. Only 1.8 kg in stock (1.5 kg reserved).",
        category="inventory",
        is_read=False
    ))
    db.add(Notification(
        title="Outstanding Balance Alert",
        message="Zainab Malik has Rs. 5,400 pending for order HN-0009.",
        category="finance",
        is_read=False
    ))

    db.commit()
    print("Database successfully seeded with demo business Sweet Studio by Hunar!")
