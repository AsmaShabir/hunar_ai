"""
Deterministic natural-language understanding for the Hunar assistant.

Pure functions only (no database or network access) so the routing rules can be unit-tested.
The key rule: the assistant only proposes a state-changing action (create order / record
payment) when the message is clearly a request to do so. Questions about orders, requirements,
stock, money or the schedule are answered with information only - never with a confirm button.
"""
import datetime
import difflib
import re
from dataclasses import dataclass
from typing import Optional, Sequence, Tuple, List

# Order deadlines are interpreted in Pakistan time so "Tuesday 2 pm" means 2 pm for the owner, not 2 pm UTC.
from app.timeutil import PKT

PIPELINE_STATUSES = ("New", "Confirmed", "In Progress", "Ready")
REQUIREMENT_STATUSES = ("Confirmed", "In Progress")


# --------------------------------------------------------------------------------------
# Text helpers
# --------------------------------------------------------------------------------------

def normalize(text: str) -> str:
    """Lower-case, drop apostrophes, replace everything that is not a letter/digit by a space."""
    t = (text or "").lower().replace("’", "'").replace("'", "")
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def has(norm: str, *phrases: str) -> bool:
    """Whole-word / whole-phrase match (so 'hi' does not match 'chahiye' or 'which')."""
    padded = f" {norm} "
    return any(f" {p} " in padded for p in phrases)


def names_match(query: str, candidate: str) -> bool:
    """
    True when every word of `query` is a whole word of `candidate` ('Ayesha' matches 'Ayesha Tariq').
    Substring matching is wrong for names: 'Esha' is inside 'Ayesha' but is a different customer.
    """
    wanted = normalize(query).split()
    have = normalize(candidate).split()
    return bool(wanted) and all(w in have for w in wanted)


def _close(token: str, word: str, cutoff: float = 0.8) -> bool:
    """Typo-tolerant word comparison ('stawbeery' ~ 'strawberry')."""
    if token == word:
        return True
    if len(word) < 5 or len(token) < 4 or abs(len(token) - len(word)) > 3:
        return False
    needed = cutoff if len(word) > 5 else max(cutoff, 0.85)
    return difflib.SequenceMatcher(None, token, word).ratio() >= needed


def _has_close(tokens: Sequence[str], *words: str) -> bool:
    return any(_close(t, w) for t in tokens for w in words)


# --------------------------------------------------------------------------------------
# Vocabulary
# --------------------------------------------------------------------------------------

QUESTION_PHRASES = [
    "what", "whats", "how", "which", "who", "when", "where", "why", "kitne", "kitni", "kitna",
    "kya", "kab", "kaun", "kahan", "kis", "can you tell", "do i", "did i", "are there", "is there",
    "tell", "tell me", "show", "show me", "list", "view", "check", "batao", "bataiye", "bata do",
    "bata dein", "btao", "dekhao", "dikhao", "status", "give me", "summary",
]

CREATE_PHRASES = [
    "make an order", "make order", "create an order", "create order", "create a new order",
    "new order", "add an order", "add order", "add a new order", "book an order", "book order",
    "record order", "record an order", "save order", "place an order", "place order",
    "order bana do", "order bana dein", "order book karo", "order book kar do", "order likho",
    "order add karo", "book karna", "book kar do", "book karo",
]

DESIRE_PHRASES = [
    "chahiye", "chahiay", "chahie", "chaiye", "need", "needs", "want", "wants", "would like",
    "i d like", "bana do", "bana dein", "bana den", "banwana", "make me", "bake me", "order for",
]

PAYMENT_PHRASES = [
    "advance", "transfer", "transferred", "bhej diya", "bheja", "ada kiya", "paid", "payment received",
    "received payment", "payment mil gayi", "vasool", "mil gaya", "mil gayi", "easypaisa", "jazzcash",
    "raast", "record payment", "record a payment", "record a customer payment", "add payment",
    "customer payment", "payment record",
]

