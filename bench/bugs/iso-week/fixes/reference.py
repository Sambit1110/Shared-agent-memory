"""Working fix: ISO year and ISO week together."""
def week_key(d: date) -> str:
    return d.strftime("%G-W%V")
