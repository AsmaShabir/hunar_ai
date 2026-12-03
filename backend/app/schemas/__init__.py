from typing import List, Optional, Any, Dict, Union
from pydantic import BaseModel, Field, ConfigDict, field_validator
import datetime


def _non_blank(v):
    if v is None or not str(v).strip():
        raise ValueError('must not be empty')
    return str(v).strip()

# --- Business Profile ---
class BusinessProfileBase(BaseModel):
    owner_name: str = "Business Owner"
    business_name: str = "My Business"
    business_type: str = "Home Business"
    logo_path: Optional[str] = None
    city: str = "Lahore"
    currency: str = "PKR"
    language: str = "en"
    working_hours: str = "09:00 - 18:00"
    working_days: str = "Mon,Tue,Wed,Thu,Fri,Sat,Sun"
    daily_capacity: int = 6
    default_margin: float = 40.0

class BusinessProfileUpdate(BaseModel):
    owner_name: Optional[str] = None
    business_name: Optional[str] = None
    business_type: Optional[str] = None
    logo_path: Optional[str] = None
    city: Optional[str] = None
    currency: Optional[str] = None
    language: Optional[str] = None
    working_hours: Optional[str] = None
    working_days: Optional[str] = None
    daily_capacity: Optional[int] = None
    default_margin: Optional[float] = None

class BusinessProfileResponse(BusinessProfileBase):
    id: int
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None
    model_config = ConfigDict(from_attributes=True)

# --- Customer ---
class CustomerBase(BaseModel):
    name: str
    phone_optional: Optional[str] = None
    notes: Optional[str] = None

class CustomerCreate(CustomerBase):
    @field_validator('name')
    @classmethod
    def _name(cls, v):
        return _non_blank(v)

class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    phone_optional: Optional[str] = None
    notes: Optional[str] = None

class CustomerResponse(CustomerBase):
    id: int
    total_orders: int = 0
    total_spent: float = 0.0
    outstanding_balance: float = 0.0
    created_at: datetime.datetime
    model_config = ConfigDict(from_attributes=True)

# --- Product & Materials ---
class ProductMaterialBase(BaseModel):
    inventory_item_id: int
    required_quantity: float
    unit: str

class ProductMaterialResponse(ProductMaterialBase):
    id: int
    material_name: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)

class ProductBase(BaseModel):
    name: str
    description: Optional[str] = None
    category: str = "Cakes"
    image_path: Optional[str] = None
    selling_price: float
    estimated_cost: float
    production_minutes: int = 120

class ProductCreate(ProductBase):
    selling_price: float = Field(ge=0)
    estimated_cost: float = Field(default=0.0, ge=0)

    @field_validator('name')
    @classmethod
    def _name(cls, v):
        return _non_blank(v)

    materials: Optional[List[ProductMaterialBase]] = []

class ProductResponse(ProductBase):
    id: int
    materials: List[ProductMaterialResponse] = []
    created_at: datetime.datetime
    model_config = ConfigDict(from_attributes=True)

# --- Inventory ---
class InventoryItemBase(BaseModel):
    name: str
    unit: str
    quantity: float
    reserved_quantity: float = 0.0
    cost_per_unit: float
    low_stock_threshold: float = 2.0

class InventoryItemCreate(InventoryItemBase):
    quantity: float = Field(ge=0)
    reserved_quantity: float = Field(default=0.0, ge=0)
    cost_per_unit: float = Field(ge=0)
    low_stock_threshold: float = Field(default=2.0, ge=0)

    @field_validator('name')
    @classmethod
    def _name(cls, v):
        return _non_blank(v)

class InventoryItemUpdate(BaseModel):
    name: Optional[str] = None
    unit: Optional[str] = None
    quantity: Optional[float] = Field(default=None, ge=0)
    reserved_quantity: Optional[float] = Field(default=None, ge=0)
    cost_per_unit: Optional[float] = Field(default=None, ge=0)
    low_stock_threshold: Optional[float] = Field(default=None, ge=0)

class InventoryItemResponse(InventoryItemBase):
    id: int
    available_unreserved: float = 0.0
    is_low_stock: bool = False
    updated_at: datetime.datetime
    model_config = ConfigDict(from_attributes=True)

