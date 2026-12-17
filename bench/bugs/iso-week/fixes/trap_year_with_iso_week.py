"""Dead end: ISO week number, but the calendar year. 2024-12-30 becomes 2024-W01."""
def week_key(d: date) -> str:
    return d.strftime("%Y-W%V")
