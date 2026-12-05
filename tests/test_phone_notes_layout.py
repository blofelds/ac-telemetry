"""Tests for Phone UI session-notes containment and newline rendering."""

from __future__ import annotations

from ac_telemetry.web import STATUS_HTML


def _css_block(haystack: str, selector: str) -> str:
    start = haystack.index(selector)
    end = haystack.index("}", start)
    return haystack[start:end]


def test_phone_history_notes_show_all_lines_escaped() -> None:
    """History rows show every note line; width stays fixed; HTML stays escaped."""
    notes = _css_block(STATUS_HTML, ".history .history-notes {")
    assert "white-space: pre-line" in notes
    assert "overflow-wrap: anywhere" in notes
    assert "min-width: 0" in notes
    assert "max-width: 100%" in notes
    assert "white-space: nowrap" not in notes
    assert "text-overflow: ellipsis" not in notes

    li = _css_block(STATUS_HTML, ".history li {")
    assert "min-width: 0" in li
    assert "max-width: 100%" in li

    assert 'class=\\"meta history-notes\\"' in STATUS_HTML
    assert "escapeHtml(s.notes)" in STATUS_HTML
    assert "+ s.notes +" not in STATUS_HTML
    assert "innerHTML = s.notes" not in STATUS_HTML


def test_phone_dossier_notes_preserve_newlines_via_text_content() -> None:
    """Dossier notes keep operator line breaks and set text via textContent (escaped)."""
    dossier = _css_block(STATUS_HTML, ".dossier-notes {")
    assert "white-space: pre-line" in dossier
    assert "overflow-wrap: anywhere" in dossier

    empty = _css_block(STATUS_HTML, ".dossier-notes.empty {")
    assert "white-space: normal" in empty

    assert 'id="dossier-notes"' in STATUS_HTML
    assert "notesEl.textContent = notes" in STATUS_HTML
    assert "notesEl.innerHTML = notes" not in STATUS_HTML
