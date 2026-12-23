"""Tests for the Pace Progression SVG view on /review."""

from __future__ import annotations

from ac_telemetry.web.review import REVIEW_HTML
from ac_telemetry.web.review.styles_views import REVIEW_VIEWS_CSS
from ac_telemetry.web.review.view_progression_js import REVIEW_PROGRESSION_JS


def test_pace_progression_view_registered_with_axes_legend_and_detail() -> None:
    assert "progression: renderProgressionView" in REVIEW_PROGRESSION_JS
    assert "renderProgressionView" in REVIEW_HTML
    for marker in (
        "Session Best, Median &amp; Running PB Lap Time (m:ss.sss)",
        "Running PB",
        "Session Best",
        "Lap Time (m:ss)",
        "Session Date & Type (P / R)",
        "Grid and finish place",
        "Race sessions only · P1 at the top · practice sessions omitted",
        'id="prog-finish-chart"',
        "mountInteractivePlacePlot",
        "Race session & grid size",
        "Sessions in Progression",
        "selectInspectedSession",
        'class="session-item-metrics"',
        'class="lap-list"',
    ):
        assert marker in REVIEW_PROGRESSION_JS
    # Session rows show Best, Median, and IQR with the same light metric labels.
    row_metrics = REVIEW_PROGRESSION_JS[
        REVIEW_PROGRESSION_JS.index('class="session-item-metrics"') :
        REVIEW_PROGRESSION_JS.index('class="session-detail-popunder"')
    ]
    assert row_metrics.index('m-label">Best') < row_metrics.index('m-label">Median')
    assert row_metrics.index('m-label">Median') < row_metrics.index('m-label">IQR')
    assert "s.iqr_ms" in REVIEW_PROGRESSION_JS
    # Pop-under keeps the lap list; it does not repeat pace stats or the race result line.
    assert "IQR Spread" not in REVIEW_PROGRESSION_JS
    assert 'class="detail-stats"' not in REVIEW_PROGRESSION_JS
    assert ".detail-stats {" not in REVIEW_VIEWS_CSS
    assert ".detail-stat {" not in REVIEW_VIEWS_CSS
    assert "helpers.renderRaceResultLine(s)" in REVIEW_PROGRESSION_JS
    assert "helpers.renderRaceResultLine(inspected)" not in REVIEW_PROGRESSION_JS
    assert "Session Detail" not in REVIEW_PROGRESSION_JS
    assert 'class="session-detail-notes"' not in REVIEW_PROGRESSION_JS
    assert "tire" not in REVIEW_PROGRESSION_JS.lower()
    # Finish chart sits under the lap-time chart and above Sessions in Progression.
    assert REVIEW_PROGRESSION_JS.index('id="prog-chart"') < REVIEW_PROGRESSION_JS.index(
        'id="prog-finish-chart"'
    )
    assert REVIEW_PROGRESSION_JS.index('id="prog-finish-chart"') < REVIEW_PROGRESSION_JS.index(
        "Sessions in Progression"
    )
    # Race sessions only; DNF has no finish point; grid size is on the x labels.
    assert 's.effective_type === "r"' in REVIEW_PROGRESSION_JS
    assert "finishVals.push(dnf ? null : finish)" in REVIEW_PROGRESSION_JS
    assert '" · " + size + " cars"' in REVIEW_PROGRESSION_JS
    assert "yMax: placeMax" in REVIEW_PROGRESSION_JS
    assert "activeIndex: raceSessions.findIndex" in REVIEW_PROGRESSION_JS
    assert "Tap a race to read grid, finish, and notes." in REVIEW_PROGRESSION_JS
    # Finish chart stays on Pace Progression; it does not add filter-bar controls.
    assert "Grid and finish place" in REVIEW_PROGRESSION_JS
    assert "renderRaceResultsView" not in REVIEW_PROGRESSION_JS
    assert 'id="filter-grid"' not in REVIEW_HTML
    assert 'id="filter-size"' not in REVIEW_HTML
    assert 'id="filter-finish"' not in REVIEW_HTML


def test_progression_session_detail_is_popunder_with_aria_toggle() -> None:
    assert 'class="session-block"' in REVIEW_PROGRESSION_JS
    assert 'class="session-detail-popunder"' in REVIEW_PROGRESSION_JS
    assert 'aria-expanded="' in REVIEW_PROGRESSION_JS
    assert 'aria-controls="' in REVIEW_PROGRESSION_JS
    assert 'id="' in REVIEW_PROGRESSION_JS and "prog-session-detail-" in REVIEW_PROGRESSION_JS
    assert 'role="region"' in REVIEW_PROGRESSION_JS
    assert " hidden" in REVIEW_PROGRESSION_JS

    # Same button collapses the open pop-under; opening another replaces it (accordion).
    assert "state.inspectedSessionId === sid" in REVIEW_PROGRESSION_JS
    assert "state.inspectedSessionId = null" in REVIEW_PROGRESSION_JS
    assert "helpers.rerender()" in REVIEW_PROGRESSION_JS
    assert "helpers.selectInspectedSession(sid)" in REVIEW_PROGRESSION_JS

    # Native button semantics (Enter/Space) — no custom keydown handler required.
    assert 'type="button" class="session-item"' in REVIEW_PROGRESSION_JS
    assert "keydown" not in REVIEW_PROGRESSION_JS


def test_progression_lap_list_has_no_scroll_window() -> None:
    assert "lap-scroll" not in REVIEW_PROGRESSION_JS
    assert 'class="lap-list"' in REVIEW_PROGRESSION_JS
    assert "max-height" not in REVIEW_PROGRESSION_JS
    assert "overflow-y" not in REVIEW_PROGRESSION_JS
    assert "overflow: auto" not in REVIEW_PROGRESSION_JS

    assert ".lap-list {" in REVIEW_VIEWS_CSS
    assert ".lap-scroll" not in REVIEW_VIEWS_CSS
    lap_start = REVIEW_VIEWS_CSS.index(".lap-list {")
    lap_end = REVIEW_VIEWS_CSS.index("}", lap_start)
    lap_block = REVIEW_VIEWS_CSS[lap_start:lap_end]
    assert "max-height" not in lap_block
    assert "overflow" not in lap_block

    assert ".session-detail-popunder" in REVIEW_VIEWS_CSS
    detail_start = REVIEW_VIEWS_CSS.index(".session-detail-popunder {")
    detail_end = REVIEW_VIEWS_CSS.index("}", detail_start)
    detail_block = REVIEW_VIEWS_CSS[detail_start:detail_end]
    assert "max-height" not in detail_block
    assert "overflow" not in detail_block
