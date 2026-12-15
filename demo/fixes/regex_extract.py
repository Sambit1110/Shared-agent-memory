"""Fix 3 (works): find the first number, keep it as Decimal, read the sign from before it."""
import re
from decimal import Decimal

_AMOUNT = re.compile(r"\d[\d,]*(?:\.\d+)?")


def parse_inr(text: str) -> Decimal:
    text = text.replace(" ", " ").strip()
    m = _AMOUNT.search(text)
    if not m:
        raise ValueError(f"no amount in {text!r}")
    value = Decimal(m.group().replace(",", ""))
    return -value if "-" in text[: m.start()] else value
