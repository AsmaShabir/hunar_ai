import datetime
from typing import Any
from app.firestore_db import FirestoreDB, utcnow_iso

def seed_demo_data(business_id: Any = "default_business", db: Any = None, reset: bool = True):
    if not isinstance(business_id, str) or not business_id:
        business_id = "default_business"
    if reset:
        FirestoreDB.clear_business_data(business_id)

    # 1. Business Profile
    FirestoreDB.save_business_profile(business_id, {
        "id": 1,
        "owner_name": "Fatima Khan",
        "business_name": "Sweet Studio by Hunar",
        "business_type": "Baking and food",
        "city": "Lahore",
        "currency": "PKR",
        "language": "en",
        "working_hours": "09:00 - 18:00",
        "working_days": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
        "daily_capacity": 5,
        "default_margin": 40.0,
        "created_at": utcnow_iso(),
        "updated_at": utcnow_iso()
    })

    # 2. Customers
    customers_data = [
        ("Ayesha Tariq", "0300-1234567", "Prefers less sweet, loves chocolate and birthday themes"),
        ("Zainab Malik", "0321-7654321", "Regular weekend client, corporate orders"),
        ("Bilal Ahmed", "0333-9876543", "Always orders cupcakes for family events"),
        ("Hira Farooq", "0312-5551234", "Fond of customized fondant cakes"),
        ("Usman Ali", "0345-4443210", "Anniversary and birthday cakes"),
        ("Sana Mir", "0302-8889900", "Loves red velvet with cream cheese"),
        ("Omar Siddiqui", "0334-1112233", "Prefers delivery to Gulberg Lahore"),
        ("Maryam Javed", "0311-2223344", "Kids birthday themes specialist")
    ]
    for idx, (name, phone, notes) in enumerate(customers_data, 1):
        FirestoreDB.save_document(business_id, "customers", str(idx), {
            "id": idx,
            "name": name,
            "phone_optional": phone,
            "notes": notes,
            "created_at": utcnow_iso()
        })

    # 3. Inventory Items
    inventory_data = [
        (1, "All-Purpose Flour", 25.0, "kg", 180.0, 5.0),
        (2, "Caster Sugar", 20.0, "kg", 160.0, 5.0),
        (3, "Cocoa Powder", 4.0, "kg", 1200.0, 2.0),
        (4, "Dairy Butter (Unsalted)", 8.0, "kg", 1600.0, 3.0),
        (5, "Dark Belgian Chocolate", 3.0, "kg", 2400.0, 2.0),
        (6, "Baking Powder", 1.5, "kg", 450.0, 0.5),
        (7, "Eggs", 60.0, "pcs", 30.0, 20.0),
        (8, "Heavy Whipping Cream", 6.0, "litres", 900.0, 3.0),
        (9, "Vanilla Extract", 0.8, "litres", 2200.0, 0.2),
        (10, "Cake Packaging Boxes (8x8)", 15.0, "pcs", 120.0, 5.0),
        (11, "Ribbons & Birthday Toppers", 25.0, "pcs", 80.0, 10.0),
        (12, "Nutella Spread", 3.5, "kg", 2100.0, 1.0)
    ]
    for item_id, name, qty, unit, cost, threshold in inventory_data:
        FirestoreDB.save_document(business_id, "inventory", str(item_id), {
            "id": item_id,
            "name": name,
            "quantity": qty,
            "reserved_quantity": 0.0,
            "unit": unit,
            "cost_per_unit": cost,
            "low_stock_threshold": threshold,
            "updated_at": utcnow_iso()
        })

    # 4. Products
    products_data = [
        (1, "Chocolate Cake", "Rich moist chocolate cake with dark chocolate ganache", "Cakes", 4500.0, 2200.0, 180),
        (2, "Vanilla Celebration Cake", "Fluffy vanilla sponge with whipped cream & berries", "Cakes", 3800.0, 1800.0, 150),
        (3, "Red Velvet Deluxe", "Classic red velvet with cream cheese frosting", "Cakes", 4800.0, 2400.0, 180),
        (4, "Nutella Cupcakes Box", "Box of 6 cupcakes with rich Nutella core", "Cupcakes", 1800.0, 850.0, 90),
        (5, "Fudgy Brownies Box", "Box of 6 chewy Belgian dark chocolate brownies", "Brownies", 2200.0, 1050.0, 90)
    ]
    for p_id, name, desc, cat, price, cost, mins in products_data:
        FirestoreDB.save_document(business_id, "products", str(p_id), {
            "id": p_id,
            "name": name,
            "description": desc,
            "category": cat,
            "selling_price": price,
            "estimated_cost": cost,
            "production_minutes": mins,
            "materials": [
                {"id": 1, "inventory_item_id": 1, "material_name": "All-Purpose Flour", "required_quantity": 0.5, "unit": "kg"},
                {"id": 2, "inventory_item_id": 2, "material_name": "Caster Sugar", "required_quantity": 0.4, "unit": "kg"}
            ],
            "created_at": utcnow_iso()
        })

    # 5. Seed orders for demo
    now = datetime.datetime.now(datetime.timezone.utc)
    sample_orders = [
        (1, "HN-0001", 1, "Ayesha Tariq", "0300-1234567", now + datetime.timedelta(days=2), "Confirmed", 4500.0, 2200.0, 2000.0, 2500.0, "Partial", "Pickup", "Pink theme, Happy Birthday Ayesha"),
        (2, "HN-0002", 2, "Zainab Malik", "0321-7654321", now + datetime.timedelta(days=3), "In Progress", 6000.0, 3100.0, 6000.0, 0.0, "Paid", "Delivery", "Office Anniversary chocolate cake"),
        (3, "HN-0003", 3, "Bilal Ahmed", "0333-9876543", now + datetime.timedelta(days=4), "Confirmed", 3600.0, 1700.0, 1000.0, 2600.0, "Partial", "Pickup", "2 boxes nutella cupcakes"),
        (4, "HN-0004", 4, "Hira Farooq", "0312-5551234", now + datetime.timedelta(days=1), "Ready", 5500.0, 2800.0, 5500.0, 0.0, "Paid", "Pickup", "Floral design butter cake"),
        (5, "HN-0005", 5, "Usman Ali", "0345-4443210", now - datetime.timedelta(days=2), "Delivered", 4500.0, 2200.0, 4500.0, 0.0, "Paid", "Delivery", "Birthday red velvet cake"),
        (6, "HN-0006", 6, "Sana Mir", "0302-8889900", now - datetime.timedelta(days=1), "Delivered", 2200.0, 1050.0, 2200.0, 0.0, "Paid", "Pickup", "Belgian chocolate brownies box")
    ]
    for o_id, ord_num, c_id, c_name, c_phone, dline, status, total, cost, paid, rem, pay_st, del_m, custom in sample_orders:
        booked_at = (now - datetime.timedelta(days=6 - o_id)).isoformat()  # booked over the past week
        FirestoreDB.save_document(business_id, "orders", str(o_id), {
            "id": o_id,
            "order_number": ord_num,
            "customer_id": c_id,
            "customer_name": c_name,
            "customer_phone": c_phone,
            "deadline": dline.isoformat(),
            "status": status,
            "subtotal": total,
            "total_amount": total,
            "cost_estimate": cost,
            "paid_amount": paid,
            "remaining_balance": rem,
            "payment_status": pay_st,
            "delivery_method": del_m,
            "customization": custom,
            "items": [
                {
                    "id": o_id,
                    "product_id": 1,
                    "product_name": "Chocolate Cake",
                    "quantity": 1.0,
                    "unit_price": total,
                    "estimated_unit_cost": cost,
                    "subtotal": total,
                    "notes": custom
                }
            ],
            "payments": [
                {
                    "id": o_id,
                    "order_id": o_id,
                    "amount": paid,
                    "method": "Cash",
                    "reference": f"ADV-{ord_num}",
                    "payment_date": utcnow_iso()
                }
            ] if paid > 0 else [],
            "tasks": [],
            "created_at": booked_at,
            "updated_at": utcnow_iso()
        })
    print(f"Database successfully seeded for business '{business_id}'!")
