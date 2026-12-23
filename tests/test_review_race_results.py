"""Tests for the Race results Review tab, local chips, and result list."""

from __future__ import annotations

import json
import subprocess

from ac_telemetry.web.review import REVIEW_HTML
from ac_telemetry.web.review.shell_js import REVIEW_SHELL_JS
from ac_telemetry.web.review.styles_base import REVIEW_BASE_CSS
from ac_telemetry.web.review.styles_views import REVIEW_VIEWS_CSS
from ac_telemetry.web.review.view_overview_js import REVIEW_OVERVIEW_JS
from ac_telemetry.web.review.view_race_results_js import REVIEW_RACE_RESULTS_JS


def test_race_results_tab_sits_after_practice_vs_race() -> None:
    pvr = REVIEW_HTML.index('data-view="pvr"')
    race = REVIEW_HTML.index('data-view="race_results"')
    activity = REVIEW_HTML.index('data-view="activity"')
    assert pvr < race < activity
    assert "Race results" in REVIEW_HTML
    assert "race_results: renderRaceResultsView" in REVIEW_RACE_RESULTS_JS
    assert "renderRaceResultsView" in REVIEW_HTML


def test_race_results_chips_stay_on_the_tab_and_leave_the_filter_bar() -> None:
    filter_start = REVIEW_HTML.index('<section class="filter-bar"')
    filter_end = REVIEW_HTML.index("</section>", filter_start)
    filter_section = REVIEW_HTML[filter_start:filter_end]
    for marker in ("Grid", "Front", "Podium", "8 or fewer"):
        assert marker not in filter_section
    for marker in (
        "Race filters",
        "From the current Review filters. Overview stays unchanged.",
        '["front", "Front"]',
        '["short", "8 or fewer"]',
        '["podium", "Podium"]',
        "8 or fewer",
        "Podium",
        "DNF",
        'id="race-results-table"',
        'id="race-results-cards"',
        "Grid to finish",
        "Places gained in green",
        "helpers.renderRaceResultLine(s)",
        "show-phone",
        "hide-phone",
    ):
        assert marker in REVIEW_RACE_RESULTS_JS
    assert "raceGrid: \"all\"" in REVIEW_SHELL_JS
    assert ".show-phone { display: none; }" in REVIEW_BASE_CSS
    assert ".show-phone { display: flex; }" in REVIEW_BASE_CSS
    assert ".race-bar-mark.finish" in REVIEW_VIEWS_CSS
    assert "table.review-table td.delta-fast" in REVIEW_VIEWS_CSS
    assert "tire" not in REVIEW_RACE_RESULTS_JS.lower()
    # Progression finish chart is a separate change.
    assert "progression" not in REVIEW_RACE_RESULTS_JS.lower()


def test_race_results_filter_and_places_rules() -> None:
    script = r"""
const window = { REVIEW_VIEW_RENDERERS: {} };
eval(process.argv[1]);
const R = window.REVIEW_RACE_RESULTS;
const frontPodium = {
  effective_type: "r",
  grid_position: "4",
  grid_size: "16",
  finish_position: "2",
};
    const midFinish = {
      effective_type: "r",
      grid_position: "6",
      grid_size: "16",
      finish_position: "8",
    };
    const frontLoss = {
      effective_type: "r",
      grid_position: "1",
      grid_size: "12",
      finish_position: "3",
    };
const backDnf = {
  effective_type: "r",
  grid_position: "14",
  grid_size: "16",
  finish_position: "0",
};
const shortGrid = {
  effective_type: "r",
  grid_position: "2",
  grid_size: "8",
  finish_position: "1",
};
const practice = { effective_type: "p", grid_position: "1", grid_size: "16", finish_position: "1" };
    const payload = { sessions: [frontPodium, midFinish, backDnf, shortGrid, frontLoss, practice] };
const races = R.raceSessionsFromPayload(payload);
const frontAndPodium = races.filter((s) =>
  R.matchesRaceFilters(s, { raceGrid: "front", raceSize: "all", raceFinish: "podium" })
);
const out = {
  raceCount: races.length,
  frontBand: R.gridBand(frontPodium),
  midBand: R.gridBand(midFinish),
  backBand: R.gridBand(backDnf),
  shortBack: R.gridBand({ grid_position: "7", grid_size: "8", finish_position: "4" }),
  placesGain: R.formatPlaces(frontPodium),
      placesLoss: R.formatPlaces(frontLoss),
  placesDnf: R.formatPlaces(backDnf),
  frontPodiumIds: frontAndPodium.map((s) => s.grid_position + "->" + s.finish_position),
  shortCount: races.filter((s) =>
    R.matchesRaceFilters(s, { raceGrid: "all", raceSize: "short", raceFinish: "all" })
  ).length,
  fullCount: races.filter((s) =>
    R.matchesRaceFilters(s, { raceGrid: "all", raceSize: "full", raceFinish: "all" })
  ).length,
  finishedCount: races.filter((s) =>
    R.matchesRaceFilters(s, { raceGrid: "all", raceSize: "all", raceFinish: "finished" })
  ).length,
  dnfCount: races.filter((s) =>
    R.matchesRaceFilters(s, { raceGrid: "all", raceSize: "all", raceFinish: "dnf" })
  ).length,
  caption: R.matchSummary(2, { raceGrid: "front", raceSize: "all", raceFinish: "podium" }),
};
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        ["node", "-e", script, REVIEW_RACE_RESULTS_JS],
        check=True,
        capture_output=True,
        text=True,
    )
    data = json.loads(proc.stdout)
    assert data["raceCount"] == 5
    assert data["frontBand"] == "front"
    assert data["midBand"] == "mid"
    assert data["backBand"] == "back"
    assert data["shortBack"] == "back"
    assert data["placesGain"] == "+2"
    assert data["placesLoss"] == "-2"
    assert data["placesDnf"] == "DNF"
    assert data["frontPodiumIds"] == ["4->2", "2->1", "1->3"]
    assert data["shortCount"] == 1
    assert data["fullCount"] == 3
    assert data["finishedCount"] == 4
    assert data["dnfCount"] == 1
    assert data["caption"] == "2 races match · Front grid and podium"


def test_overview_markup_stays_free_of_race_result_chips() -> None:
    assert "Race filters" not in REVIEW_OVERVIEW_JS
    assert "raceGrid" not in REVIEW_OVERVIEW_JS
    assert 'id="filter-track"' in REVIEW_HTML
