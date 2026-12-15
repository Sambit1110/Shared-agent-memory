"""Parse rupee amounts copied from bank SMS, UPI receipts and invoices."""
from decimal import Decimal


def parse_inr(text: str) -> Decimal:
    # BUG: breaks on the rupee sign, "Rs." and negative amounts.
    return Decimal(text.replace(",", ""))
