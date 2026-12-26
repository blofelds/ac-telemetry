"""All stints Review tab: every filtered session as a table or phone cards."""

from __future__ import annotations

REVIEW_ALL_STINTS_JS = r"""
(function () {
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
            "<td>" + esc(helpers.sessionIqrText(s)) + "</td>" +
            "<td>" + esc(helpers.sessionLapsText(s, state.trimOutliers)) + "</td>" +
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
            helpers.renderSessionCardBody(s, state, { notesLines: 1 }) +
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
