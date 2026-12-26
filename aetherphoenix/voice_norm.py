from __future__ import annotations

import re


_DIGIT_WORDS = {
    "zero": "0",
    "oh": "0",
    "o": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
}


def normalize_spoken_email(text: str) -> str:
    s = (text or "").strip().lower()
    s = re.sub(r"\s+at\s+the\s+rate\s+of\s+", "@", s)
    s = re.sub(r"\s+at\s+", "@", s)
    s = re.sub(r"\s+dot\s+", ".", s)
    s = re.sub(r"\s+underscore\s+", "_", s)
    s = re.sub(r"\s+dash\s+|\s+hyphen\s+", "-", s)
    if "@" in s:
        local, domain = s.split("@", 1)
        local = re.sub(r"\s+", "", local)
        domain = re.sub(r"\s+", "", domain)
        return f"{local}@{domain}"
    return s


def normalize_spoken_phone(text: str) -> str:
    tokens = re.findall(r"[a-zA-Z0-9]+", (text or "").lower())
    out: list[str] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t == "double" and i + 1 < len(tokens) and tokens[i + 1] in _DIGIT_WORDS:
            out.append(_DIGIT_WORDS[tokens[i + 1]] * 2)
            i += 2
            continue
        if t == "triple" and i + 1 < len(tokens) and tokens[i + 1] in _DIGIT_WORDS:
            out.append(_DIGIT_WORDS[tokens[i + 1]] * 3)
            i += 2
            continue
        if t in _DIGIT_WORDS:
            out.append(_DIGIT_WORDS[t])
        elif t.isdigit():
            out.append(t)
        i += 1
    return "".join(out)


def clean_voice_intent(transcript: str) -> str:
    """Fast rule-based filler removal without adding ungrounded details."""
    s = re.sub(r"\b(?:um+|uh+|erm+|like)\b", "", (transcript or ""), flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def normalize_voice_input(
    transcript: str,
    field_type: str | None = None,
    field_label: str = "",
) -> dict[str, Any]:
    raw = (transcript or "").strip()
    ft = (field_type or "").lower()
    if ft == "email" or "email" in (field_label or "").lower():
        norm = normalize_spoken_email(raw)
        conf = 0.95 if "@" in norm and "." in norm.split("@")[-1] else 0.45
        return {"normalized_text": norm, "extracted_slots": {"email": norm}, "confidence": conf}
    if ft == "tel" or any(w in (field_label or "").lower() for w in ("phone", "mobile")):
        norm = normalize_spoken_phone(raw)
        conf = 0.95 if 7 <= len(norm) <= 15 else 0.45
        return {"normalized_text": norm, "extracted_slots": {"phone": norm}, "confidence": conf}
    cleaned = clean_voice_intent(raw)
    return {"normalized_text": cleaned, "extracted_slots": {}, "confidence": 0.9}
