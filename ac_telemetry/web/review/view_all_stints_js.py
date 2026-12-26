"""All stints Review tab: every filtered session as a table or phone cards."""

from __future__ import annotations

REVIEW_ALL_STINTS_JS = r"""
(function () {
  function iqrText(session) {
    return session.iqr_ms != null ? (session.iqr_ms / 1000).toFixed(3) + "s" : "--";
  }

  function lapsText(session, state) {
    if (state.trimOutliers && session.outlier_count > 0) {
      return session.visible_lap_count + "/" + session.lap_count;
    }
    return String(session.visible_lap_count);
  }

  function emptyCopy(summary) {
    if ((summary.total_sessions || 0) === 0) {
      return (
        '<div class="card empty-state">' +
        "<strong>No sessions recorded yet</strong>" +
        'Start a session on <a href="/">the rig page (/)</a> to populate <code>sessions.csv</code> and <code>laps.csv</code>.' +
        "</div>"
      );
    }
    return '<div class="muted" style="font-size:12.5px">No sessions in current filter view.</div>';
  }

  function renderDesktopTable(sessions, state, helpers) {
    const esc = helpers.escapeHtml;
    const body = sessions
      .map((s) => {
        return (
          '<tr class="clickable"' +
            ' data-sid="' + esc(s.session_id) + '"' +
            ' data-track="' + esc(s.track) + '"' +
            ' data-car="' + esc(s.car) + '">' +
            '<td class="all-stints-date">' + esc(s.date_label) + " " + helpers.renderSessionHash(s) + "</td>" +
            "<td>" + esc(s.track) + "</td>" +
            "<td>" + esc(s.car) + "</td>" +
            "<td>" + helpers.renderTypePill(s.effective_type, s.is_legacy_blank_type) + "</td>" +
            '<td class="pb-cell">' + esc(s.best_time) + "</td>" +
            "<td>" + esc(s.median_time) + "</td>" +
            "<td>" + esc(iqrText(s)) + "</td>" +
            "<td>" + esc(lapsText(s, state)) + "</td>" +
          "</tr>"
        );
      })
      .join("");
    return (
      '<div class="table-wrap hide-phone">' +
        '<table class="review-table" id="all-stints-table">' +
          "<thead><tr>" +
            "<th>Date</th>" +
            "<th>Track</th>" +
            "<th>Car</th>" +
            "<th>Type</th>" +
            "<th>Best</th>" +
            "<th>Median</th>" +
            "<th>IQR</th>" +
            "<th>Laps</th>" +
          "</tr></thead>" +
          "<tbody>" + body + "</tbody>" +
        "</table>" +
      "</div>"
    );
  }

  function renderPhoneCards(sessions, state, helpers) {
    const esc = helpers.escapeHtml;
    const cards = sessions
      .map((s) => {
        return (
          '<button type="button" class="session-item"' +
            ' data-sid="' + esc(s.session_id) + '"' +
            ' data-track="' + esc(s.track) + '"' +
            ' data-car="' + esc(s.car) + '">' +
            '<div class="session-item-main">' +
              '<div class="session-item-head">' +
                '<span class="session-item-title">' +
                  esc(s.date_label + " · " + s.track + " · " + s.car) +
                "</span>" +
                helpers.renderTypePill(s.effective_type, s.is_legacy_blank_type) +
                helpers.renderSessionHash(s) +
              "</div>" +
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
                '<div class="m-label">Laps</div>' +
                '<div class="m-val">' + esc(lapsText(s, state)) + "</div>" +
              "</div>" +
            "</div>" +
          "</button>"
        );
      })
      .join("");
    return '<div class="all-stints-cards show-phone" id="all-stints-cards">' + cards + "</div>";
  }

  function renderAllStintsView(root, state, helpers) {
    const esc = helpers.escapeHtml;
    const data = state.payload;
    if (!data) return;
    const summary = data.summary || {};
    const sessions = data.sessions || [];

    if ((summary.total_sessions || 0) === 0) {
      root.innerHTML = emptyCopy(summary);
      return;
    }

    const listHtml = !sessions.length
      ? emptyCopy(summary)
      : renderDesktopTable(sessions, state, helpers) + renderPhoneCards(sessions, state, helpers);

    root.innerHTML =
      '<div class="stack">' +
        '<div class="card">' +
          '<div class="sec-head">' +
            "<div>" +
              '<div class="sec-title">All matching stints</div>' +
              '<div class="sec-sub">Every session that passes the current Review filters · click a row to open Pace Progression.</div>' +
            "</div>" +
            '<div class="sec-caption">' +
              esc(sessions.length) +
              " session" +
              (sessions.length === 1 ? "" : "s") +
            "</div>" +
          "</div>" +
          listHtml +
        "</div>" +
      "</div>";

    root.querySelectorAll("[data-sid][data-track][data-car]").forEach((el) => {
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
    all_stints: renderAllStintsView,
  });
})();
""".strip()
