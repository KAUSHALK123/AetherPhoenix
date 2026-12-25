"""Unit & integration tests for Item 3: /goal form_fill intent router & missing-fields reporting."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from api.server import OverlayAPIService


def test_intent_classifier_routes_form_fill() -> None:
    assert OverlayAPIService.classify_intent("Fill the form with my name as Kk") == "form_fill"
    assert OverlayAPIService.classify_intent("Fill in the missing fields and tell me which ones are still empty.") == "form_fill"
    assert OverlayAPIService.classify_intent("Choose male and select Two from the dropdown", active_is_form=True) == "form_fill"
    assert OverlayAPIService.classify_intent("Open YouTube and search for ML") == "browse"
