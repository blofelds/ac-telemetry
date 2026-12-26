"""Pace Progression inline-SVG view with notes hover readouts and session detail."""

from __future__ import annotations

REVIEW_PROGRESSION_JS = r"""
(function () {
  function renderSessionLapsHtml(session, state, helpers) {
    const esc = helpers.escapeHtml;
    return (session.laps || [])
      .map((lap) => {
        const hiddenByTrim = state.trimOutliers && lap.is_outlier;
        const cls = "lap-row" + (lap.is_best ? " best" : "") + (hiddenByTrim ? " trimmed" : "");
        const timeColor = lap.is_best
          ? "color:var(--green);font-weight:700"
          : lap.is_outlier
            ? "color:var(--amber);font-weight:600"
            : "color:var(--text);font-weight:500";
        const gapText = lap.is_best ? "BEST" : helpers.formatLapGapMs(lap.delta_ms);
        return (
          '<div class="' + cls + '">' +
            '<span class="muted lap-label">Lap ' + esc(lap.lap_number) + (lap.note ? " · " + esc(lap.note) : "") + "</span>" +
            '<span class="lap-time" style="' + timeColor + '">' + esc(helpers.formatLapMs(lap.lap_time_ms)) + "</span>" +
            '<span class="lap-gap">' + esc(gapText) + "</span>" +
          "</div>"
        );
      })
      .join("");
  }

  function renderSessionDetailHtml(inspected, state, helpers) {
    const lapsHtml = renderSessionLapsHtml(inspected, state, helpers);
    return (
      '<div class="muted" style="font-size:11.5px;margin-bottom:5px">' +
        "Laps (" + inspected.visible_lap_count + " shown" +
        (state.trimOutliers && inspected.outlier_count > 0 ? ", " + inspected.outlier_count + " >107% trimmed" : "") +
        ")" +
      "</div>" +
      '<div class="lap-list">' + lapsHtml + "</div>"
    );
  }

  function renderProgressionView(root, state, helpers) {
    const esc = helpers.escapeHtml;
    const palette = helpers.getThemePalette();
    const combo = helpers.getActiveCombo();
    const comboSessions = helpers.getActiveComboSessions();
    const combos = (state.payload && state.payload.combos) || [];

    if (!combo || !comboSessions.length) {
      root.innerHTML =
        '<div class="card empty-state">' +
        "<strong>No timed sessions for Pace Progression</strong>" +
        "Select a Track and Car with timed laps or reset filters above." +
        "</div>";
      return;
    }

    const firstBest = comboSessions[0].best_ms;
    const latestBest = comboSessions[comboSessions.length - 1].best_ms;
    const gainMs = firstBest != null && latestBest != null ? latestBest - firstBest : null;

    const quickChips = combos
      .slice(0, 4)
      .map((c) => {
        const active = c.key === combo.key;
        return (
          '<button type="button" class="chip-btn' + (active ? " active" : "") + '"' +
          ' data-track="' + esc(c.track) + '" data-car="' + esc(c.car) + '">' +
          esc(c.track.split(" ")[0] + " · " + c.car.split(" ")[0]) +
          "</button>"
        );
      })
      .join("");

    // Accordion: at most one session detail open; same button toggles collapse.
    const inspected =
      comboSessions.find((s) => s.session_id === state.inspectedSessionId) || null;

    const sessionListHtml = comboSessions
      .map((s, idx) => {
        const expanded = inspected && inspected.session_id === s.session_id;
        const detailId = "prog-session-detail-" + idx;
        const iqrText = s.iqr_ms != null ? (s.iqr_ms / 1000).toFixed(3) + "s" : "--";
        const btnStyle = expanded
          ? "border-color:var(--accent);background:var(--accent-soft)"
          : "";
        const detailHtml = expanded
          ? renderSessionDetailHtml(s, state, helpers)
          : "";
        return (
          '<div class="session-block">' +
            '<button type="button" class="session-item" data-inspect-sid="' + esc(s.session_id) + '"' +
            ' aria-expanded="' + (expanded ? "true" : "false") + '"' +
            ' aria-controls="' + detailId + '"' +
            (btnStyle ? ' style="' + btnStyle + '"' : "") + ">" +
            '<div class="session-item-main">' +
              '<div class="session-item-head">' +
                '<span class="session-item-title">' + esc(s.date_label) + "</span>" +
                helpers.renderTypePill(s.effective_type, s.is_legacy_blank_type) +
                (s.gt_confirmed ? helpers.renderGtBadge() : "") +
                helpers.renderSessionHash(s) +
              "</div>" +
              '<div class="session-item-notes">' + esc(s.notes || "No session notes") + "</div>" +
              helpers.renderRaceResultLine(s) +
            "</div>" +
            '<div class="session-item-metrics">' +
              '<div class="metric-col">' +
                '<div class="m-label">Best</div>' +
                '<div class="m-val' + (s.best_ms != null ? " best" : "") + '">' +
                  esc(s.best_time) +
                "</div>" +
              "</div>" +
              '<div class="metric-col">' +
                '<div class="m-label">Median</div>' +
                '<div class="m-val">' + esc(s.median_time) + "</div>" +
              "</div>" +
              '<div class="metric-col">' +
                '<div class="m-label">IQR</div>' +
                '<div class="m-val">' + esc(iqrText) + "</div>" +
              "</div>" +
            "</div>" +
            "</button>" +
            '<div id="' + detailId + '" class="session-detail-popunder" role="region"' +
            ' aria-label="Session detail"' +
            (expanded ? "" : " hidden") + ">" +
              detailHtml +
            "</div>" +
          "</div>"
        );
      })
      .join("");

    root.innerHTML =
      '<div class="stack">' +
        '<div class="card" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px">' +
          "<div>" +
            '<div style="font-size:15px;font-weight:700">' + esc(combo.track + " · " + combo.car) + "</div>" +
            '<div class="sec-sub">' +
              (state.track === "All" || state.car === "All"
                ? "Auto-selected top combo (pick any Track + Car above or in PB Matrix)"
                : "Filtered combo") +
              " · PB " + esc(combo.pb_time) +
              (gainMs != null ? " · First-to-latest delta " + esc(helpers.formatDeltaMs(gainMs)) : "") +
            "</div>" +
          "</div>" +
          '<div class="combo-chips" id="prog-combo-chips">' + quickChips + "</div>" +
        "</div>" +

        '<div class="card">' +
          '<div class="sec-head">' +
            "<div>" +
              '<div class="sec-title">Session Best, Median &amp; Running PB Lap Time (m:ss.sss)</div>' +
              '<div class="sec-sub">' +
                esc(combo.track + " · " + combo.car) + " · " +
                (state.trimOutliers
                  ? "Median computed on <=107% trimmed laps"
                  : "Median computed on all raw laps") +
                " · Click any point or session below to inspect laps &amp; notes" +
              "</div>" +
            "</div>" +
          "</div>" +
          '<div id="prog-chart"></div>' +
        "</div>" +

        '<div class="card">' +
          '<div class="sec-head">' +
            "<div>" +
              '<div class="sec-title">Grid and finish place</div>' +
              '<div class="sec-sub">Race sessions only · P1 at the top · practice sessions omitted</div>' +
            "</div>" +
          "</div>" +
          '<div id="prog-finish-chart"></div>' +
        "</div>" +

        '<div class="card">' +
          '<div class="sec-title" style="font-size:13.5px;margin-bottom:8px">' +
            "Sessions in Progression (" + comboSessions.length + ")" +
          "</div>" +
          '<div class="session-list" id="prog-sessions">' + sessionListHtml + "</div>" +
        "</div>" +
      "</div>";

    let runningPbSec = Infinity;
    const categories = [], bestVals = [], medVals = [], pbVals = [], meta = [], nums = [];
    comboSessions.forEach((s) => {
      const bSec = s.best_ms != null ? s.best_ms / 1000 : null;
      const mSec = s.median_ms != null ? s.median_ms / 1000 : null;
      if (bSec != null) { nums.push(bSec); if (bSec < runningPbSec) runningPbSec = bSec; }
      if (mSec != null) nums.push(mSec);
      categories.push(
        s.date_label + " (" + helpers.sessionTypeLabel(s.effective_type) + ")"
      );
      bestVals.push(bSec);
      medVals.push(mSec);
      pbVals.push(Number.isFinite(runningPbSec) ? runningPbSec : null);
      const flags = [s.gt_confirmed ? "GT" : null, s.is_legacy_blank_type ? "legacy blank as p" : null]
        .filter(Boolean).join(", ");
      meta.push((flags ? "[" + flags + "] " : "") + (s.notes || "No session notes"));
    });

    const yMin = nums.length ? Math.floor(Math.min(...nums) - 0.6) : 90;
    const yMax = nums.length ? Math.ceil(Math.max(...nums) + 0.6) : 100;

    window.REVIEW_SVG.mountInteractiveLinePlot(
      root.querySelector("#prog-chart"),
      {
        categories,
        series: [
          { id: "pb", name: "Running PB", color: palette.green, values: pbVals, step: true, dashed: true },
          { id: "best", name: "Session Best", color: palette.accent, values: bestVals },
          { id: "median", name: state.trimOutliers ? "Median (trimmed)" : "Median (raw)", color: palette.amber, values: medVals },
        ],
        yDomain: [yMin, yMax],
        yAxisLabel: "Lap Time (m:ss)",
        xAxisLabel: "Session Date & Type (P / R)",
        formatY: helpers.formatSecShort,
        formatTooltipVal: (v) => helpers.formatLapMs(v * 1000),
        categoryMeta: meta,
        caption:
          "Source: sessions.csv + laps.csv · Running PB tracks the all-time best lap for " +
          combo.track + " (" + combo.car + "); hover any point to read session notes.",
        onSelectCategory: (idx) => {
          const target = comboSessions[idx];
          if (target) helpers.selectInspectedSession(target.session_id);
        },
      },
      helpers
    );

    const finishHost = root.querySelector("#prog-finish-chart");
    const raceSessions = comboSessions.filter((s) => s.effective_type === "r");
    if (!raceSessions.length) {
      finishHost.innerHTML =
        '<div class="muted" style="font-size:12.5px">No race sessions in this progression.</div>';
    } else {
      function parsePlace(value) {
        const raw = String(value == null ? "" : value).trim();
        if (!/^[0-9]+$/.test(raw)) return null;
        return Number(raw);
      }
      const finishCategories = [];
      const gridVals = [];
      const finishVals = [];
      const dnfFlags = [];
      const finishMeta = [];
      const captionParts = [];
      let placeMax = 1;
      raceSessions.forEach((s) => {
        const grid = parsePlace(s.grid_position);
        const finishRaw = parsePlace(s.finish_position);
        const size = parsePlace(s.grid_size);
        const dnf = finishRaw === 0;
        const finish = finishRaw != null && finishRaw > 0 ? finishRaw : null;
        if (size != null) placeMax = Math.max(placeMax, size);
        if (grid != null) placeMax = Math.max(placeMax, grid);
        if (finish != null) placeMax = Math.max(placeMax, finish);
        finishCategories.push(
          s.date_label + (size != null ? " · " + size + " cars" : "")
        );
        gridVals.push(grid);
        finishVals.push(dnf ? null : finish);
        dnfFlags.push(dnf);
        finishMeta.push(s.notes || "No session notes");
        captionParts.push(
          s.date_label + (s.race_result ? " " + s.race_result : dnf ? " DNF" : "")
        );
      });
      if (placeMax < 2) placeMax = 16;

      window.REVIEW_SVG.mountInteractivePlacePlot(
        finishHost,
        {
          categories: finishCategories,
          gridValues: gridVals,
          finishValues: finishVals,
          dnfFlags: dnfFlags,
          yMax: placeMax,
          yAxisLabel: "Place",
          xAxisLabel: "Race session & grid size",
          categoryMeta: finishMeta,
          caption: captionParts.join(" · "),
          emptyHint: window.innerWidth <= 520
            ? "Tap a race to read grid, finish, and notes."
            : "Hover a race to read grid, finish, and notes.",
          activeIndex: raceSessions.findIndex((s) => s.session_id === state.inspectedSessionId),
          onSelectCategory: (idx) => {
            const target = raceSessions[idx];
            if (target) helpers.selectInspectedSession(target.session_id);
          },
        },
        helpers
      );
    }

    root.querySelectorAll("#prog-combo-chips button[data-track]").forEach((btn) => {
      btn.addEventListener("click", () => {
        helpers.drillIntoCombo(btn.getAttribute("data-track"), btn.getAttribute("data-car"), null);
      });
    });
    root.querySelectorAll("#prog-sessions button[data-inspect-sid]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sid = btn.getAttribute("data-inspect-sid");
        if (state.inspectedSessionId === sid) {
          // Collapse the open pop-under; chart/other sessions can reopen it.
          state.inspectedSessionId = null;
          helpers.rerender();
          return;
        }
        helpers.selectInspectedSession(sid);
      });
    });
  }

  window.REVIEW_VIEW_RENDERERS = Object.assign(window.REVIEW_VIEW_RENDERERS || {}, {
    progression: renderProgressionView,
  });
})();
""".strip()