REQUIREMENT_PHRASES = [
    "requirement", "requirements", "required", "ingredient", "ingredients", "material", "materials",
    "khareedna", "kharidna", "khareedni", "saman", "samaan", "shopping", "shortage", "shortages",
    "grocery", "groceries", "need to buy", "what do i need", "what i need", "need for",
    "kya mangwana", "kya lena", "kya kharidna",
]

PIPELINE_PHRASES = [
    "pipeline", "pipe line", "pending", "active", "upcoming", "in progress", "status", "summary", "list",
]

FINANCE_PHRASES = [
    "pending payment", "pending payments", "unpaid", "balance", "outstanding", "kitne paise",
    "kitna balance", "paise", "kamai", "profit", "revenue", "sales", "income", "earning", "earnings",
    "dues", "baqaya", "baqi", "received",
]

SCHEDULE_PHRASES = [
    "schedule", "capacity", "slot", "slots", "free time", "busy", "working hours", "workload",
    "availability", "available on", "free on",
]

PRODUCT_LIST_PHRASES = [
    "what products", "which products", "my products", "products do i sell", "what do i sell", "what i sell",
    "product list", "price list", "my menu", "my catalogue", "my catalog", "kya bechte", "kya bechti",
    "konsi products", "kaun si products", "products kya",
]

BALANCE_PHRASES = ["baqi", "baqaya", "balance", "remaining", "outstanding", "owe", "owed", "pending from", "unpaid"]

INVENTORY_PHRASES = ["stock", "inventory", "low stock", "running low", "restock", "kitna stock"]

PRICING_PHRASES = ["calculate", "calculator", "margin", "markup", "selling price"]

GREETING_WORDS = {
    "hello", "hi", "hey", "helo", "hii", "salam", "salaam", "assalam", "assalamualaikum", "aoa",
    "namaste", "alaikum", "morning", "evening", "afternoon",
}
HELP_PHRASES = ["help", "who are you", "what can you do", "kya kar sakte ho", "kya kar sakti ho", "how can you help"]
THANKS_PHRASES = ["thanks", "thank you", "thankyou", "shukriya", "jazakallah", "jazak allah", "shukria"]

PRODUCT_WORDS = {
    "cake", "cakes", "cupcake", "cupcakes", "brownie", "brownies", "cookie", "cookies", "pastry",
    "pastries", "suit", "suits", "kurti", "kurtis", "dress", "dresses", "shirt", "shirts", "kameez",
    "lehenga", "donut", "donuts",
}
FLAVOR_WORDS = (
    "strawberry", "pineapple", "chocolate", "vanilla", "mango", "lotus", "biscoff", "coffee", "mocha",
    "tiramisu", "cheesecake", "nutella", "fudge", "oreo", "carrot", "pistachio", "blueberry",
)

WEEKDAYS = {
    "monday": 0, "mon": 0, "peer": 0, "tuesday": 1, "tue": 1, "tues": 1, "mangal": 1, "mangl": 1,
    "wednesday": 2, "wed": 2, "budh": 2, "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "jumerat": 3, "jumeraat": 3, "jummerat": 3, "jummarat": 3, "friday": 4, "fri": 4, "jumma": 4,
    "juma": 4, "jumah": 4, "saturday": 5, "sat": 5, "hafta": 5, "sunday": 6, "sun": 6, "itwar": 6,
    "itwaar": 6,
}
MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
    "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9,
    "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "half": 0.5,
}

# Weight words describe the SIZE of one item ("2 pound cake" is one 2 lb cake), never how many there are
WEIGHT_WORDS = {"pound", "pounds", "lb", "lbs", "kg", "kgs", "kilo", "kilos"}
_UNIT = (r"(?:pcs|pc|pieces?|boxes|box|dozens?|cakes?|cupcakes?|brownies|"
         r"cookies|suits?|kurtis?|dress(?:es)?|shirts?)")
