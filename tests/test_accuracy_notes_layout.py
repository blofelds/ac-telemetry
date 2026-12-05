"""Tests for /accuracy session-notes newline handling and safe rendering."""

from __future__ import annotations

import inspect

from ac_telemetry.accuracy import helper as helper_mod
from ac_telemetry.web.accuracy import ACCURACY_HELPER_HTML


def _css_block(haystack: str, selector: str) -> str:
    start = haystack.index(selector)
    end = haystack.index("}", start)
    return haystack[start:end]


def test_accuracy_session_notes_preserve_newlines_via_text_content() -> None:
    """Accuracy page keeps line breaks with pre-wrap and sets text via textContent."""
    body = _css_block(ACCURACY_HELPER_HTML, "#session-notes-body {")
    assert "white-space: pre-wrap" in body
    assert "overflow-wrap: anywhere" in body
    assert "min-width: 0" in body

    panel = _css_block(ACCURACY_HELPER_HTML, ".session-notes {")
    assert "min-width: 0" in panel
    assert "overflow-wrap: anywhere" in panel

    assert 'id="session-notes-body"' in ACCURACY_HELPER_HTML
    assert "body.textContent = notes" in ACCURACY_HELPER_HTML
    assert "body.innerHTML = notes" not in ACCURACY_HELPER_HTML
    assert "function setSessionNotes" in ACCURACY_HELPER_HTML


def test_helper_page_data_exposes_session_notes_for_ui() -> None:
    """helper.py page payload carries operator session notes (newlines preserved by strip)."""
    src = inspect.getsource(helper_mod.build_helper_page_data)
    assert '"session_notes": (session_notes or "").strip()' in src
    # strip() keeps internal newlines; only edge whitespace is removed.
    assert "Soft set\nCool evening".strip() == "Soft set\nCool evening"
