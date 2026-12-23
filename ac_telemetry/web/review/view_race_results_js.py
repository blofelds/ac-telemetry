"""Race results Review tab: assemble rules, list markup, and the view renderer."""

from __future__ import annotations

from ac_telemetry.web.review.race_results_list_js import REVIEW_RACE_RESULTS_LIST_JS
from ac_telemetry.web.review.race_results_rules_js import REVIEW_RACE_RESULTS_RULES_JS

REVIEW_RACE_RESULTS_VIEW_JS = r"""
(function () {
  const R = window.REVIEW_RACE_RESULTS;

  function ensureRaceFilterState(state) {
    if (!state.raceGrid) state.raceGrid = "all";
    if (!state.raceSize) state.raceSize = "all";
    if (!state.raceFinish) state.raceFinish = "all";
  }

  function renderRaceResultsView(root, state, helpers) {
    const esc = helpers.escapeHtml;
    ensureRaceFilterState(state);
    const summary = (state.payload && state.payload.summary) || {};
    if ((summary.total_sessions || 0) === 0) {
      root.innerHTML =
        '<div class="card empty-state">' +
        "<strong>No sessions recorded yet</strong>" +
        'Start a session on <a href="/">the rig page (/)</a> to populate <code>sessions.csv</code> and <code>laps.csv</code>.' +
        "</div>";
      return;
    }

    const races = R.raceSessionsFromPayload(state.payload)
      .slice()
      .sort((a, b) => String(b.started_at || "").localeCompare(String(a.started_at || "")));
    const matched = races.filter((s) => R.matchesRaceFilters(s, state));
    const listHtml = !races.length
      ? '<div class="muted" style="font-size:12.5px">No race sessions in the current Review filters.</div>'
      : !matched.length
        ? '<div class="muted" style="font-size:12.5px">No races match these Grid, Size, and Finish chips.</div>'
        : R.renderDesktopTable(matched, helpers) + R.renderPhoneCards(matched, helpers);

    root.innerHTML =
      '<div class="stack">' +
        R.renderFilterCard(state, esc) +
        '<div class="card">' +
          '<div class="sec-head">' +
            "<div>" +
              '<div class="sec-title">Race results</div>' +
              '<div class="sec-sub">Start and finish on each grid. Places gained in green.</div>' +
            "</div>" +
            '<div class="sec-caption">' + esc(R.matchSummary(matched.length, state)) + "</div>" +
          "</div>" +
          listHtml +
        "</div>" +
      "</div>";

    root.querySelectorAll("[data-race-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-race-filter");
        const value = btn.getAttribute("data-race-value");
        if (key && value) state[key] = value;
        helpers.rerender();
      });
    });

    root.querySelectorAll("[data-sid][data-track]").forEach((el) => {
      el.addEventListener("click", () => {
        helpers.drillIntoCombo(
          el.getAttribute("data-track"),
          el.getAttribute("data-car"),
          el.getAttribute("data-sid")
        );
      });
    });
  }

  window.REVIEW_VIEW_RENDERERS = Object.assign(window.REVIEW_VIEW_RENDERERS || {}, {
    race_results: renderRaceResultsView,
  });
})();
""".strip()

REVIEW_RACE_RESULTS_JS = "\n\n".join(
    (
        REVIEW_RACE_RESULTS_RULES_JS,
        REVIEW_RACE_RESULTS_LIST_JS,
        REVIEW_RACE_RESULTS_VIEW_JS,
    )
)
