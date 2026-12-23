"""Race results chips, desktop table, phone cards, and start-to-finish bar."""

from __future__ import annotations

REVIEW_RACE_RESULTS_LIST_JS = r"""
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

  window.REVIEW_RACE_RESULTS = Object.assign(window.REVIEW_RACE_RESULTS || {}, {
    renderFilterCard,
    renderDesktopTable,
    renderPhoneCards,
    renderGridBar,
  });
})();
""".strip()
