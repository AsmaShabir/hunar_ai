import datetime
import uuid
from sqlalchemy import Column, Integer, Float, String, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from app.database import Base

def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)

def generate_uuid():
    return str(uuid.uuid4())

class BusinessProfile(Base):
    __tablename__ = "business_profile"
    id = Column(Integer, primary_key=True, index=True)
    owner_name = Column(String(100), default="Business Owner")
    business_name = Column(String(100), default="My Business")
    business_type = Column(String(50), default="Home Business")
    logo_path = Column(String(255), nullable=True)
    city = Column(String(50), default="Lahore")
    currency = Column(String(10), default="PKR")
    language = Column(String(10), default="en")
    working_hours = Column(String(50), default="09:00 - 18:00")
    working_days = Column(String(100), default="Mon,Tue,Wed,Thu,Fri,Sat,Sun")
    daily_capacity = Column(Integer, default=5)  # max units/day
    default_margin = Column(Float, default=40.0)  # desired percentage
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

class Customer(Base):
    __tablename__ = "customers"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    phone_optional = Column(String(30), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    orders = relationship("Order", back_populates="customer", cascade="all, delete-orphan")

class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False, index=True)
    description = Column(Text, nullable=True)
    category = Column(String(50), default="Cakes")
    image_path = Column(String(255), nullable=True)
    selling_price = Column(Float, nullable=False, default=0.0)
    estimated_cost = Column(Float, nullable=False, default=0.0)
    production_minutes = Column(Integer, default=120)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    materials = relationship("ProductMaterial", back_populates="product", cascade="all, delete-orphan")
    order_items = relationship("OrderItem", back_populates="product")

class InventoryItem(Base):
    __tablename__ = "inventory_items"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    unit = Column(String(20), nullable=False)  # kg, g, dozen, pcs, ml
    quantity = Column(Float, default=0.0)
    reserved_quantity = Column(Float, default=0.0)
    cost_per_unit = Column(Float, default=0.0)
    low_stock_threshold = Column(Float, default=2.0)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    product_materials = relationship("ProductMaterial", back_populates="inventory_item")
    stock_movements = relationship("StockMovement", back_populates="inventory_item")

class ProductMaterial(Base):
    __tablename__ = "product_materials"
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    inventory_item_id = Column(Integer, ForeignKey("inventory_items.id", ondelete="CASCADE"), nullable=False)
    required_quantity = Column(Float, nullable=False)
    unit = Column(String(20), nullable=False)

    product = relationship("Product", back_populates="materials")
    inventory_item = relationship("InventoryItem", back_populates="product_materials")

class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(30), unique=True, index=True, nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    deadline = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(30), default="New", index=True)  # New, Confirmed, In Progress, Ready, Delivered, Cancelled
    subtotal = Column(Float, default=0.0)
    total_amount = Column(Float, default=0.0)
    cost_estimate = Column(Float, default=0.0)
    customization = Column(Text, nullable=True)
    delivery_method = Column(String(50), default="Pickup")  # Pickup, Delivery
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    customer = relationship("Customer", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="order", cascade="all, delete-orphan")
    tasks = relationship("ProductionTask", back_populates="order", cascade="all, delete-orphan")
    expenses = relationship("Expense", back_populates="linked_order")

class OrderItem(Base):
    __tablename__ = "order_items"
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    quantity = Column(Float, default=1.0)
    unit_price = Column(Float, default=0.0)
    estimated_unit_cost = Column(Float, default=0.0)
    notes = Column(Text, nullable=True)

    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_items")

class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    amount = Column(Float, nullable=False)
    method = Column(String(30), default="Cash")  # Cash, Easypaisa, JazzCash, Bank Transfer, Other
    reference = Column(String(100), nullable=True)
    payment_date = Column(DateTime(timezone=True), default=utcnow)
    notes = Column(Text, nullable=True)
    reversal_reference = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    order = relationship("Order", back_populates="payments")

class Expense(Base):
    __tablename__ = "expenses"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(120), nullable=False)
    category = Column(String(50), default="Ingredients")  # Ingredients, Packaging, Electricity, Gas, Delivery, Equipment, Marketing, Other
    amount = Column(Float, nullable=False)
    expense_date = Column(DateTime(timezone=True), default=utcnow)
    linked_order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
    accounting_type = Column(String(50), default="Operational")  # Operational, Inventory Purchase, Direct Order
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    linked_order = relationship("Order", back_populates="expenses")

