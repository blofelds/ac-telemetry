"""Tests for the All stints Review tab, mixed-combo list, and drill-in."""

from __future__ import annotations

from ac_telemetry.web.review import REVIEW_HTML
from ac_telemetry.web.review.styles_base import REVIEW_BASE_CSS
from ac_telemetry.web.review.styles_views import REVIEW_VIEWS_CSS
from ac_telemetry.web.review.view_all_stints_js import REVIEW_ALL_STINTS_JS
from ac_telemetry.web.review.view_progression_js import REVIEW_PROGRESSION_JS


def test_all_stints_tab_is_last() -> None:
    activity = REVIEW_HTML.index('data-view="activity"')
    all_stints = REVIEW_HTML.index('data-view="all_stints"')
    assert activity < all_stints
    assert "All stints" in REVIEW_HTML
    assert "all_stints: renderAllStintsView" in REVIEW_ALL_STINTS_JS
    assert "renderAllStintsView" in REVIEW_HTML


def test_all_stints_lists_filtered_sessions_with_type_pills_and_phone_cards() -> None:
    filter_start = REVIEW_HTML.index('<section class="filter-bar"')
    filter_end = REVIEW_HTML.index("</section>", filter_start)
    filter_section = REVIEW_HTML[filter_start:filter_end]
    assert "All matching stints" not in filter_section
    assert "all_stints" not in filter_section

    for marker in (
        "All matching stints",
        "Every session that passes the current Review filters",
        "data.sessions",
        'id="all-stints-table"',
        'id="all-stints-cards"',
        "<th>Date</th>",
        "<th>Track</th>",
        "<th>Car</th>",
        "<th>Type</th>",
        "<th>Best</th>",
        "<th>Median</th>",
        "<th>IQR</th>",
        "<th>Laps</th>",
        "helpers.renderTypePill(s.effective_type, s.is_legacy_blank_type)",
        "drillIntoCombo",
        "hide-phone",
        "show-phone",
        "No sessions in current filter view.",
        "helpers.renderSessionCardBody(s, state, { notesLines: 1 })",
        "helpers.sessionIqrText(s)",
        "helpers.sessionLapsText(s, state.trimOutliers)",
    ):
        assert marker in REVIEW_ALL_STINTS_JS

    assert "getActiveCombo" not in REVIEW_ALL_STINTS_JS
    assert "getActiveComboSessions" not in REVIEW_ALL_STINTS_JS
    assert "all-stints-table" not in REVIEW_PROGRESSION_JS
    assert "All matching stints" not in REVIEW_PROGRESSION_JS
    assert ".show-phone { display: none; }" in REVIEW_BASE_CSS
    assert ".show-phone { display: flex; }" in REVIEW_BASE_CSS
    assert ".all-stints-cards {" in REVIEW_VIEWS_CSS
    assert "tire" not in REVIEW_ALL_STINTS_JS.lower()
