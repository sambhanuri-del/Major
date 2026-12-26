"""Verhoeff's multiplication and position permutation tables."""
import re

PRODUCT = (
    "0123456789", "1234067895", "2340178956", "3401289567", "4012395678",
    "5987604321", "6598710432", "7659821043", "8765932104", "9876543210",
)
PERMUTE = (
    "0123456789", "1576283094", "5803796142", "8916043527",
    "9453126870", "4286573901", "2793806415", "7046913258",
)


def verhoeff(digits: str) -> bool:
    """A valid full sequence, including the check digit, finishes at zero."""
    if not digits.isascii() or not digits.isdigit():
        return False
    state = 0
    for i, digit in enumerate(reversed(digits)):
        permuted = int(PERMUTE[i % 8][int(digit)])
        state = int(PRODUCT[state][permuted])
    return state == 0


def valid_aadhaar(value: str) -> bool:
    """Check structure and checksum only. This cannot establish issuance."""
    return bool(re.fullmatch(r"[2-9][0-9]{3}(?:[ -]?[0-9]{4}){2}", value)
                and verhoeff(re.sub("[ -]", "", value)))