_SIZE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?|" + "|".join(NUMBER_WORDS) + r")\s*(pounds?|lbs?|kgs?|kilos?)\b", re.IGNORECASE)
_QTY_DIGITS = re.compile(rf"(?<![\d.])(\d{{1,3}}(?:\.\d+)?)\s*{_UNIT}\b", re.IGNORECASE)
_QTY_WORDS = re.compile(rf"\b({'|'.join(NUMBER_WORDS)})\s+{_UNIT}\b", re.IGNORECASE)
_NOUN = r"(?:cakes?|cupcakes?|brownies|cookies|suits?|kurtis?|dress(?:es)?|shirts?|pastr(?:y|ies)|donuts?)"
# '2 chocolate cakes', 'two strawberry cakes' (a couple of descriptive words before the noun)
_QTY_LOOSE = re.compile(rf"(?<![\d.])(\d{{1,3}}(?:\.\d+)?|{'|'.join(NUMBER_WORDS)})\s+((?:[a-z]+\s+){{1,2}}){_NOUN}\b", re.IGNORECASE)
_NOT_DESCRIPTIVE = {"pound", "pounds", "lb", "lbs", "kg", "kgs", "kilo", "kilos", "pm", "am", "baje", "bajay", "bajey", "bje", "bjay", "at", "by", "on", "for", "tak", "sham", "shaam", "subah"}


# --------------------------------------------------------------------------------------
# Entity extraction
# --------------------------------------------------------------------------------------

_CORRECTION_MARKER = re.compile(r"\b(?:actually|make that|make it|change (?:it )?to|instead|sorry|no wait|correction)\b", re.IGNORECASE)


def extract_size(text: str) -> Optional[Tuple[float, str]]:
    """The weight of one item ('2 pound cake' -> (2.0, 'lb'), '1 kg' -> (1.0, 'kg')). None if absent."""
    m = _SIZE.search(text)
    if not m:
        return None
    raw = m.group(1).lower()
    value = float(NUMBER_WORDS[raw]) if raw in NUMBER_WORDS else float(raw)
    return value, ("kg" if m.group(2).lower().startswith(("kg", "kilo")) else "lb")


def extract_quantity(text: str) -> Optional[float]:
    """Quantity with an explicit unit/product word ('2 pound', 'three cakes'). None if absent.
    When the customer corrects themselves ('3 cupcakes. Actually make that 6'), the latest wins."""
    markers = list(_CORRECTION_MARKER.finditer(text))
    if markers:
        corrected = _extract_quantity_once(text[markers[-1].start():])
        if corrected is not None:
            return corrected
    return _extract_quantity_once(text)


def _extract_quantity_once(text: str) -> Optional[float]:
    m = _QTY_DIGITS.search(text)
    if m:
        return float(m.group(1))
    m = _QTY_WORDS.search(text)
    if m:
        return float(NUMBER_WORDS[m.group(1).lower()])
    for m in _QTY_LOOSE.finditer(text):
        if any(w in _NOT_DESCRIPTIVE for w in m.group(2).lower().split()):
            continue  # '2 pm cake' is a time, not a quantity
        raw = m.group(1).lower()
        return float(NUMBER_WORDS[raw]) if raw in NUMBER_WORDS else float(raw)
    return None


_MULTIPLIERS = {"k": 1_000, "thousand": 1_000, "hazar": 1_000, "hazaar": 1_000, "lakh": 100_000, "lac": 100_000}
_MULT = r"(?:\s*(k|thousand|hazar|hazaar|lakh|lac)\b)?"
_NUM = r"(\d+(?:,\d+)*(?:\.\d+)?)"


def _scaled(number: str, word: Optional[str]) -> float:
    """'7' + 'thousand' -> 7000.0 ; '2,500' -> 2500.0"""
    return float(number.replace(",", "")) * _MULTIPLIERS.get((word or "").lower(), 1)


