"""Weekly orders report: orders are grouped by ISO week, like the finance team's calendar."""
from collections import Counter
from datetime import date
from typing import Dict, Iterable


def week_key(d: date) -> str:
    """The ISO week an order falls in, e.g. '2024-W07'."""
    return d.strftime("%Y-W%W")


def orders_per_week(days: Iterable[date]) -> Dict[str, int]:
    """How many orders fell in each ISO week."""
    return dict(Counter(week_key(d) for d in days))
