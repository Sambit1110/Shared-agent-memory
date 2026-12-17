"""Dead end 2 (looks right, fails): reuse the as_decimal() helper and round half up. Decimal(1.005) is 1.00499..."""
def to_paise(amount) -> int:
    return int(as_decimal(amount).quantize(PAISE, rounding=ROUND_HALF_UP) * 100)
