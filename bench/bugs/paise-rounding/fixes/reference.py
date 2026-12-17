"""Working fix: read the float through its shortest repr, Decimal(str(amount)), then round half up."""
def as_decimal(amount) -> Decimal:
    return Decimal(str(amount)) if isinstance(amount, float) else Decimal(amount)


def to_paise(amount) -> int:
    return int(as_decimal(amount).quantize(PAISE, rounding=ROUND_HALF_UP) * 100)
