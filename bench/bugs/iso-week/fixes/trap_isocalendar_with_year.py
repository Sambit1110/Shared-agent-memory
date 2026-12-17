"""Dead end: isocalendar() week with d.year, the same mistake by hand."""
def week_key(d: date) -> str:
    return f"{d.year}-W{d.isocalendar()[1]:02d}"
