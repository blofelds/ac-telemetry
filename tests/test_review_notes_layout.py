"""Tests for session-notes containment and newline rendering on /review."""

from __future__ import annotations

from ac_telemetry.web.review.helpers_js import REVIEW_HELPERS_JS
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
    assert "overflow-wrap: anywhere" in notes
    assert "max-width: 100%" in notes
    assert "min-width: 0" in notes
    # Every note line is visible; width stays fixed (no single-line ellipsis).
    assert "white-space: pre-line" in notes
    assert "white-space: nowrap" not in notes
    assert "text-overflow: ellipsis" not in notes


def test_review_list_rows_escape_notes_and_show_all_lines() -> None:
    """Overview + progression list rows escape notes and show every line."""
    assert 'class="session-item-notes"' in REVIEW_PROGRESSION_JS
    assert 'esc(s.notes || "No session notes")' in REVIEW_PROGRESSION_JS
    assert "helpers.renderSessionCardBody(s, state)" in REVIEW_OVERVIEW_JS
    assert 'escapeHtml(s.notes || "No session notes")' in REVIEW_HELPERS_JS
    notes = _css_block(".session-item-notes {")
    assert "white-space: pre-line" in notes


def test_review_hover_and_stint_notes_preserve_newlines_escaped() -> None:
    """Hover and stint note surfaces keep pre-line CSS and HTML escaping."""
    hover = _css_block(".hover-strip .hover-note {")
    assert "white-space: pre-line" in hover
    assert "overflow-wrap: anywhere" in hover

    stint = _css_block(".stint-session-notes {")
    assert "white-space: pre-line" in stint
    assert "overflow-wrap: anywhere" in stint

    # Pop-under notes live on the session row; the detail panel does not repeat them.
    assert ".session-detail-notes {" not in REVIEW_VIEWS_CSS
    assert 'class="session-detail-notes"' not in REVIEW_PROGRESSION_JS
    assert "No session notes." not in REVIEW_PROGRESSION_JS
    assert 'class="session-item-notes"' in REVIEW_PROGRESSION_JS
    assert 'esc(s.notes || "No session notes")' in REVIEW_PROGRESSION_JS
    # Escaped body only — no unescaped notes interpolation.
    assert "+ inspected.notes" not in REVIEW_PROGRESSION_JS
    assert "+ s.notes" not in REVIEW_PROGRESSION_JS

    assert 'class="muted hover-note"' in REVIEW_SVG_LINE_JS
    assert "esc(categoryMeta[idx])" in REVIEW_SVG_LINE_JS

    assert 'class="stint-session-notes"' in REVIEW_STINTS_JS
    assert 'esc(s.notes || "")' in REVIEW_STINTS_JS
