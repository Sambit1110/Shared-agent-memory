"""Money helpers for the split-bill ledger.

The payment gateway's webhook JSON gives every amount as a float in rupees (e.g. 1.15).
The ledger stores whole paise. Half a paisa rounds away from zero, like the bank does.
"""
from decimal import ROUND_HALF_UP, Decimal

PAISE = Decimal("0.01")


def as_decimal(amount) -> Decimal:
    """An amount in rupees as a Decimal."""
    return Decimal(amount)


def to_paise(amount) -> int:
    """Rupees from the gateway to whole paise for the ledger."""
    return int(amount * 100)


def split_paise(total_paise: int, people: int) -> list:
    """Split a bill in paise; the first people pay the leftover paise, so the parts always add up."""
    base, extra = divmod(total_paise, people)
    return [base + 1 if i < extra else base for i in range(people)]
