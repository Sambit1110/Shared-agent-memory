"""Fix 1 (looks right, fails): strip the leading rupee sign."""
from decimal import Decimal


def parse_inr(text: str) -> Decimal:
    return Decimal(text.replace(",", "").strip().lstrip("₹"))
