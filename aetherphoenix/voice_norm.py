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
    for t in tokens:
        if t in _DIGIT_WORDS:
            out.append(_DIGIT_WORDS[t])
        elif t.isdigit():
            out.append(t)
    return "".join(out)