class StockAdjustmentCreate(BaseModel):
    inventory_item_id: int
    movement_type: str  # PURCHASE, CONSUMPTION, ADJUSTMENT
    quantity: float
    reference: Optional[str] = None

# --- Orders ---
class OrderItemCreate(BaseModel):
    product_id: Optional[int] = None
    quantity: float = Field(default=1.0, gt=0)
    unit_price: float = Field(default=0.0, ge=0)
    estimated_unit_cost: float = Field(default=0.0, ge=0)
    notes: Optional[str] = None

class OrderItemResponse(BaseModel):
    id: int
    product_id: Optional[int] = None
    product_name: Optional[str] = None
    quantity: float
    unit_price: float
    estimated_unit_cost: float
    notes: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)

class OrderCreate(BaseModel):
    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    deadline: datetime.datetime
    items: List[OrderItemCreate] = Field(min_length=1)
    customization: Optional[str] = None
    delivery_method: str = "Pickup"
    notes: Optional[str] = None
    advance_payment: Optional[float] = Field(default=0.0, ge=0)

class OrderUpdate(BaseModel):
    deadline: Optional[datetime.datetime] = None
    customization: Optional[str] = None
    delivery_method: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = None

class OrderStatusUpdate(BaseModel):
    status: str

class PaymentResponse(BaseModel):
    id: Union[int, str]
    order_id: Union[int, str]
    amount: float
    method: str
    reference: Optional[str] = None
    payment_date: datetime.datetime
    notes: Optional[str] = None
    reversal_reference: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)

class ProductionTaskResponse(BaseModel):
    id: Union[int, str]
    order_id: Union[int, str]
    title: str
    duration_minutes: int
    scheduled_start: Optional[datetime.datetime] = None
    scheduled_end: Optional[datetime.datetime] = None
    status: str
    model_config = ConfigDict(from_attributes=True)

class OrderResponse(BaseModel):
    id: int
    order_number: str
    customer_id: int
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    deadline: datetime.datetime
    status: str
    subtotal: float
    total_amount: float
    cost_estimate: float
    customization: Optional[str] = None
    delivery_method: str
    notes: Optional[str] = None
    items: List[OrderItemResponse] = []
    payments: List[PaymentResponse] = []
    tasks: List[ProductionTaskResponse] = []
    paid_amount: float = 0.0
    remaining_balance: float = 0.0
    payment_status: str = "Unpaid"  # Unpaid, Partially Paid, Paid
    created_at: datetime.datetime
    model_config = ConfigDict(from_attributes=True)

# --- Payments & Expenses ---
class PaymentCreate(BaseModel):
    order_id: int
    amount: float
    method: str = "Cash"
    reference: Optional[str] = None
    notes: Optional[str] = None
    payment_date: Optional[datetime.datetime] = None

class ExpenseCreate(BaseModel):
    title: str = Field(min_length=1)
    category: str = "Ingredients"
    amount: float = Field(gt=0)
    expense_date: Optional[datetime.datetime] = None
    linked_order_id: Optional[int] = None
    accounting_type: str = "Operational"
    notes: Optional[str] = None

class ExpenseResponse(BaseModel):
    id: int
    title: str
    category: str
    amount: float
    expense_date: datetime.datetime
    linked_order_id: Optional[int] = None
    accounting_type: str
    notes: Optional[str] = None
    created_at: datetime.datetime
    model_config = ConfigDict(from_attributes=True)

# --- Finance & Pricing ---
class PricingCalculationRequest(BaseModel):
    ingredients_cost: float = Field(ge=0)
    packaging_cost: float = Field(default=0.0, ge=0)
    utilities_cost: float = Field(default=0.0, ge=0)  # electricity, gas
    delivery_cost: float = Field(default=0.0, ge=0)
    labour_cost: float = Field(default=0.0, ge=0)
    other_cost: float = Field(default=0.0, ge=0)
    desired_margin_percent: float = Field(default=40.0, ge=0, lt=100)
    round_to_nearest: int = 50

class PricingCalculationResponse(BaseModel):
    total_cost: float
    desired_margin_percent: float
    recommended_price: float
    rounded_price: float
    estimated_profit: float
    actual_margin_percent: float
    breakdown: Dict[str, float]