def extract_amount(text: str, strict: bool = False) -> Optional[float]:
    """
    Money amount: 'Rs. 2,000', '2000 rupees', 'advance 1500', '2 hazar advance'. None if absent.
    With strict=True only explicitly labelled amounts count (no bare numbers).
    """
    m = re.search(rf"(?:rs\.?|pkr|advance|paid|rupees|amount)\s*[:\-]?\s*{_NUM}{_MULT}", text, re.IGNORECASE)
    if m:
        return _scaled(m.group(1), m.group(2))
    m = re.search(rf"{_NUM}{_MULT}\s*(?:rs|pkr|rupees|rupay|rupaye|advance|cash)\b", text, re.IGNORECASE)
    if m:
        return _scaled(m.group(1), m.group(2))
    if strict:
        return None
    # A bare number of at least 50 that is not a phone number (<= 7 digits)
    for raw in re.findall(r"\d+(?:,\d+)*", text):
        digits = raw.replace(",", "")
        if 2 <= len(digits) <= 7 and float(digits) >= 50:
            return float(digits)
    return None


@dataclass
class StatedPrice:
    amount: float
    per_unit: bool = False  # "7000 per pound" vs "price 7000" (total)


_PRICE_KEYWORD = re.compile(rf"\b(?:price|rate|total|qeemat|keemat|daam|amount)\b[^\d\n]{{0,14}}?{_NUM}{_MULT}", re.IGNORECASE)
_PRICE_CURRENCY = [
    re.compile(rf"\b(?:rs\.?|pkr)\s*{_NUM}{_MULT}", re.IGNORECASE),
    re.compile(rf"{_NUM}{_MULT}\s*(?:rs|pkr|rupees|rupay|rupaye)\b", re.IGNORECASE),
]
_ADVANCE_NEARBY = re.compile(r"advance|paid|deposit|token|diye|diya|bheje|bhej|budget|within|upto|up to|maximum|max\b", re.IGNORECASE)
_PER_UNIT_TAIL = re.compile(r"^\s*(?:rs\.?|rupees|pkr)?\s*(?:per\b|/|each\b|har\b|a\s+(?:pound|lb|kg)\b)", re.IGNORECASE)


def extract_price(text: str) -> Optional[StatedPrice]:
    """
    The price the owner says the order costs ('price 7 thousand', 'Rs. 7,000', '1500 per pound').
    Amounts next to 'advance'/'paid' are deposits, not the price. None when no price is stated.
    """
    candidates = [_PRICE_KEYWORD.search(text)]
    for pattern in _PRICE_CURRENCY:
        for m in pattern.finditer(text):
            if not _ADVANCE_NEARBY.search(text[max(0, m.start() - 20):m.end() + 20]):
                candidates.append(m)
                break
    for m in candidates:
        if m is None:
            continue
        amount = _scaled(m.group(1), m.group(2))
        if amount >= 50:  # smaller numbers are quantities/sizes, not an order price
            return StatedPrice(amount=amount, per_unit=bool(_PER_UNIT_TAIL.match(text[m.end():])))
    return None


def detect_flavor(text: str) -> Optional[str]:
    """Typo-tolerant product title for well-known flavours ('stawbeery cake' -> Strawberry)."""
    tokens = normalize(text).split()
    norm = " ".join(tokens)
    if _has_close(tokens, "strawberry") or has(norm, "stawberry", "strawbery"):
        return "Fresh Strawberry Cake"
    if _has_close(tokens, "pineapple") or has(norm, "pinapple", "ananas"):
        return "Fresh Pineapple Cake"
    if has(norm, "mango", "mangoe", "aam") or _has_close(tokens, "mango"):
        return "Fresh Mango Cake"
    if has(norm, "red velvet", "redvelvet"):
        return "Red Velvet Deluxe"
    if _has_close(tokens, "lotus", "biscoff"):
        return "Lotus Biscoff Cake"
    if _has_close(tokens, "coffee", "mocha", "tiramisu"):
        return "Coffee Mocha Cake"
    if _has_close(tokens, "cheesecake") or has(norm, "cheese cake"):
        return "Classic Cheesecake"
    if _has_close(tokens, "fudge", "nutella") or has(norm, "dark chocolate"):
        if _has_close(tokens, "cupcake", "cupcakes"):
            return "Nutella Cupcakes Box"
        return "Belgian Chocolate Fudge Cake"
    if _has_close(tokens, "chocolate", "choclate"):
        if _has_close(tokens, "brownie", "brownies"):
            return "Fudgy Brownies Box"
        return "Chocolate Cake"
    if _has_close(tokens, "vanilla", "vanila"):
        return "Vanilla Celebration Cake"
    if _has_close(tokens, "brownie", "brownies"):
        return "Fudgy Brownies Box"
    if _has_close(tokens, "cupcake", "cupcakes"):
        return "Nutella Cupcakes Box"
    return None


