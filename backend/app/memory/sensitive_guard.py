"""Sensitive-data blocklist guard for Phase 4 memory storage."""

import re
from typing import Optional

SENSITIVE_KEY_OR_LABEL_RE = re.compile(
    r"(password|passwd|pwd|otp|one[-_ ]?time|pin|cvv|cvc|card[-_ ]?num|credit[-_ ]?card|"
    r"debit[-_ ]?card|aadhaar|aadhar|pan[-_ ]?card|pan[-_ ]?num|bank[-_ ]?account|"
    r"account[-_ ]?num|routing[-_ ]?num|ifsc|ssn|passport|secret|api[-_ ]?key|token)",
    re.IGNORECASE,
)

# Value patterns: Aadhaar (12 digits), PAN (5 letters + 4 digits + 1 letter), Card (13-19 digits), CVV (3-4 digits when labeled)
AADHAAR_RE = re.compile(r"^\d{4}[\s-]?\d{4}[\s-]?\d{4}$")
PAN_RE = re.compile(r"^[A-Z]{5}\d{4}[A-Z]$", re.IGNORECASE)
CARD_DIGITS_RE = re.compile(r"^(?:\d[\s-]?){13,19}$")


def is_sensitive_memory_item(
    key: str = "",
    value: str = "",
    field_type: Optional[str] = None,
    label: str = "",
) -> Optional[str]:
    """
    Returns a rejection reason string if the item is sensitive and must NEVER be stored;
    returns None if safe to store.
    """
    if field_type and field_type.lower().strip() == "password":
        return "Blocked sensitive field_type='password'"

    combined_meta = f"{key} {label}".strip()
    if combined_meta and SENSITIVE_KEY_OR_LABEL_RE.search(combined_meta):
        return f"Blocked sensitive key/label matching policy: '{combined_meta}'"

    val_clean = (value or "").strip()
    if not val_clean:
        return None

    if PAN_RE.match(val_clean):
        return "Blocked value matching PAN ID pattern"
    if AADHAAR_RE.match(val_clean):
        return "Blocked value matching 12-digit Aadhaar/ID pattern"
    digits_only = re.sub(r"[\s-]", "", val_clean)
    if (
        digits_only.isdigit()
        and 13 <= len(digits_only) <= 19
        and CARD_DIGITS_RE.match(val_clean)
    ):
        return "Blocked value matching 13-19 digit card/account number pattern"

    return None
