import json
import re
from pathlib import Path
from typing import Any

from llm_planner.providers import LLMProvider, MockLLMProvider

from .models import FieldMappingRow, FormDiscoveryResult, FormMappingPlan

DEFAULT_PROFILE_PATH = Path(__file__).resolve().parent / "user_profile.json"


def load_saved_profile(
    explicitly_requested: bool = False,
    profile_path: Path | None = None,
) -> dict[str, Any]:
    """
    Loads the git-ignored user profile ONLY when the user explicitly requests saved profile data (F-3).
    Never loads personal profile values implicitly.
    """
    if not explicitly_requested:
        return {}
    path = profile_path or DEFAULT_PROFILE_PATH
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _extract_pairs_from_prompt(prompt_text: str) -> dict[str, Any]:
    """Deterministic key-value & natural-phrase extractor; never invents values."""
    found: dict[str, Any] = {}
    text = prompt_text or ""

    # 1. Explicit email if present in user's prompt
    em = re.search(r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})", text)
    if em:
        found["email"] = em.group(1)

    # 2. Phone number if explicitly written
    ph = re.search(r"(?:phone|mobile|tel)\s*(?:is|:|=)\s*([+()0-9 -]{7,20})", text, re.IGNORECASE)
    if ph:
        found["phone"] = ph.group(1).strip().rstrip(",.")

    # 3. Date YYYY-MM-DD if explicitly written
    dt = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    if dt:
        found["date"] = dt.group(1)

    # 4. Explicit "key: value" or "key = value" or "key is value" segments
    for seg in re.split(r"[\n;]+|,(?=\s*[A-Za-z ]{2,25}(?::|=|\bis\b))", text):
        m = re.match(r"^\s*(?:my\s+)?([A-Za-z][A-Za-z0-9 _/-]{1,32}?)\s*(?::|=|\bis\b)\s*(.+?)\s*$", seg, re.IGNORECASE)
        if not m:
            continue
        k = re.sub(r"\s+", " ", m.group(1)).strip().lower()
        v = m.group(2).strip().strip("\"'").rstrip(".")
        if k in ("fill", "fill the form", "fill form", "with"):
            continue
        if v.lower() in ("true", "yes", "checked"):
            found[k] = True
        elif v.lower() in ("false", "no", "unchecked"):
            found[k] = False
        elif v:
            found[k] = v

    return found


def _normalize_key(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _match_deterministic(label: str, name: str, field_type: str, kv: dict[str, Any]) -> tuple[Any | None, float]:
    norm_keys = {_normalize_key(k): v for k, v in kv.items()}
    cand_targets = [_normalize_key(label), _normalize_key(name)]
    for target in cand_targets:
        if not target:
            continue
        if target in norm_keys:
            return norm_keys[target], 0.96
    # Common synonym token matching (never guesses unrelated fields)
    aliases = {
        "email": ["email", "e mail", "email address", "mail"],
        "full name": ["full name", "name", "your name"],
        "first name": ["first name", "given name"],
        "last name": ["last name", "surname", "family name"],
        "phone": ["phone", "phone number", "mobile", "telephone"],
        "country": ["country", "nation"],
        "role": ["role", "job title", "position"],
        "plan": ["plan", "tier", "subscription"],
        "agree": ["agree", "terms", "accept terms", "consent"],
        "comments": ["comments", "notes", "message", "bio", "description"],
        "date": ["date", "start date", "birth date", "appointment date"],
        "attachment": ["resume", "file", "attachment", "upload", "document"],
    }
    for key, synonyms in aliases.items():
        if any(t == s or t.startswith(s + " ") or (" " + s) in t for t in cand_targets if t for s in synonyms):
            for s in [key, *synonyms]:
                if s in norm_keys:
                    return norm_keys[s], 0.90
            if key == "email" and "email" in norm_keys:
                return norm_keys["email"], 0.95
            if key == "date" and field_type == "date" and "date" in norm_keys:
                return norm_keys["date"], 0.92
    return None, 0.0


async def map_prompt_to_fields(
    prompt_text: str,
    discovery: FormDiscoveryResult,
    profile_data: dict[str, Any] | None = None,
    provider: LLMProvider | None = None,
) -> FormMappingPlan:
    """
    Maps user-supplied details (and opt-in profile data) to discovered fields with confidence scores (F-3).
    Never invents or fabricates missing values; missing fields are reported back to ask the user.
    """
    merged_kv: dict[str, Any] = {}
    if profile_data:
        merged_kv.update(profile_data)
    merged_kv.update(_extract_pairs_from_prompt(prompt_text))

    llm_map: dict[str, tuple[Any, float]] = {}
    if provider is not None and not isinstance(provider, MockLLMProvider) and discovery.fields:
        schema_fields = [
            {
                "field_id": f.field_id,
                "label": f.label,
                "type": f.field_type,
                "required": f.required,
                "options": f.options,
            }
            for f in discovery.fields
        ]
        sys_msg = (
            "Map ONLY the explicit values provided in the user prompt/profile to form fields. "
            "STRICT RULE: NEVER invent, guess, or use placeholder values for unprovided fields. "
            'Return strict JSON: {"mappings": {"field_id": {"value": <val_or_null>, "confidence": 0.0_to_1.0}}}'
        )
        usr_msg = json.dumps({"prompt": prompt_text, "profile": profile_data or {}, "fields": schema_fields})
        try:
            raw_text = provider.complete(system_prompt=sys_msg, user_prompt=usr_msg)
            match = re.search(r"\{[\s\S]*\}", raw_text or "")
            if match:
                raw_map = json.loads(match.group(0)).get("mappings", {})
                for fid, item in raw_map.items():
                    if isinstance(item, dict) and item.get("value") not in (None, ""):
                        llm_map[fid] = (item["value"], float(item.get("confidence", 0.85)))
        except Exception:
            pass

    rows: list[FieldMappingRow] = []
    missing: list[str] = []
    for f in discovery.fields:
        if f.field_id in llm_map:
            val, conf = llm_map[f.field_id]
        else:
            val, conf = _match_deterministic(f.label, f.name, f.field_type, merged_kv)

        if val is None or val == "":
            status = "missing"
            missing.append(f.label or f.field_id)
        elif f.sensitive:
            status = "sensitive_confirm_required"
        else:
            status = "mapped"

        rows.append(
            FieldMappingRow(
                field_id=f.field_id,
                label=f.label or f.field_id,
                field_type=f.field_type,
                value=val,
                confidence=round(conf, 2),
                status=status,
                required=f.required,
                sensitive=f.sensitive,
            )
        )

    prompt_msg = ""
    if missing:
        prompt_msg = "Missing values (please provide if needed; never fabricated): " + ", ".join(missing)
    return FormMappingPlan(rows=rows, missing_fields=missing, prompt_for_missing=prompt_msg)