def has_product_word(norm: str, catalog_words: Sequence[str] = ()) -> bool:
    tokens = norm.split()
    if any(t in PRODUCT_WORDS for t in tokens):
        return True
    if _has_close(tokens, *FLAVOR_WORDS):
        return True
    return any(w in tokens for w in catalog_words)


def _extract_time(text: str) -> Optional[Tuple[int, int]]:
    """Pull an hour/minute out of '2:00 pm', '2pm', '6 bje', 'sham 6 baje', 'at 5', '14:30'."""
    low = text.lower()
    norm_tokens = normalize(text).split()
    pm_hint = any(w in norm_tokens for w in ("pm", "sham", "shaam", "dopahar", "dopehar", "raat", "evening", "afternoon", "night"))
    am_hint = any(w in norm_tokens for w in ("am", "subah", "morning", "savere"))

    hour = minute = None
    meridian = None
    m = re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm)?\b", low)
    if m:
        hour, minute, meridian = int(m.group(1)), int(m.group(2)), m.group(3)
    else:
        m = re.search(r"\b(\d{1,2})\s*(am|pm)\b", low)
        if m:
            hour, minute, meridian = int(m.group(1)), 0, m.group(2)
        else:
            m = re.search(r"\b(\d{1,2})\s*(?:baje|bajay|bajey|bje|bjay)\b", low)
            if not m:
                m = re.search(r"\b(?:at|by|around|tak|before)\s+(\d{1,2})\b(?!\s*(?:pounds?|kg|lbs?|pcs|cake))", low)
            if m:
                hour, minute = int(m.group(1)), 0
    if hour is None or hour > 24 or minute > 59:
        return None

    if meridian == "pm" or (meridian is None and pm_hint):
        if hour < 12:
            hour += 12
    elif meridian == "am" or (meridian is None and am_hint):
        if hour == 12:
            hour = 0
    elif 1 <= hour <= 6:
        hour += 12  # '5 baje' for a bakery order almost always means evening
    return hour % 24, minute


def extract_deadline_parts(
    text: str, now: Optional[datetime.datetime] = None
) -> Tuple[Optional[datetime.date], Optional[Tuple[int, int]]]:
    """
    The due date and time the message actually states (PKT). Either part is None when the text
    does not say it - nothing is guessed, so callers can ask the owner instead of inventing a
    deadline. The first weekday mentioned wins ('tuesday ... wednesday' -> Tuesday).
    """
    now = (now or datetime.datetime.now(PKT)).astimezone(PKT)
    norm = normalize(text)
    tokens = norm.split()
    time_part = _extract_time(text)
    target_date: Optional[datetime.date] = None

    # 1) Explicit calendar date: '5th dec', 'dec 5'
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(MONTHS) + r")\b", norm)
    month_first = re.search(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})(?:st|nd|rd|th)?\b", norm)
    try:
        if m or month_first:
            day = int(m.group(1)) if m else int(month_first.group(2))
            month = MONTHS[(m.group(2) if m else month_first.group(1))]
            candidate = datetime.date(now.year, month, day)
            if candidate < now.date():
                candidate = datetime.date(now.year + 1, month, day)
            target_date = candidate
    except ValueError:
        target_date = None

    # 2) Weekday - first mention wins
    if target_date is None:
        for tok in tokens:
            if tok in WEEKDAYS:
                days_ahead = (WEEKDAYS[tok] - now.weekday()) % 7
                if days_ahead == 0:
                    later_today = time_part is not None and time_part > (now.hour, now.minute)
                    days_ahead = 0 if later_today else 7
                target_date = now.date() + datetime.timedelta(days=days_ahead)
                break

    # 3) Relative words
    if target_date is None:
        if has(norm, "day after tomorrow", "parso"):
            target_date = now.date() + datetime.timedelta(days=2)
        elif has(norm, "tomorrow", "tmrw", "tomorow", "kal"):
            target_date = now.date() + datetime.timedelta(days=1)
        elif has(norm, "today", "aaj"):
            target_date = now.date()
        elif has(norm, "next week"):
            target_date = now.date() + datetime.timedelta(days=7)

    return target_date, time_part


