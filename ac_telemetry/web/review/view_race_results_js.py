"""Race results Review tab: local Grid / Size / Finish chips and result rows."""

from __future__ import annotations

REVIEW_RACE_RESULTS_JS = r"""
(function () {
  const GRID_FRONT_MAX = 4;
  const GRID_BACK_COUNT = 4;
  const SIZE_SHORT_MAX = 8;
  const SIZE_FULL = 16;
  const PODIUM_MAX = 3;
  const DEFAULT_BAR_SIZE = 16;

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

  function parseIntField(raw, minimum, maximum) {
    const text = String(raw == null ? "" : raw).trim();
    if (!/^[0-9]+$/.test(text)) return null;
    const number = Number(text);
    if (number < minimum || number > maximum) return null;
    return number;
  }

  function parseGridSize(session) {
    return parseIntField(session && session.grid_size, 1, 16);
  }

  function positionCap(session) {
    const size = parseGridSize(session);
    return size == null ? 16 : size;
  }

  function parseGrid(session) {
    return parseIntField(session && session.grid_position, 1, positionCap(session));
  }

  function parseFinish(session) {
    const cap = positionCap(session);
    const finish = parseIntField(session && session.finish_position, 0, cap);
    return finish;
  }

  function gridBand(session) {
    const grid = parseGrid(session);
    if (grid == null) return null;
    const size = parseGridSize(session) || DEFAULT_BAR_SIZE;
    if (grid <= GRID_FRONT_MAX) return "front";
    const backStart = Math.max(GRID_FRONT_MAX + 1, size - GRID_BACK_COUNT + 1);
    if (grid >= backStart) return "back";
    return "mid";
  }

  function matchesRaceFilters(session, filters) {
    const grid = (filters && filters.raceGrid) || "all";
    const size = (filters && filters.raceSize) || "all";
    const finish = (filters && filters.raceFinish) || "all";
    if (grid !== "all" && gridBand(session) !== grid) return false;
    const gridSize = parseGridSize(session);
    if (size === "short" && (gridSize == null || gridSize > SIZE_SHORT_MAX)) return false;
    if (size === "full" && gridSize !== SIZE_FULL) return false;
    const place = parseFinish(session);
    if (finish === "podium" && (place == null || place < 1 || place > PODIUM_MAX)) return false;
    if (finish === "finished" && (place == null || place < 1)) return false;
    if (finish === "dnf" && place !== 0) return false;
    return true;
  }

  function raceSessionsFromPayload(payload) {
    const sessions = (payload && payload.sessions) || [];
    return sessions.filter((s) => s && s.effective_type === "r");
  }

  function placesDelta(session) {
    const grid = parseGrid(session);
    const finish = parseFinish(session);
    if (grid == null || finish == null || finish === 0) return null;
    return grid - finish;
  }

  function formatPlaces(session) {
    const finish = parseFinish(session);
    if (finish === 0) return "DNF";
    const delta = placesDelta(session);
    if (delta == null) return "—";
    if (delta > 0) return "+" + delta;
    return String(delta);
  }

  function placesClass(session) {
    const delta = placesDelta(session);
    if (delta != null && delta > 0) return "delta-fast";
    return "muted";
  }

  function barPercent(place, size) {
    const n = size && size > 1 ? size : DEFAULT_BAR_SIZE;
    if (n <= 1) return 0;
    return ((place - 1) / (n - 1)) * 100;
  }

  function renderGridBar(session) {
    const size = parseGridSize(session) || DEFAULT_BAR_SIZE;
    const grid = parseGrid(session);
    const finish = parseFinish(session);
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

  function chipCaptionBits(filters) {
    const bits = [];
    const grid = (filters && filters.raceGrid) || "all";
    const size = (filters && filters.raceSize) || "all";
    const finish = (filters && filters.raceFinish) || "all";
    if (grid === "front") bits.push("Front grid");
    if (grid === "mid") bits.push("Mid grid");
    if (grid === "back") bits.push("Back grid");
    if (size === "short") bits.push("8 or fewer");
    if (size === "full") bits.push("16 cars");
    if (finish === "podium") bits.push("podium");
    if (finish === "finished") bits.push("finished");
    if (finish === "dnf") bits.push("DNF");
    return bits;
  }

  function matchSummary(count, filters) {
    const noun = count === 1 ? "race" : "races";
    const bits = chipCaptionBits(filters);
    if (!bits.length) return count + " " + noun;
    const joined =
      bits.length === 1
        ? bits[0]
        : bits.slice(0, -1).join(", ") + " and " + bits[bits.length - 1];
    return count + " " + noun + " match · " + joined;
  }

  function gridText(session) {
    const grid = parseGrid(session);
    return grid == null ? "—" : "P" + grid;
  }

  function sizeText(session) {
    const size = parseGridSize(session);
    return size == null ? "—" : String(size);
  }

  function finishText(session) {
    const finish = parseFinish(session);
    if (finish == null) return "—";
    if (finish === 0) return "DNF";
    return "P" + finish;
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
            "<td>" + esc(gridText(s)) + "</td>" +
            "<td>" + esc(sizeText(s)) + "</td>" +
            "<td>" + esc(finishText(s)) + "</td>" +
            '<td class="' + placesClass(s) + '">' + esc(formatPlaces(s)) + "</td>" +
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
                  '<div class="' + placesClass(s) + '">' + esc(formatPlaces(s)) + "</div>" +
                "</div>" +
                helpers.renderRaceResultLine(s) +
                '<div class="race-card-metrics">' +
                  '<div class="metric-col"><div class="m-label">Grid</div><div class="m-val">' +
                    esc(gridText(s)) +
                  "</div></div>" +
                  '<div class="metric-col"><div class="m-label">Size</div><div class="m-val">' +
                    esc(sizeText(s)) +
                  "</div></div>" +
                  '<div class="metric-col"><div class="m-label">Finish</div><div class="m-val">' +
                    esc(finishText(s)) +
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

    const races = raceSessionsFromPayload(state.payload)
      .slice()
      .sort((a, b) => String(b.started_at || "").localeCompare(String(a.started_at || "")));
    const matched = races.filter((s) => matchesRaceFilters(s, state));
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
            '<div class="sec-caption">' + esc(matchSummary(matched.length, state)) + "</div>" +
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

  window.REVIEW_RACE_RESULTS = {
    GRID_FRONT_MAX,
    GRID_BACK_COUNT,
    SIZE_SHORT_MAX,
    SIZE_FULL,
    PODIUM_MAX,
    gridBand,
    matchesRaceFilters,
    raceSessionsFromPayload,
    placesDelta,
    formatPlaces,
    matchSummary,
  };

  window.REVIEW_VIEW_RENDERERS = Object.assign(window.REVIEW_VIEW_RENDERERS || {}, {
    race_results: renderRaceResultsView,
  });
})();
""".strip()
