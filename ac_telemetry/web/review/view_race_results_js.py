"""Race results Review tab: local Grid / Size / Finish chips and result rows."""

from __future__ import annotations

from ac_telemetry.web.review.race_results_rules_js import REVIEW_RACE_RESULTS_RULES_JS

REVIEW_RACE_RESULTS_VIEW_JS = r"""
(function () {
  const R = window.REVIEW_RACE_RESULTS;
  const CHIP_GROUPS = [
    {
      key: "raceGrid",
      label: "Grid",
      chips: [
        ["all", "All"],
        ["front", "Front"],
        ["mid", "Mid"],
        ["back", "Back"],
      ],
    },
    {
      key: "raceSize",
      label: "Size",
      chips: [
        ["all", "All"],
        ["short", "8 or fewer"],
        ["full", "16"],
      ],
    },
    {
      key: "raceFinish",
      label: "Finish",
      chips: [
        ["all", "All"],
        ["podium", "Podium"],
        ["finished", "Finished"],
        ["dnf", "DNF"],
      ],
    },
  ];

  function barPercent(place, size) {
    const n = size && size > 1 ? size : R.DEFAULT_BAR_SIZE;
    if (n <= 1) return 0;
    return ((place - 1) / (n - 1)) * 100;
  }

  function renderGridBar(session) {
    const size = R.parseGridSize(session) || R.DEFAULT_BAR_SIZE;
    const grid = R.parseGrid(session);
    const finish = R.parseFinish(session);
    const startMark =
      grid == null
        ? ""
        : '<span class="race-bar-mark start" style="left:' + barPercent(grid, size) + '%"></span>';
    const finishMark =
      finish == null || finish === 0
        ? ""
        : '<span class="race-bar-mark finish" style="left:' + barPercent(finish, size) + '%"></span>';
    return (
      '<div class="race-bar">' +
        '<div class="race-bar-track">' + startMark + finishMark + "</div>" +
        '<div class="race-bar-labels"><span>P1</span><span>P' + size + "</span></div>" +
      "</div>"
    );
  }

  function ensureRaceFilterState(state) {
    if (!state.raceGrid) state.raceGrid = "all";
    if (!state.raceSize) state.raceSize = "all";
    if (!state.raceFinish) state.raceFinish = "all";
  }

  function renderFilterCard(state, esc) {
    const rows = CHIP_GROUPS.map((group) => {
      const chips = group.chips
        .map((pair) => {
          const value = pair[0];
          const label = pair[1];
          const active = state[group.key] === value;
          return (
            '<button type="button" class="chip-btn' +
            (active ? " active" : "") +
            '" data-race-filter="' +
            esc(group.key) +
            '" data-race-value="' +
            esc(value) +
            '">' +
            esc(label) +
            "</button>"
          );
        })
        .join("");
      return (
        '<div class="race-filter-row">' +
          '<div class="race-filter-label">' + esc(group.label) + "</div>" +
          '<div class="combo-chips">' + chips + "</div>" +
        "</div>"
      );
    }).join("");
    return (
      '<div class="card" id="race-filters">' +
        '<div class="sec-title">Race filters</div>' +
        '<div class="sec-sub">From the current Review filters. Overview stays unchanged.</div>' +
        rows +
      "</div>"
    );
  }

  function renderDesktopTable(rows, helpers) {
    const esc = helpers.escapeHtml;
    const body = rows
      .map((s) => {
        return (
          '<tr class="clickable" data-sid="' +
          esc(s.session_id) +
          '" data-track="' +
          esc(s.track) +
          '" data-car="' +
          esc(s.car) +
          '">' +
            "<td>" +
              '<div class="race-date">' + esc(s.date_label) + "</div>" +
              helpers.renderSessionHash(s) +
            "</td>" +
            "<td>" + esc(R.gridText(s)) + "</td>" +
            "<td>" + esc(R.sizeText(s)) + "</td>" +
            "<td>" + esc(R.finishText(s)) + "</td>" +
            '<td class="' + R.placesClass(s) + '">' + esc(R.formatPlaces(s)) + "</td>" +
            "<td>" + renderGridBar(s) + "</td>" +
          "</tr>"
        );
      })
      .join("");
    return (
      '<div class="table-wrap hide-phone">' +
        '<table class="review-table" id="race-results-table">' +
          "<thead><tr>" +
            "<th>Date</th>" +
            "<th>Grid</th>" +
            "<th>Size</th>" +
            "<th>Finish</th>" +
            "<th>Places</th>" +
            "<th>Grid to finish</th>" +
          "</tr></thead>" +
          "<tbody>" + body + "</tbody>" +
        "</table>" +
      "</div>"
    );
  }

  function renderPhoneCards(rows, helpers) {
    const esc = helpers.escapeHtml;
    return (
      '<div class="race-result-cards show-phone" id="race-results-cards">' +
        rows
          .map((s) => {
            return (
              '<button type="button" class="race-result-card" data-sid="' +
              esc(s.session_id) +
              '" data-track="' +
              esc(s.track) +
              '" data-car="' +
              esc(s.car) +
              '">' +
                '<div class="race-card-head">' +
                  '<div class="race-card-title">' +
                    esc(s.date_label + " · " + s.track) +
                  "</div>" +
                  '<div class="' + R.placesClass(s) + '">' + esc(R.formatPlaces(s)) + "</div>" +
                "</div>" +
                helpers.renderRaceResultLine(s) +
                '<div class="race-card-metrics">' +
                  '<div class="metric-col"><div class="m-label">Grid</div><div class="m-val">' +
                    esc(R.gridText(s)) +
                  "</div></div>" +
                  '<div class="metric-col"><div class="m-label">Size</div><div class="m-val">' +
                    esc(R.sizeText(s)) +
                  "</div></div>" +
                  '<div class="metric-col"><div class="m-label">Finish</div><div class="m-val">' +
                    esc(R.finishText(s)) +
                  "</div></div>" +
                "</div>" +
                renderGridBar(s) +
              "</button>"
            );
          })
          .join("") +
      "</div>"
    );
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
        : renderDesktopTable(matched, helpers) + renderPhoneCards(matched, helpers);

    root.innerHTML =
      '<div class="stack">' +
        renderFilterCard(state, esc) +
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

REVIEW_RACE_RESULTS_JS = REVIEW_RACE_RESULTS_RULES_JS + "\n\n" + REVIEW_RACE_RESULTS_VIEW_JS