class StockMovement(Base):
    __tablename__ = "stock_movements"
    id = Column(Integer, primary_key=True, index=True)
    inventory_item_id = Column(Integer, ForeignKey("inventory_items.id"), nullable=False)
    movement_type = Column(String(30), nullable=False)  # PURCHASE, CONSUMPTION, RESERVATION, RELEASE, ADJUSTMENT
    quantity = Column(Float, nullable=False)
    linked_order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
    reference = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    inventory_item = relationship("InventoryItem", back_populates="stock_movements")

class ProductionTask(Base):
    __tablename__ = "production_tasks"
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(150), nullable=False)
    duration_minutes = Column(Integer, default=60)
    scheduled_start = Column(DateTime(timezone=True), nullable=True)
    scheduled_end = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(30), default="Pending")  # Pending, In Progress, Completed

    order = relationship("Order", back_populates="tasks")

class ShoppingList(Base):
    __tablename__ = "shopping_lists"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), default="Upcoming Orders Shopping List")
    status = Column(String(30), default="Pending")  # Pending, Completed
    created_at = Column(DateTime(timezone=True), default=utcnow)

    items = relationship("ShoppingListItem", back_populates="shopping_list", cascade="all, delete-orphan")

class ShoppingListItem(Base):
    __tablename__ = "shopping_list_items"
    id = Column(Integer, primary_key=True, index=True)
    list_id = Column(Integer, ForeignKey("shopping_lists.id", ondelete="CASCADE"), nullable=False)
    inventory_item_id = Column(Integer, ForeignKey("inventory_items.id"), nullable=True)
    material_name = Column(String(100), nullable=False)
    required_quantity = Column(Float, nullable=False)
    available_quantity = Column(Float, default=0.0)
    shortage_quantity = Column(Float, default=0.0)
    unit = Column(String(20), nullable=False)
    estimated_cost = Column(Float, default=0.0)
    is_purchased = Column(Boolean, default=False)

    shopping_list = relationship("ShoppingList", back_populates="items")

class AgentSession(Base):
    __tablename__ = "agent_sessions"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    title = Column(String(120), default="New Business Conversation")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    messages = relationship("AgentMessage", back_populates="session", cascade="all, delete-orphan")
    actions = relationship("AgentAction", back_populates="session", cascade="all, delete-orphan")
    logs = relationship("AgentActivityLog", back_populates="session", cascade="all, delete-orphan")

class AgentMessage(Base):
    __tablename__ = "agent_messages"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(36), ForeignKey("agent_sessions.id", ondelete="CASCADE"), nullable=False)
    sender = Column(String(20), nullable=False)  # user, assistant, system
    text = Column(Text, nullable=False)
    card_type = Column(String(50), nullable=True)
    card_data = Column(Text, nullable=True)  # JSON serialized
    created_at = Column(DateTime(timezone=True), default=utcnow)

    session = relationship("AgentSession", back_populates="messages")

class AgentAction(Base):
    __tablename__ = "agent_actions"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    session_id = Column(String(36), ForeignKey("agent_sessions.id", ondelete="CASCADE"), nullable=True)
    action_type = Column(String(50), nullable=False)  # CREATE_ORDER, RECORD_PAYMENT, RECORD_EXPENSE, ADJUST_STOCK, etc.
    status = Column(String(30), default="pending")  # pending, approved, rejected, executed
    summary = Column(Text, nullable=False)
    payload = Column(Text, nullable=False)  # JSON
    supporting_calculations = Column(Text, nullable=True)  # JSON
    warnings = Column(Text, nullable=True)  # JSON
    expiry_time = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    executed_at = Column(DateTime(timezone=True), nullable=True)

    session = relationship("AgentSession", back_populates="actions")

class AgentActivityLog(Base):
    __tablename__ = "agent_activity_logs"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(36), ForeignKey("agent_sessions.id", ondelete="CASCADE"), nullable=True)
    tool_name = Column(String(100), nullable=False)
    tool_input = Column(Text, nullable=True)
    tool_result = Column(Text, nullable=True)
    summary = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    session = relationship("AgentSession", back_populates="logs")

class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(120), nullable=False)
    message = Column(Text, nullable=False)
    category = Column(String(30), default="order")  # order, inventory, finance, schedule, briefing
    is_read = Column(Boolean, default=False)
    reference_id = Column(String(50), nullable=True)
    reference_type = Column(String(30), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
