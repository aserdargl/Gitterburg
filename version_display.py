try:
    from app_version import APP_VERSION
except ImportError:
    APP_VERSION = "1.1"

from branding import active_brand


def _int_to_roman(value: int) -> str:
    if value <= 0 or value > 3999:
        return str(value)
    numerals = (
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    )
    result = []
    remaining = value
    for number, roman in numerals:
        while remaining >= number:
            result.append(roman)
            remaining -= number
    return "".join(result)


def version_to_roman(version: str) -> str:
    parts = []
    for part in str(version).split(".")[:2]:
        if part.isdigit():
            parts.append(_int_to_roman(int(part[:1])))
        else:
            parts.append(part[:1])
    return ".".join(parts)


def app_version_title() -> str:
    """Return the active branded application title."""
    return f"{active_brand().display_name} {version_to_roman(APP_VERSION)}"
