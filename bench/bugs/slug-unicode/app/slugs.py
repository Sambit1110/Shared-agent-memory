"""Product URLs: /p/<slug>."""
import re


def slugify(title: str) -> str:
    """URL slug for a product title: lowercase ASCII words joined by hyphens."""
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