def extract_deadline(text: str, now: Optional[datetime.datetime] = None) -> datetime.datetime:
    """
    A complete due datetime (PKT, timezone-aware). Unlike extract_deadline_parts this fills in
    defaults for anything unstated (2 days ahead at 5 pm), so use it only where a value is required.
    """
    now = (now or datetime.datetime.now(PKT)).astimezone(PKT)
    target_date, time_part = extract_deadline_parts(text, now)
    target_date = target_date or now.date() + datetime.timedelta(days=2)
    hour, minute = time_part if time_part else (17, 0)
    return datetime.datetime(target_date.year, target_date.month, target_date.day, hour, minute, tzinfo=PKT)


def has_when(text: str) -> bool:
    norm = normalize(text)
    tokens = norm.split()
    if any(t in WEEKDAYS for t in tokens):
        return True
    if has(norm, "tomorrow", "tmrw", "kal", "parso", "aaj", "today", "next week", "day after tomorrow"):
        return True
    if re.search(r"\b(" + "|".join(MONTHS) + r")\b", norm) and re.search(r"\b\d{1,2}\b", norm):
        return True
    return _extract_time(text) is not None


def parse_timeframe(text: str, now: Optional[datetime.datetime] = None) -> Optional[Tuple[str, datetime.datetime, datetime.datetime]]:
    """('today', start, end) style window for questions such as 'tomorrow's orders'. None if unscoped."""
    now = (now or datetime.datetime.now(PKT)).astimezone(PKT)
    norm = normalize(text)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    day = datetime.timedelta(days=1)

    if has(norm, "tomorrow", "tomorrows", "tmrw", "kal"):
        return "tomorrow", midnight + day, midnight + 2 * day
    if has(norm, "today", "todays", "aaj"):
        return "today", midnight, midnight + day
    if has(norm, "next week"):
        return "next week", midnight + 7 * day, midnight + 14 * day
    if has(norm, "this week", "week"):
        return "this week", midnight, midnight + 7 * day
    for tok in norm.split():
        if tok in WEEKDAYS:
            ahead = (WEEKDAYS[tok] - now.weekday()) % 7
            start = midnight + ahead * day
            return start.strftime("%A"), start, start + day
    return None


# --------------------------------------------------------------------------------------
# Intent classification
# --------------------------------------------------------------------------------------

@dataclass
class Understanding:
    intent: str
    wants_orders: bool = False
    wants_requirements: bool = False
    advance_amount: Optional[float] = None


