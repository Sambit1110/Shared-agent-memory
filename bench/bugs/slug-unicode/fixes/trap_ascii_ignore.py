"""Dead end: drop what is not ASCII. Crème becomes crme."""
def slugify(title: str) -> str:
    ascii_title = title.encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")
