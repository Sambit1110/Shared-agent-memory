"""Fix 2 (looks right, fails): keep only digits, dot and minus, then go through float."""
import re
from decimal import Decimal


def parse_inr(text: str) -> Decimal:
    return Decimal(str(float(re.sub(r"[^0-9.\-]", "", text))))
