from typing import Any

from pydantic import BaseModel, Field


class TabCandidate(BaseModel):
    """Represents an open browser tab selectable for form filling (F-1)."""

    tab_index: int
    title: str = ""
    url: str = ""
    score: float = 0.0
    reason: str = ""


class DiscoveredField(BaseModel):
    """Normalized form control metadata across main DOM, iframes, and shadow DOM (F-2)."""

    field_id: str
    form_index: int = 0
    tag: str
    field_type: str = "text"
    label: str = ""
    name: str = ""
    required: bool = False
    current_value: Any = ""
    options: list[str] = Field(default_factory=list)
    in_iframe: bool = False
    iframe_url: str = ""
    in_shadow_dom: bool = False
    sensitive: bool = False
    selector: str = ""
    vision_labeled: bool = False


class FormDiscoveryResult(BaseModel):
    """Discovery summary returned before mapping/filling (F-2)."""

    url: str = ""
    title: str = ""
    field_count: int = 0
    message: str = "I found 0 fields"
    fields: list[DiscoveredField] = Field(default_factory=list)
    needs_vision_fallback: bool = False


class FieldMappingRow(BaseModel):
    """One row in the user-facing confidence preview table (F-3)."""

    field_id: str
    label: str
    field_type: str
    value: Any | None = None
    confidence: float = 0.0
    status: str = "missing"  # mapped | missing | sensitive_confirm_required
    required: bool = False
    sensitive: bool = False


class FormMappingPlan(BaseModel):
    """Full mapping preview shown before typing into any field (F-3)."""

    rows: list[FieldMappingRow] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    prompt_for_missing: str = ""

    def as_markdown_table(self) -> str:
        lines = ["| Field | Value | Confidence | Status |", "|---|---|---|---|"]
        for r in self.rows:
            val = "(missing)" if r.value is None else ("***" if r.sensitive else str(r.value))
            lines.append(f"| {r.label or r.field_id} | {val} | {r.confidence:.2f} | {r.status} |")
        return "\n".join(lines)


class FieldFillOutcome(BaseModel):
    """Per-field fill + read-back verification result (F-4)."""

    field_id: str
    label: str
    attempted_value: Any = None
    read_back_value: Any = None
    verified: bool = False
    skipped_reason: str = ""
    error: str = ""


class FormFillReport(BaseModel):
    """End-to-end smart form fill & review report (F-1..F-4)."""

    confirmed_tab: TabCandidate | None = None
    discovered_count: int = 0
    discovery_message: str = ""
    filled_count: int = 0
    verified_count: int = 0
    validation_errors: list[str] = Field(default_factory=list)
    awaiting_submit_confirmation: bool = True
    submitted: bool = False
    outcomes: list[FieldFillOutcome] = Field(default_factory=list)
    preview_table: str = ""
    missing_fields: list[str] = Field(default_factory=list)

    @property
    def fill_accuracy(self) -> float:
        attempted = [o for o in self.outcomes if not o.skipped_reason]
        if not attempted:
            return 1.0 if self.filled_count == 0 else 0.0
        return sum(1 for o in attempted if o.verified) / len(attempted)