def classify(message: str, has_image: bool = False, catalog_words: Sequence[str] = ()) -> Understanding:
    """
    Decide what the owner is asking for.

    Intents: PAYMENT_PROPOSAL, PAYMENT_DETAILS_NEEDED, ORDER_PROPOSAL (only these two change data
    after an explicit confirmation) and read-only ORDERS_QUERY, SHOPPING_LIST (requirements),
    ORDERS_REQUIREMENTS, FINANCE_CHECK, SCHEDULE_CHECK, INVENTORY_CHECK, PRICING_CALCULATION,
    GREETING, THANKS, GENERAL_ASSISTANCE.
    """
    norm = normalize(message)
    tokens = norm.split()
    amount = extract_amount(message)

    is_question = "?" in message or has(norm, *QUESTION_PHRASES)
    starts_with_question = bool(re.match(r"^(how|what|whats|where|why|kaise|kya|which)\b", norm))
    creation = has(norm, *CREATE_PHRASES) and not starts_with_question
    desire = has(norm, *DESIRE_PHRASES)
    product = has_product_word(norm, catalog_words)
    qty = extract_quantity(message) is not None or extract_size(message) is not None
    when = has_when(message)
    order_word = has(norm, "order", "orders")
    plural_orders = "orders" in tokens

    # An owner/customer asking for something ("I need strawberry cake on Tuesday") is an inquiry,
    # even when phrased with a question mark. Pure information requests are never inquiries.
    inquiry_override = desire and (product or qty)
    names_customer = has(norm, "customer", "client", "naam", "named", "name")
    order_like = creation or (product and (qty or when or desire or order_word or names_customer)) or (desire and (qty or when))

    # 1. Payments the owner reports ("Ayesha ne 2000 advance diya")
    # (a product with a quantity or day is an order that mentions an advance, not a payment report)
    describes_order = product and (qty or when)
    if has(norm, *PAYMENT_PHRASES) and not is_question and not creation and not inquiry_override and not describes_order:
        if amount is not None:
            return Understanding("PAYMENT_PROPOSAL")
        return Understanding("PAYMENT_DETAILS_NEEDED")

    # 2. Explicit "create/book an order"
    advance = extract_amount(message, strict=True) if has(norm, "advance", "paid") else None
    if creation:
        return Understanding("ORDER_PROPOSAL", advance_amount=advance)

    # "How do I create an order?" is a help question, not a request to create one
    if starts_with_question and order_word and has(norm, "create", "make", "book", "add", "place", "record"):
        return Understanding("GREETING")

    # 3. Price calculator
    if has(norm, *PRICING_PHRASES) and re.search(r"\d", message) and not inquiry_override:
        return Understanding("PRICING_CALCULATION")

    # 3b. Catalogue questions ("what products do I sell?") are answered from the saved products
    if has(norm, *PRODUCT_LIST_PHRASES) and not inquiry_override:
        return Understanding("PRODUCTS_QUERY")

    # 3c. Money owed on an order or by customers ("is order ki payment kitni baqi hai?") is a finance
    #     question even though it says "order"
    if has(norm, *BALANCE_PHRASES) and not creation and not inquiry_override:
        return Understanding("FINANCE_CHECK")

    # 4. Orders / requirements questions
    wants_req = has(norm, *REQUIREMENT_PHRASES)
    wants_orders = (order_word and (is_question or plural_orders or has(norm, *PIPELINE_PHRASES))) \
        or has(norm, "pipeline", "pipe line", "in progress")
    if (wants_orders or wants_req) and not inquiry_override:
        if wants_orders and wants_req:
            return Understanding("ORDERS_REQUIREMENTS", wants_orders=True, wants_requirements=True)
        if wants_req:
            return Understanding("SHOPPING_LIST", wants_requirements=True)
        return Understanding("ORDERS_QUERY", wants_orders=True)

    # 5. Money (including questions such as "how much advance did Ayesha pay?")
    if (has(norm, *FINANCE_PHRASES) or (is_question and has(norm, "advance", "paid", "payment", "payments", "pay"))) \
            and not inquiry_override:
        return Understanding("FINANCE_CHECK")

    # 6. Schedule / stock
    if has(norm, *SCHEDULE_PHRASES) and not inquiry_override:
        return Understanding("SCHEDULE_CHECK")
    if has(norm, *INVENTORY_PHRASES) and not inquiry_override:
        return Understanding("INVENTORY_CHECK")

    # 7. A customer inquiry to turn into an order proposal
    if order_like and (not is_question or desire):
        return Understanding("ORDER_PROPOSAL", advance_amount=advance)
    if has_image:
        return Understanding("ORDER_PROPOSAL")

    # 8. Small talk
    if has(norm, *THANKS_PHRASES):
        return Understanding("THANKS")
    if has(norm, *HELP_PHRASES) or (tokens and any(t in GREETING_WORDS for t in tokens) and len(tokens) <= 6):
        return Understanding("GREETING")

    return Understanding("GENERAL_ASSISTANCE")
