"""Shared client-side formatting, theme palette, and badge helpers for /review."""

from __future__ import annotations

REVIEW_HELPERS_JS = r"""
(function () {
  const THEME_KEY = "ac_telemetry_review_theme";

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatLapMs(ms) {
    if (ms == null || !Number.isFinite(Number(ms))) return "--:--.---";
    const total = Math.round(Number(ms));
    if (total < 0) return "--:--.---";
    const mins = Math.floor(total / 60000);
    const secs = Math.floor((total % 60000) / 1000);
    const rem = total % 1000;
    return mins + ":" + String(secs).padStart(2, "0") + "." + String(rem).padStart(3, "0");
  }

  function formatDeltaMs(deltaMs) {
    if (deltaMs == null || !Number.isFinite(Number(deltaMs))) return "--";
    const val = Number(deltaMs);
    const sign = val >= 0 ? "+" : "-";
    return sign + (Math.abs(val) / 1000).toFixed(3) + "s";
  }

  // Pace Progression pop-under gaps match the Sessions dossier: BEST, or
  // signed thousandths with no s suffix. Other Review deltas keep formatDeltaMs.
  function formatLapGapMs(deltaMs) {
    if (deltaMs == null || !Number.isFinite(Number(deltaMs))) return "--";
    const val = Math.round(Number(deltaMs));
    if (val === 0) return "BEST";
    const sign = val > 0 ? "+" : "-";
    const abs = Math.abs(val);
    if (abs >= 60000) return sign + formatLapMs(abs);
    return sign + (abs / 1000).toFixed(3);
  }

  function formatSecShort(sec) {
    const mins = Math.floor(sec / 60);
    const rem = sec - mins * 60;
    return mins + ":" + (rem < 10 ? "0" : "") + rem.toFixed(1);
  }

  function getThemePalette() {
    const cs = getComputedStyle(document.documentElement);
    const v = (name, fallback) => (cs.getPropertyValue(name) || "").trim() || fallback;
    return {
      bg: v("--bg", "#0b0e14"),
      surface: v("--surface", "#141923"),
      surfaceMuted: v("--surface-muted", "#0f141e"),
      border: v("--border", "#232c3d"),
      text: v("--text", "#e5e9f0"),
      textMuted: v("--text-muted", "#8892a6"),
      accent: v("--accent", "#3b82f6"),
      accentSoft: v("--accent-soft", "#16253f"),
      green: v("--green", "#10b981"),
      greenSoft: v("--green-soft", "#0e2922"),
      amber: v("--amber", "#f59e0b"),
      amberSoft: v("--amber-soft", "#2b2110"),
      red: v("--red", "#ef4444"),
      purple: v("--purple", "#a78bfa"),
      purpleSoft: v("--purple-soft", "#231b33"),
      grid: v("--grid", "#1f2736"),
    };
  }

  function sessionTypeLabel(effectiveType) {
    if (effectiveType === "r") return "Race";
    if (effectiveType === "t") return "Technique";
    return "Practice";
  }

  function sessionTypeClass(effectiveType) {
    if (effectiveType === "r") return "race";
    if (effectiveType === "t") return "technique";
    return "practice";
  }

  function renderTypePill(effectiveType, isLegacy) {
    const cls = sessionTypeClass(effectiveType);
    const word = sessionTypeLabel(effectiveType);
    const title = isLegacy
      ? "Legacy blank session_type: grouped under Practice"
      : word + " session";
    const label = word + (isLegacy ? "*" : "");
    return '<span class="pill-type ' + cls + '" title="' + escapeHtml(title) + '">' +
      escapeHtml(label) + "</span>";
  }

  function renderGtBadge() {
    return '<span class="badge-gt" title="Accuracy ground-truth confirmed stint">GT</span>';
  }

  // Same hash4 convention as Phone UI / Accuracy (session_id first four chars).
  function sessionHash4(session) {
    const s = session || {};
    const id = String(s.session_id || s.id || "");
    return id ? id.slice(0, 4) : "----";
  }

  function renderRaceResultLine(session) {
    const line = session && session.race_result ? String(session.race_result) : "";
    if (!line) return "";
    return '<div class="session-race-result">' + escapeHtml(line) + "</div>";
  }

  function renderSessionHash(session) {
    const s = session || {};
    const id = String(s.session_id || s.id || "");
    const hash = sessionHash4(s);
    const title = id ? "Session id " + id : "Session id unavailable";
    return (
      '<span class="session-hash" title="' + escapeHtml(title) + '">' +
      escapeHtml(hash) +
      "</span>"
    );
  }

  function sessionIqrText(session) {
    const s = session || {};
    return s.iqr_ms != null ? (s.iqr_ms / 1000).toFixed(3) + "s" : "--";
  }

  // Visible laps, or visible/total when Auto-trim hides outlier laps.
  function sessionLapsText(session, trimOutliers) {
    const s = session || {};
    if (trimOutliers && s.outlier_count > 0) return s.visible_lap_count + "/" + s.lap_count;
    return String(s.visible_lap_count);
  }

  function renderMetricCol(label, value, valueClass) {
    return (
      '<div class="metric-col">' +
        '<div class="m-label">' + escapeHtml(label) + "</div>" +
        '<div class="m-val' + (valueClass || "") + '">' + escapeHtml(value) + "</div>" +
      "</div>"
    );
  }

  // Inner HTML of a Review .session-item card. Callers own the <button>, its
  // data attributes, and any wrapper such as the Pace Progression pop-under.
  // showCombo: false drops track and car from the title on one-combo views.
  // notesLines: 0 shows every note line; 1 collapses notes to one ellipsised line.
  function renderSessionCardBody(session, state, options) {
    const s = session || {};
    const opts = options || {};
    const showCombo = opts.showCombo !== false;
    const oneLineNotes = opts.notesLines === 1;
    const title = showCombo ? s.date_label + " · " + s.track + " · " + s.car : s.date_label;
    return (
      '<div class="session-item-main">' +
        '<div class="session-item-head">' +
          '<span class="session-item-title' + (showCombo ? " combo-title" : "") + '">' +
            escapeHtml(title) +
          "</span>" +
          renderTypePill(s.effective_type, s.is_legacy_blank_type) +
          (s.gt_confirmed ? renderGtBadge() : "") +
          renderSessionHash(s) +
          (s.lap_count === 0 ? '<span class="badge-empty">0 laps</span>' : "") +
        "</div>" +
        '<div class="session-item-notes' + (oneLineNotes ? " notes-one-line" : "") + '">' +
          escapeHtml(s.notes || "No session notes") +
        "</div>" +
        renderRaceResultLine(s) +
      "</div>" +
      '<div class="session-item-metrics">' +
        renderMetricCol("Best", s.best_time, s.best_ms != null ? " best" : "") +
        renderMetricCol("Median", s.median_time) +
        renderMetricCol("IQR", sessionIqrText(s)) +
        renderMetricCol("Laps", sessionLapsText(s, !!(state && state.trimOutliers))) +
      "</div>"
    );
  }

  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
  }

  function syncThemeButton() {
    const light = currentTheme() === "light";
    const btn = document.getElementById("theme-toggle");
    if (!btn) return;
    const label = light ? "Switch to dark theme" : "Switch to clean light";
    btn.setAttribute("aria-label", label);
    btn.setAttribute("title", label);
    btn.setAttribute("aria-pressed", light ? "true" : "false");
  }

  function toggleTheme(onChanged) {
    const next = currentTheme() === "light" ? "dark" : "light";
    if (next === "light") document.documentElement.setAttribute("data-theme", "light");
    else document.documentElement.removeAttribute("data-theme");
    try { localStorage.setItem(THEME_KEY, next); } catch (e) { /* ignore */ }
    syncThemeButton();
    if (typeof onChanged === "function") onChanged();
  }

  window.REVIEW_HELPERS = Object.assign(window.REVIEW_HELPERS || {}, {
    escapeHtml,
    formatLapMs,
    formatDeltaMs,
    formatLapGapMs,
    formatSecShort,
    getThemePalette,
    sessionTypeLabel,
    sessionTypeClass,
    renderTypePill,
    renderGtBadge,
    sessionHash4,
    renderSessionHash,
    renderRaceResultLine,
    sessionIqrText,
    sessionLapsText,
    renderSessionCardBody,
    syncThemeButton,
    toggleTheme,
  });
})();
""".strip()
