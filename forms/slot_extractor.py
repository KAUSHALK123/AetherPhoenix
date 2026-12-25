from __future__ import annotations

import re
from typing import Any


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
_CONNECTOR_RE = re.compile(r"\b(?:and|email\s+is|name\s+is|phone\s+is)\b", re.I)


def validate_field_value(field_type: str, value: str) -> tuple[bool, str]:
    v = (value or "").strip()
    ft = (field_type or "text").lower()
    if not v:
        return False, "Empty value"
    if _CONNECTOR_RE.search(v):
        return False, f"Value '{v}' contains connector text"
    if ft == "email":
        if not _EMAIL_RE.match(v):
            return False, f"'{v}' doesn't look like a valid email (no domain). What is the correct email?"
    elif ft == "tel":
        digits = re.sub(r"\D", "", v)
        if len(digits) < 7:
            return False, f"'{v}' doesn't look like a valid phone number."
    elif ft == "number":
        try:
            float(v)
        except ValueError:
            return False, f"'{v}' is not a valid number."
    return True, "OK"


def extract_and_validate_slots(
    utterance: str,
    fields: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Deterministic multi-detail slot extractor + grounding & type validator.
    Guarantees: one value per field, no connector leakage, no cross-field duplication.
    """
    text = (utterance or "").strip()
    mapped: dict[str, str] = {}
    invalid: dict[str, str] = {}
    unmapped_values: list[str] = []
    used_values: set[str] = set()

    # Build lookup by normalized label/id/type
    by_role: dict[str, list[dict[str, Any]]] = {}
    for f in fields:
        fid = str(f.get("id") or f.get("name") or f.get("label") or "")
        lbl = str(f.get("label") or fid).lower()
        ft = str(f.get("type") or "text").lower()
        by_role.setdefault(ft, []).append({**f, "_fid": fid, "_lbl": lbl})

    def _find_field(hint: str) -> dict[str, Any] | None:
        h = hint.lower().strip()
        for f in fields:
            lbl = str(f.get("label") or f.get("name") or f.get("id") or "").lower()
            if h == lbl or re.search(rf"\b{re.escape(h)}\b", lbl) or re.search(rf"\b{re.escape(lbl)}\b", h):
                return f
        return None

    # 1. Explicit key=value / "X is Y" clauses
    clauses = re.split(r"\s*(?:,|\band\b)\s*", text, flags=re.I)
    remaining_positional: list[str] = []
    for cl in clauses:
        cl = cl.strip()
        if not cl:
            continue
        m = re.match(r"^(?:my\s+)?([a-zA-Z ]+?)\s+(?:is|=|:)\s+(.+)$", cl, re.I)
        if m:
            key, val = m.group(1).strip(), m.group(2).strip()
            target_f = _find_field(key)
            if target_f is None:
                unmapped_values.append(f"{key}={val}")
                continue
            fid = str(target_f.get("id") or target_f.get("name") or target_f.get("label"))
            if fid in mapped or val in used_values:
                continue
            ok, reason = validate_field_value(str(target_f.get("type") or "text"), val)
            if ok:
                mapped[fid] = val
                used_values.add(val)
            else:
                invalid[fid] = reason
        else:
            remaining_positional.append(cl)

    # 2. Positional values ("kk, kk@test.com, 9999999999") -> map by type
    for val in remaining_positional:
        if val in used_values:
            continue
        if "@" in val:
            candidates = by_role.get("email", [])
            if candidates:
                fid = candidates[0]["_fid"]
                if fid not in mapped:
                    ok, reason = validate_field_value("email", val)
                    if ok:
                        mapped[fid] = val
                        used_values.add(val)
                    else:
                        invalid[fid] = reason
                continue
        if re.fullmatch(r"[\d\s+\-()]{7,}", val):
            candidates = by_role.get("tel", [])
            if candidates:
                fid = candidates[0]["_fid"]
                if fid not in mapped:
                    mapped[fid] = val
                    used_values.add(val)
                continue
        # Plain text -> first unmapped text field
        for f in by_role.get("text", []):
            fid = f["_fid"]
            if fid not in mapped and fid not in invalid:
                ok, reason = validate_field_value("text", val)
                if ok:
                    mapped[fid] = val
                    used_values.add(val)
                break

    return {
        "mapped": mapped,
        "invalid": invalid,
        "unmapped_values": unmapped_values,
    }
