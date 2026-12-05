"""Tests for session-notes containment and newline rendering on /review."""

from __future__ import annotations

from ac_telemetry.web.review.styles_views import REVIEW_VIEWS_CSS
from ac_telemetry.web.review.svg_line_js import REVIEW_SVG_LINE_JS
from ac_telemetry.web.review.view_overview_js import REVIEW_OVERVIEW_JS
from ac_telemetry.web.review.view_progression_js import REVIEW_PROGRESSION_JS
from ac_telemetry.web.review.view_stints_js import REVIEW_STINTS_JS


def _css_block(selector: str) -> str:
    start = REVIEW_VIEWS_CSS.index(selector)
    end = REVIEW_VIEWS_CSS.index("}", start)
    return REVIEW_VIEWS_CSS[start:end]


def test_session_list_notes_cannot_widen_column() -> None:
    """Long notes must not drive Sessions-in-progression / recent-list width."""
    for selector in (
        ".session-list {",
        ".session-block {",
        ".session-item {",
        ".session-item-main {",
        ".session-item-notes {",
        ".session-detail-popunder {",
    ):
        block = _css_block(selector)
        assert "min-width: 0" in block or "min-width:0" in block.replace(" ", "")

    notes = _css_block(".session-item-notes {")
    assert "overflow: hidden" in notes
    assert "text-overflow: ellipsis" in notes
    assert "white-space: nowrap" in notes
    assert "overflow-wrap: anywhere" in notes
    assert "max-width: 100%" in notes

    # Mobile must keep the single-line clamp (no white-space: normal override).
    mobile_start = REVIEW_VIEWS_CSS.index("@media (max-width: 520px)")
    mobile = REVIEW_VIEWS_CSS[mobile_start:]
    assert ".session-item-notes { white-space: normal; }" not in mobile
    assert "white-space: normal" not in mobile


def test_review_list_rows_escape_notes_and_clamp_preview() -> None:
    """Overview + progression list rows escape notes into the clamped preview class."""
    assert 'class="session-item-notes"' in REVIEW_PROGRESSION_JS
    assert 'esc(s.notes || "No session notes")' in REVIEW_PROGRESSION_JS
    assert 'class="session-item-notes"' in REVIEW_OVERVIEW_JS
    assert 'esc(s.notes || "No session notes")' in REVIEW_OVERVIEW_JS


def test_review_detail_and_hover_notes_preserve_newlines_escaped() -> None:
    """Full note surfaces use pre-line CSS and keep HTML escaping (never raw insert)."""
    detail = _css_block(".session-detail-notes {")
    assert "white-space: pre-line" in detail
    assert "overflow-wrap: anywhere" in detail

    hover = _css_block(".hover-strip .hover-note {")
    assert "white-space: pre-line" in hover
    assert "overflow-wrap: anywhere" in hover

    stint = _css_block(".stint-session-notes {")
    assert "white-space: pre-line" in stint
    assert "overflow-wrap: anywhere" in stint

    assert 'class="session-detail-notes"' in REVIEW_PROGRESSION_JS
    assert "esc(inspected.notes || \"No session notes.\")" in REVIEW_PROGRESSION_JS
    # Label + escaped body — no unescaped notes interpolation.
    assert "+ inspected.notes" not in REVIEW_PROGRESSION_JS
    assert "+ s.notes" not in REVIEW_PROGRESSION_JS

    assert 'class="muted hover-note"' in REVIEW_SVG_LINE_JS
    assert "esc(categoryMeta[idx])" in REVIEW_SVG_LINE_JS

    assert 'class="stint-session-notes"' in REVIEW_STINTS_JS
    assert 'esc(s.notes || "")' in REVIEW_STINTS_JS