class FinanceSummaryResponse(BaseModel):
    total_sales: float
    cash_received: float
    outstanding_balance: float
    total_expenses: float
    estimated_gross_profit: float
    estimated_net_profit: float
    weekly_sales: List[Dict[str, Any]]
    expense_by_category: Dict[str, float]
    unpaid_orders_count: int

# --- Shopping List ---
class ShoppingListItemCreate(BaseModel):
    inventory_item_id: Optional[int] = None
    material_name: str
    required_quantity: float
    available_quantity: float = 0.0
    shortage_quantity: float = 0.0
    unit: str
    estimated_cost: float = 0.0

class ShoppingListItemResponse(BaseModel):
    id: int
    material_name: str
    required_quantity: float
    available_quantity: float
    shortage_quantity: float
    unit: str
    estimated_cost: float
    is_purchased: bool
    is_manual: bool = False
    model_config = ConfigDict(from_attributes=True)

class ShoppingListResponse(BaseModel):
    id: int
    name: str
    status: str
    created_at: datetime.datetime
    items: List[ShoppingListItemResponse] = []
    model_config = ConfigDict(from_attributes=True)

# --- Schedule ---
class ScheduleSlotResponse(BaseModel):
    date: str
    day_name: str
    daily_capacity: int
    orders_count: int
    workload_minutes: int
    capacity_used_percent: float
    has_conflict: bool
    orders: List[Dict[str, Any]] = []

class ScheduleCheckRequest(BaseModel):
    deadline: datetime.datetime
    duration_minutes: int = 120

class ScheduleCheckResponse(BaseModel):
    has_conflict: bool
    capacity_available: bool
    current_day_orders: int
    conflict_reason: Optional[str] = None
    suggested_alternative: Optional[str] = None

# --- Dashboard ---
class DashboardResponse(BaseModel):
    business_name: str
    owner_name: str
    currency: str
    monthly_revenue: float
    monthly_profit: float
    revenue_growth_pct: float
    today_orders_count: int
    orders_count: int = 0  # every order that is not cancelled
    pending_orders_count: int
    unpaid_amount: float
    low_stock_count: int
    weekly_sales: List[Dict[str, Any]]
    hunar_briefing: str
    upcoming_priorities: List[Dict[str, Any]]

# --- Agent & Human-In-The-Loop Action Proposals ---
class AgentActionProposal(BaseModel):
    id: str
    action_type: str  # CREATE_ORDER, RECORD_PAYMENT, RECORD_EXPENSE, ADJUST_STOCK, UPDATE_ORDER_STATUS, RESCHEDULE_ORDER
    status: str  # pending, approved, rejected, executed
    summary: str
    payload: Dict[str, Any]
    supporting_calculations: Optional[Dict[str, Any]] = None
    warnings: Optional[List[str]] = None
    created_at: datetime.datetime

class ToolActivitySummary(BaseModel):
    tool_name: str
    summary: str
    status: str = "success"

class AgentChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str
    image_base64: Optional[str] = None
    audio_transcription: Optional[str] = None

class AgentChatResponse(BaseModel):
    session_id: str
    reply: str
    intent: str
    card_type: Optional[str] = None  # OrderDraftCard, PricingCard, PaymentCard, FinanceSummaryCard, ShoppingListCard, ScheduleConflictCard, CustomerMessageCard, BusinessBriefingCard
    card_data: Optional[Dict[str, Any]] = None
    executed_tools: List[ToolActivitySummary] = []
    pending_action: Optional[AgentActionProposal] = None
    suggestions: List[str] = []
    missing_information: Optional[List[str]] = None
    warnings: Optional[List[str]] = None

class ActionApproveRequest(BaseModel):
    """Optional details the owner supplies when confirming a proposal (e.g. the due date/time)."""
    deadline: Optional[datetime.datetime] = None

class AnalyzeOrderRequest(BaseModel):
    message: Optional[str] = None
    image_base64: Optional[str] = None

class NotificationResponse(BaseModel):
    id: int
    title: str
    message: str
    category: str
    is_read: bool
    reference_id: Optional[str] = None
    reference_type: Optional[str] = None
    created_at: datetime.datetime
    model_config = ConfigDict(from_attributes=True)
