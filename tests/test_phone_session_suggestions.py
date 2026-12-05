"""Phone UI: track/car datalist suggestions from /api/sessions/suggestions."""

from __future__ import annotations

from ac_telemetry.web import STATUS_HTML


def test_phone_session_form_uses_datalist_with_clear_and_select_on_focus() -> None:
    """Native datalist + select-on-focus + clear control for filtered-list UX."""
    assert 'list="track-suggestions"' in STATUS_HTML
    assert 'list="car-suggestions"' in STATUS_HTML
    assert 'id="track-suggestions"' in STATUS_HTML
    assert 'id="car-suggestions"' in STATUS_HTML
    assert "<datalist" in STATUS_HTML
    assert 'id="track-clear"' in STATUS_HTML
    assert 'id="car-clear"' in STATUS_HTML
    assert 'aria-label="Clear track"' in STATUS_HTML
    assert 'aria-label="Clear car"' in STATUS_HTML
    assert "suggest-row" in STATUS_HTML
    assert "btn-clear-suggest" in STATUS_HTML
    # Select-all on focus makes switching values easy once the field is focused.
    assert "this.select()" in STATUS_HTML
    assert '$("track-clear").addEventListener' in STATUS_HTML
    assert '$("car-clear").addEventListener' in STATUS_HTML


def test_phone_session_suggestions_fetch_wiring_and_escape() -> None:
    """Fetch on open / after start / after end; DOM options; fail silently."""
    assert 'fetch("/api/sessions/suggestions")' in STATUS_HTML
    assert "refreshSuggestions" in STATUS_HTML
    assert "fillSuggestionList" in STATUS_HTML
    assert "document.createElement(\"option\")" in STATUS_HTML
    assert "opt.value = String(value)" in STATUS_HTML
    # Must not concatenate suggestion strings into innerHTML.
    assert "track-suggestions\").innerHTML = " not in STATUS_HTML.replace(
        'list.innerHTML = "";', ""
    )
    assert "fail silently" in STATUS_HTML or "/* offline / API error" in STATUS_HTML

    # Called when the form opens and after start/end (edit path flushes on end).
    boot = STATUS_HTML.split("refreshStatus();", 1)[1]
    assert "refreshSuggestions();" in boot.split("setInterval", 1)[0]

    start_block = STATUS_HTML.split('$("btn-start").addEventListener', 1)[1]
    start_body = start_block.split('$("btn-end").addEventListener', 1)[0]
    assert "refreshSuggestions();" in start_body

    end_block = STATUS_HTML.split('$("btn-end-confirm").addEventListener', 1)[1]
    assert "refreshSuggestions();" in end_block
