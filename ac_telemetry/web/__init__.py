"""Phone-friendly LAN UI: sessions, live lap time, capture status, ROI debug."""

from ac_telemetry.runtime_info import short_git_sha
from ac_telemetry.web.session_title import SESSION_TITLE_JS
from ac_telemetry.web.stint_scroll import STINT_SCROLL_JS

_STATUS_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>AC Telemetry</title>
  <style>
    :root {
      --bg: #10151b;
      --panel: #1a222c;
      --text: #e8eef4;
      --muted: #8b9aab;
      --ok: #3dba7a;
      --warn: #d4a017;
      --bad: #d35a5a;
      --accent: #4a8fd4;
      --line: #2a3542;
      --input: #0f1419;
      --lap: #e6c07b;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "IBM Plex Sans", "Segoe UI", sans-serif;
      background:
        radial-gradient(900px 480px at 80% -20%, #1c2f42 0%, transparent 55%),
        radial-gradient(700px 400px at 0% 100%, #162018 0%, transparent 50%),
        var(--bg);
      color: var(--text);
      min-height: 100vh;
      padding: 1rem 1rem 2.5rem;
    }
    h1 { font-size: 1.4rem; font-weight: 600; margin: 1.75rem 0 0.2rem; }
    h2 { font-size: 0.85rem; font-weight: 600; text-transform: uppercase;
         letter-spacing: 0.05em; color: var(--muted); margin: 1.5rem 0 0.75rem; }
    .sub { color: var(--muted); margin: 0 0 0.35rem; font-size: 0.92rem; }
    .sub + h2 { margin-top: 0.65rem; }
    .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 1rem;
      max-width: 420px;
    }
    label {
      display: block;
      font-size: 0.78rem;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.04em;
      margin: 0.65rem 0 0.3rem;
    }
    label:first-child { margin-top: 0; }
    input, textarea, select {
      width: 100%;
      background: var(--input);
      color: var(--text);
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 0.7rem 0.75rem;
      font: inherit;
      font-size: 1rem;
    }
    .suggest-row {
      display: flex; align-items: stretch; gap: 0.35rem;
    }
    .suggest-row input { flex: 1; min-width: 0; }
    .btn-clear-suggest {
      flex: 0 0 auto;
      width: 2.75rem;
      min-height: 2.75rem;
      padding: 0;
      background: #2a3542;
      color: var(--muted);
      font-size: 1.25rem;
      line-height: 1;
    }
    .btn-clear-suggest:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }
    textarea { min-height: 4.5rem; resize: vertical; }
    .actions { display: flex; gap: 0.6rem; margin-top: 0.85rem; flex-wrap: wrap; align-items: center; }
    button {
      flex: 1;
      min-height: 2.75rem;
      border: 0;
      border-radius: 6px;
      font: inherit;
      font-weight: 600;
      font-size: 1rem;
      cursor: pointer;
      padding: 0.65rem 1rem;
    }
    button:disabled { opacity: 0.45; cursor: not-allowed; }
    .btn-start { background: var(--ok); color: #062016; }
    .btn-end { background: var(--bad); color: #fff; }
    .btn-cancel { background: #2a3542; color: var(--text); }
    .session-type-group {
      margin-top: 0.85rem;
      border: 1px solid var(--line);
      border-radius: 6px;
      overflow: hidden;
      background: var(--input);
    }
    .session-type-group[aria-disabled="true"] {
      opacity: 0.45;
      pointer-events: none;
    }
    .session-type-row {
      display: flex;
      align-items: center;
      gap: 0.7rem;
      width: 100%;
      min-height: 48px;
      margin: 0;
      padding: 0.65rem 0.85rem;
      font: inherit;
      font-size: 1rem;
      color: var(--text);
      text-transform: none;
      letter-spacing: normal;
      cursor: pointer;
      user-select: none;
      border-bottom: 1px solid var(--line);
      background: transparent;
    }
    .session-type-row:last-child { border-bottom: 0; }
    .session-type-row:has(input:checked) {
      background: rgba(74, 143, 212, 0.14);
    }
    .session-type-row:focus-within {
      outline: 2px solid var(--accent);
      outline-offset: -2px;
      position: relative;
      z-index: 1;
    }
    .session-type-row input {
      width: 1.15rem;
      height: 1.15rem;
      margin: 0;
      padding: 0;
      flex: 0 0 auto;
      border: 0;
      border-radius: 0;
      background: transparent;
      accent-color: var(--accent);
    }
    .badge.type-p { background: #16253f; color: var(--accent); }
    .badge.type-r { background: #2b2110; color: var(--warn); }
    .badge.type-t { background: #231b33; color: #a78bfa; }
    .race-start-fields { margin-top: 0.35rem; }
    .dialog-backdrop {
      position: fixed; inset: 0; z-index: 40;
      display: flex; align-items: flex-end; justify-content: center;
      padding: 1rem; background: rgba(8, 12, 16, 0.72);
    }
    .dialog-backdrop.is-hidden { display: none !important; }
    .dialog {
      width: 100%; max-width: 420px;
      background: var(--panel); border: 1px solid var(--line);
      border-radius: 8px; padding: 1rem;
    }
    .dialog-title {
      font-size: 1.1rem; font-weight: 600; margin: 0 0 0.45rem;
    }
    .dialog-hint {
      color: var(--muted); font-size: 0.88rem; margin: 0 0 0.35rem;
      line-height: 1.35;
    }
    .msg { margin-top: 0.75rem; font-size: 0.9rem; color: var(--muted); min-height: 1.2em; }
    .msg.err { color: var(--bad); }
    .current {
      margin-top: 0.85rem;
      padding-top: 0.85rem;
      border-top: 1px solid var(--line);
      font-size: 0.92rem;
    }
    .current .meta { color: var(--muted); font-size: 0.78rem; margin-top: 0.25rem; }
    .current .badge { margin-left: 0.35rem; }
    .grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 0.55rem;
      max-width: 420px;
    }
    .stat {
      background: var(--panel);
      border: 1px solid var(--line);
      padding: 0.75rem 0.85rem;
      border-radius: 6px;
    }
    .stat .label { color: var(--muted); font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.04em; }
    .stat .value { font-size: 1.05rem; margin-top: 0.2rem; font-variant-numeric: tabular-nums; }
    .dot { display: inline-block; width: 0.5rem; height: 0.5rem; border-radius: 50%; margin-right: 0.35rem; }
    .dot.on { background: var(--ok); }
    .dot.warn { background: var(--warn); }
    .dot.off { background: var(--bad); }
    .dot.muted { background: var(--muted); }
    .history {
      list-style: none;
      margin: 0;
      padding: 0;
      max-width: 420px;
    }
    .history li {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 0.75rem 0.85rem;
      margin-bottom: 0.5rem;
      font-size: 0.9rem;
      min-width: 0;
      max-width: 100%;
      overflow: hidden;
    }
    .history li.tap {
      cursor: pointer;
      -webkit-tap-highlight-color: transparent;
    }
    .history li.tap:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }
    .history li.tap:active { border-color: var(--accent); }
    .history .meta { color: var(--muted); font-size: 0.78rem; margin-top: 0.25rem; }
    /* History rows show every note line (row may grow taller); width stays fixed. */
    .history .history-notes {
      min-width: 0;
      max-width: 100%;
      overflow-wrap: anywhere;
      white-space: pre-line;
    }
    .history .history-result {
      color: var(--muted);
      font-size: 0.78rem;
      margin-top: 0.25rem;
    }
    .history .chev {
      float: right; color: var(--muted); font-size: 0.85rem; margin-top: 0.1rem;
    }
    .badge {
      display: inline-block;
      font-size: 0.7rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      padding: 0.15rem 0.4rem;
      border-radius: 3px;
      margin-left: 0.35rem;
      vertical-align: middle;
    }
    .badge.run { background: #1e3d2e; color: var(--ok); }
    .badge.stop { background: #2a3038; color: var(--muted); }
    .badge.gt { background: #1e3d2e; color: var(--ok); }
    .stint {
      list-style: none;
      margin: 0.75rem 0 0;
      padding: 0;
      max-width: 420px;
      max-height: 14.5rem;
      overflow-y: auto;
      -webkit-overflow-scrolling: touch;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: var(--panel);
    }
    .stint li {
      display: flex;
      gap: 0.55rem;
      align-items: baseline;
      padding: 0.45rem 0.75rem;
      font-size: 0.92rem;
      font-variant-numeric: tabular-nums;
      border-bottom: 1px solid var(--line);
    }
    .stint li:last-child { border-bottom: 0; }
    .stint .num { color: var(--muted); min-width: 1.6rem; }
    .stint .time { flex: 1; }
    .stint .delta { color: var(--muted); min-width: 3.4rem; text-align: right; }
    .stint li.best .time,
    .stint li.best .delta { color: var(--lap); font-weight: 600; }
    .stint li.outlier { color: var(--muted); opacity: 0.65; }
    .stint li.outlier .delta { color: var(--muted); }
    .stint .empty {
      color: var(--muted);
      font-size: 0.85rem;
      padding: 0.65rem 0.75rem;
    }
    a { color: var(--accent); }
    footer { margin-top: 1.75rem; color: var(--muted); font-size: 0.78rem; max-width: 420px; }
    footer .build {
      margin-top: 0.45rem;
      font-family: "IBM Plex Mono", "Consolas", monospace;
      font-size: 0.72rem;
      letter-spacing: 0.02em;
    }
    #dossier-view { display: none; max-width: 420px; }
    body.dossier #home-view { display: none; }
    body.dossier #dossier-view { display: block; }
    .btn-back {
      background: transparent; color: var(--accent); border: 0;
      padding: 0.35rem 0; min-height: auto; flex: none;
      font-weight: 600; font-size: 0.95rem; cursor: pointer;
    }
    .dossier-title {
      font-size: 1.15rem; font-weight: 600; margin: 0.5rem 0 0.25rem;
      line-height: 1.35;
    }
    .dossier-title .badge { margin-left: 0.35rem; }
    .dossier-meta {
      color: var(--muted); font-size: 0.88rem; margin: 0 0 0.85rem;
    }
    .dossier-notes {
      background: var(--panel); border: 1px solid var(--line);
      border-radius: 6px; padding: 0.7rem 0.85rem; margin: 0 0 0.85rem;
      font-size: 0.9rem;
      min-width: 0;
      overflow-wrap: anywhere;
      white-space: pre-line;
    }
    .dossier-notes.empty { color: var(--muted); white-space: normal; }
    .dossier-result {
      color: var(--muted); font-size: 0.88rem; margin: -0.45rem 0 0.85rem;
    }
    .view-toggle {
      display: inline-flex; gap: 0; margin: 0.25rem 0 0.75rem;
      border: 1px solid var(--line); border-radius: 6px; overflow: hidden;
    }
    .view-toggle button {
      flex: none; min-height: 2.25rem; border-radius: 0;
      background: var(--panel); color: var(--muted);
      padding: 0.4rem 0.9rem; font-size: 0.85rem;
    }
    .view-toggle button.active {
      background: #243040; color: var(--text);
    }
    .lap-list {
      list-style: none; margin: 0; padding: 0;
    }
    .lap-list li {
      display: grid;
      grid-template-columns: 2.5rem 1fr auto;
      gap: 0.5rem;
      align-items: baseline;
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 0.55rem 0.75rem;
      margin-bottom: 0.4rem;
      font-variant-numeric: tabular-nums;
      font-size: 0.95rem;
    }
    .lap-list li.best { border-color: #3a5a3a; }
    .lap-list .n { color: var(--muted); }
    .lap-list .t { color: var(--text); }
    .lap-list .d { color: var(--muted); font-size: 0.88rem; }
    .lap-list li.best .d { color: var(--ok); font-weight: 600; }
    .lap-board {
      width: 100%; border-collapse: collapse;
      font-family: "IBM Plex Mono", "Consolas", monospace;
      font-size: 0.88rem; font-variant-numeric: tabular-nums;
    }
    .lap-board th, .lap-board td {
      text-align: left; padding: 0.4rem 0.45rem;
      border-bottom: 1px solid var(--line);
    }
    .lap-board th { color: var(--muted); font-weight: 600; font-size: 0.72rem;
      text-transform: uppercase; letter-spacing: 0.04em; }
    .lap-board tr.best td { color: var(--ok); }
    .lap-board .gap { text-align: right; color: var(--muted); }
    .lap-board tr.best .gap { color: var(--ok); font-weight: 600; }
    .dossier-empty { color: var(--muted); font-size: 0.9rem; margin: 0.5rem 0; }
    .is-hidden { display: none !important; }
    .top-nav {
      display: flex; justify-content: space-between; align-items: center;
      gap: 0.75rem; max-width: 420px; margin: 0 0 0.75rem; font-size: 0.85rem;
    }
    .top-nav .brand { font-weight: 600; color: var(--text); }
    .top-nav .links { display: flex; gap: 0.75rem; }
  </style>
</head>
<body>
  <div id="home-view">
  <nav class="top-nav" aria-label="Main navigation">
    <span class="brand">AC Telemetry</span>
    <span class="links"><a href="/review">Review</a><a href="/accuracy">Accuracy</a></span>
  </nav>
  <div class="grid">
    <div class="stat"><div class="label">Last recorded</div><div class="value" id="lap-recorded">…</div></div>
    <div class="stat"><div class="label">Displayed</div><div class="value" id="lap-display" style="color:var(--lap)">…</div></div>
    <div class="stat"><div class="label">Lap #</div><div class="value" id="lap-number">…</div></div>
    <div class="stat"><div class="label">Reader</div><div class="value" id="lap-reader">…</div></div>
  </div>

  <h2>Stint</h2>
  <ul class="stint" id="stint" aria-live="polite">
    <li class="empty">No session running.</li>
  </ul>

  <h2>Session</h2>
  <div class="panel" id="session-panel">
    <label for="track">Track</label>
    <div class="suggest-row">
      <input id="track" type="text" list="track-suggestions" autocomplete="off"
             placeholder="e.g. Monza" />
      <button type="button" class="btn-clear-suggest" id="track-clear"
              aria-label="Clear track" title="Clear to show all suggestions">×</button>
    </div>
    <datalist id="track-suggestions"></datalist>
    <label for="car">Car</label>
    <div class="suggest-row">
      <input id="car" type="text" list="car-suggestions" autocomplete="off"
             placeholder="e.g. Ferrari 488 GT3" />
      <button type="button" class="btn-clear-suggest" id="car-clear"
              aria-label="Clear car" title="Clear to show all suggestions">×</button>
    </div>
    <datalist id="car-suggestions"></datalist>
    <label for="notes">Notes</label>
    <textarea id="notes" placeholder="Optional — tyre set, weather, setup…"></textarea>
    <div class="session-type-group" id="session-type-group" role="radiogroup"
         aria-label="Session type">
      <label class="session-type-row" for="session-type-p">
        <input type="radio" name="session-type" id="session-type-p" value="p" checked />
        Practice
      </label>
      <label class="session-type-row" for="session-type-r">
        <input type="radio" name="session-type" id="session-type-r" value="r" />
        Race
      </label>
      <label class="session-type-row" for="session-type-t">
        <input type="radio" name="session-type" id="session-type-t" value="t" />
        Technique
      </label>
    </div>
    <div id="race-start-fields" class="race-start-fields is-hidden">
      <label for="opposition">Opposition</label>
      <select id="opposition" aria-label="Opposition">
        <option value="">—</option>
        <option value="ve">Very Easy</option>
        <option value="e">Easy</option>
        <option value="m">Medium</option>
        <option value="h">Hard</option>
        <option value="vh">Very Hard</option>
        <option value="a">Alien</option>
        <option value="hu">Human</option>
      </select>
      <label for="grid-size">Grid size</label>
      <select id="grid-size" aria-label="Grid size"></select>
      <label for="grid-position">Starting grid</label>
      <select id="grid-position" aria-label="Starting grid"></select>
    </div>
    <div class="actions">
      <button type="button" class="btn-start" id="btn-start">Start session</button>
      <button type="button" class="btn-end" id="btn-end" disabled>End session</button>
    </div>
    <p class="msg" id="msg"></p>
    <div class="current" id="current">No session running.</div>
  </div>

  <h2>Capture</h2>
  <div class="grid">
    <div class="stat"><div class="label">Capture</div><div class="value" id="running">…</div></div>
    <div class="stat"><div class="label">Detect</div><div class="value" id="detect-health">…</div></div>
    <div class="stat"><div class="label">FPS</div><div class="value" id="fps">…</div></div>
    <div class="stat"><div class="label">Backend</div><div class="value" id="backend">…</div></div>
    <div class="stat"><div class="label">Profile</div><div class="value" id="profile">…</div></div>
  </div>

  <h1>AC Telemetry</h1>
  <p class="sub">Lap times · sessions · LAN only</p>
  <h2>History</h2>
  <ul class="history" id="history"><li class="meta">Loading…</li></ul>

  <footer>
    <a href="/review">Review</a> · <a href="/health">/health</a> · <a href="/metrics">/metrics</a> ·
    <a href="/api/sessions">/api/sessions</a> · <a href="/api/laps">/api/laps</a> ·
    <a href="/debug">ROI debug</a>
    <div class="build">commit __GIT_SHA__</div>
  </footer>
  </div>

  <div id="end-dialog" class="dialog-backdrop is-hidden" role="dialog"
       aria-modal="true" aria-labelledby="end-dialog-title">
    <div class="dialog">
      <div class="dialog-title" id="end-dialog-title">End session</div>
      <p class="dialog-hint">
        Check that the last lap on screen is reflected in
        <strong style="color:var(--text);font-weight:600">Last recorded</strong>
        before ending.
      </p>
      <label for="driven-laps">Driven laps</label>
      <select id="driven-laps" aria-label="Driven laps"></select>
      <div id="finish-position-wrap" class="is-hidden">
        <label for="finish-position">Finishing position</label>
        <select id="finish-position" aria-label="Finishing position"></select>
      </div>
      <div class="actions">
        <button type="button" class="btn-cancel" id="btn-end-cancel">Cancel</button>
        <button type="button" class="btn-end" id="btn-end-confirm">End session</button>
      </div>
    </div>
  </div>

  <div id="dossier-view" aria-live="polite">
    <button type="button" class="btn-back" id="dossier-back">← History</button>
    <div class="dossier-title" id="dossier-title">Session</div>
    <p class="dossier-meta" id="dossier-meta"></p>
    <p class="dossier-result is-hidden" id="dossier-result"></p>
    <div class="dossier-notes empty" id="dossier-notes">No notes.</div>
    <div class="grid" style="margin-bottom:0.75rem">
      <div class="stat"><div class="label">Laps</div><div class="value" id="dossier-laps-n">—</div></div>
      <div class="stat"><div class="label">Best</div><div class="value" id="dossier-best" style="color:var(--lap)">—</div></div>
      <div class="stat"><div class="label">5-lap pace</div><div class="value" id="dossier-pace-5">—</div></div>
      <div class="stat"><div class="label">10-lap pace</div><div class="value" id="dossier-pace-10">—</div></div>
    </div>
    <div class="view-toggle" role="group" aria-label="Lap view">
      <button type="button" id="view-list" class="active" data-view="list">List</button>
      <button type="button" id="view-board" data-view="board">Board</button>
    </div>
    <p class="dossier-empty is-hidden" id="dossier-empty">No laps recorded.</p>
    <ul class="lap-list" id="dossier-lap-list"></ul>
    <table class="lap-board is-hidden" id="dossier-lap-board">
      <thead><tr><th>#</th><th>Time</th><th class="gap">Gap</th></tr></thead>
      <tbody id="dossier-lap-board-body"></tbody>
    </table>
  </div>

  <script>
    /*__SESSION_TITLE_JS__*/
    /*__STINT_SCROLL_JS__*/
    const $ = (id) => document.getElementById(id);
    const SESSION_TYPE_KEY = "ac_telemetry_session_type";
    const LEGACY_RACE_KEY = "ac_telemetry_race";
    let currentId = null;
    let runningSessionType = null;
    let dossierId = null;
    let dossierView = "list";
    let dossierPoll = null;
    let stintSessionId = null;

    function sessionTypeInputs() {
      return Array.from(document.querySelectorAll('input[name="session-type"]'));
    }

    function selectedSessionType() {
      const hit = sessionTypeInputs().find((el) => el.checked);
      return hit ? hit.value : "p";
    }

    function setSessionType(value) {
      const wanted = (value === "r" || value === "t") ? value : "p";
      sessionTypeInputs().forEach((el) => {
        el.checked = el.value === wanted;
      });
    }

    function setSessionTypeDisabled(disabled) {
      const group = $("session-type-group");
      if (group) group.setAttribute("aria-disabled", disabled ? "true" : "false");
      sessionTypeInputs().forEach((el) => { el.disabled = !!disabled; });
    }

    function sessionTypeLabel(value) {
      if (value === "r") return "Race";
      if (value === "t") return "Technique";
      return "Practice";
    }

    function renderTypeBadge(value) {
      const code = (value === "r" || value === "t") ? value : "p";
      return '<span class="badge type-' + code + '">' +
        escapeHtml(sessionTypeLabel(code)) + "</span>";
    }

    const OPPOSITION_LABELS = {
      ve: "Very Easy",
      e: "Easy",
      m: "Medium",
      h: "Hard",
      vh: "Very Hard",
      a: "Alien",
      hu: "Human",
    };

    function isRaceUi() {
      // Type radios lock after Start, so live race fields follow the running row.
      if (runningSessionType) return runningSessionType === "r";
      return selectedSessionType() === "r";
    }

    function fillPositionOptions(sel, from, to, zeroLabel, force) {
      if (!sel) return;
      if (sel.options.length && !force) return;
      const previous = sel.value;
      sel.innerHTML = "";
      const blank = document.createElement("option");
      blank.value = "";
      blank.textContent = "—";
      sel.appendChild(blank);
      for (let i = from; i <= to; i++) {
        const opt = document.createElement("option");
        opt.value = String(i);
        opt.textContent = (i === 0 && zeroLabel) ? zeroLabel : String(i);
        sel.appendChild(opt);
      }
      const keep = Array.from(sel.options).some((opt) => opt.value === previous);
      sel.value = keep ? previous : "";
    }

    function positionCap() {
      const size = parseInt($("grid-size").value, 10);
      if (size >= 1 && size <= 30) return Math.min(24, size);
      return 24;
    }

    function fillRacePickers() {
      fillPositionOptions($("grid-size"), 1, 30, null, false);
      const cap = positionCap();
      fillPositionOptions($("grid-position"), 1, cap, null, true);
      fillPositionOptions($("finish-position"), 0, cap, "0 (DNF)", true);
    }

    function syncRaceFields() {
      fillRacePickers();
      const show = isRaceUi();
      $("race-start-fields").classList.toggle("is-hidden", !show);
      $("finish-position-wrap").classList.toggle("is-hidden", !show);
    }

    function formatRaceResultLine(session) {
      const s = session || {};
      const kind = s.session_type;
      if (kind !== "r" && kind !== "race") return "";
      const parts = [];
      const label = OPPOSITION_LABELS[String(s.opposition || "").trim().toLowerCase()];
      if (label) parts.push("Opposition: " + label);
      const grid = String(s.grid_position || "").trim();
      const size = String(s.grid_size || "").trim();
      const gridText = grid && size ? "P" + grid + "/" + size : (grid ? "P" + grid : "");
      const finish = String(s.finish_position || "").trim();
      const finishText = finish === "0" ? "DNF" : (finish ? "P" + finish : "");
      if (gridText && finishText) parts.push(gridText + " → " + finishText);
      else if (gridText) parts.push(gridText);
      else if (finishText) parts.push(finishText);
      return parts.join(" · ");
    }

    function loadSessionTypeChoice() {
      try {
        let stored = localStorage.getItem(SESSION_TYPE_KEY);
        if (!stored) {
          // Migrate the old Race checkbox preference once.
          const legacy = localStorage.getItem(LEGACY_RACE_KEY);
          if (legacy === "1") stored = "r";
          else if (legacy === "0") stored = "p";
        }
        setSessionType(stored || "p");
      } catch (e) { /* private mode / blocked storage */ }
    }

    function saveSessionTypeChoice() {
      try {
        localStorage.setItem(SESSION_TYPE_KEY, selectedSessionType());
      } catch (e) { /* ignore */ }
    }

    function setMsg(text, isErr) {
      const el = $("msg");
      el.textContent = text || "";
      el.className = "msg" + (isErr ? " err" : "");
    }

    function renderStint(laps, sessionId) {
      const ul = $("stint");
      if (!sessionId) {
        ul.innerHTML = "<li class=\\"empty\\">No session running.</li>";
        return;
      }
      if (!laps || !laps.length) {
        ul.innerHTML = "<li class=\\"empty\\">No laps yet.</li>";
        return;
      }
      const bestMs = sessionBestMs(laps);
      ul.innerHTML = laps.map((row) => {
        const ms = parseLapMs(row);
        const num = row.lap_number != null && row.lap_number !== ""
          ? "#" + row.lap_number
          : "#—";
        const time = (row.lap_time && String(row.lap_time).trim()) || "—";
        let delta = "—";
        if (ms != null && bestMs != null) {
          delta = formatDeltaMs(ms - bestMs);
        }
        const cls = stintRowClass(ms, bestMs);
        return "<li class=\\"" + cls + "\\">" +
          "<span class=\\"num\\">" + escapeHtml(num) + "</span>" +
          "<span class=\\"time\\">" + escapeHtml(time) + "</span>" +
          "<span class=\\"delta\\">" + escapeHtml(delta) + "</span>" +
          "</li>";
      }).join("");
    }

    async function refreshStint() {
      if (!currentId) {
        stintSessionId = null;
        renderStint([], null);
        return;
      }
      try {
        const r = await fetch(
          "/api/laps?session_id=" + encodeURIComponent(currentId) + "&limit=100"
        );
        const d = await r.json();
        stintSessionId = currentId;
        // API returns newest-first — keep that order for thumb-scroll.
        renderStint(d.laps || [], currentId);
      } catch (e) {
        if (stintSessionId !== currentId) {
          $("stint").innerHTML =
            "<li class=\\"empty\\">Could not load laps.</li>";
        }
      }
    }

    function renderCurrent(session) {
      if (!session) {
        currentId = null;
        runningSessionType = null;
        $("current").textContent = "No session running.";
        $("btn-start").disabled = false;
        $("btn-end").disabled = true;
        setSessionTypeDisabled(false);
        syncRaceFields();
        renderStint([], null);
        return;
      }
      const prevId = currentId;
      currentId = session.session_id;
      runningSessionType = session.session_type || null;
      // Current strip B: track · car + type + LIVE; muted stamp · hash4.
      $("current").innerHTML =
        escapeHtml(formatSessionIdentity(session)) +
        " " + renderTypeBadge(session.session_type) +
        " <span class=\\"badge run\\">LIVE</span>" +
        "<div class=\\"meta\\">started " +
        escapeHtml(sessionStamp(session)) +
        " · " +
        escapeHtml(sessionHash4(session)) +
        "</div>";
      $("btn-start").disabled = true;
      $("btn-end").disabled = false;
      setSessionTypeDisabled(true);
      if (session.session_type === "r" || session.session_type === "p" ||
          session.session_type === "t") {
        setSessionType(session.session_type);
      }
      if (!$("track").value) $("track").value = session.track || "";
      if (!$("car").value) $("car").value = session.car || "";
      if (!$("notes").value) $("notes").value = session.notes || "";
      fillRacePickers();
      if (!$("opposition").value) $("opposition").value = session.opposition || "";
      if (!$("grid-size").value) $("grid-size").value = session.grid_size || "";
      fillRacePickers();
      if (!$("grid-position").value) {
        $("grid-position").value = session.grid_position || "";
      }
      syncRaceFields();
      if (prevId !== currentId) refreshStint();
    }

    function prefillFromLastSession(sessions) {
      // Newest-first from GET /api/sessions — reuse history, no extra endpoint.
      if (!sessions || !sessions.length) return;
      const last = sessions[0];
      if (!$("track").value) $("track").value = last.track || "";
      if (!$("car").value) $("car").value = last.car || "";
    }

    function renderHistory(sessions) {
      // History layout A (session header mockups): lead with track · car;
      // demote stamp/hash; live cue only when running — never a stopped tag.
      const ul = $("history");
      if (!sessions || !sessions.length) {
        ul.innerHTML = "<li class=\\"meta\\">No sessions yet.</li>";
        return;
      }
      ul.innerHTML = sessions.map((s) => {
        const badge = s.status === "running"
          ? "<span class=\\"badge run\\">live</span>"
          : "";
        const typeBadge = " " + renderTypeBadge(s.session_type);
        const gtBadge = s.gt_confirmed
          ? "<span class=\\"badge gt\\">GT</span>"
          : "";
        // UI-only label; API/CSV session fields stay unchanged.
        const title = formatSessionIdentity(s);
        const meta =
          formatSessionStampShort(s.started_at) + " · " + formatSessionHash4(s);
        const notes = s.notes
          ? "<div class=\\"meta history-notes\\">" + escapeHtml(s.notes) + "</div>"
          : "";
        const result = formatRaceResultLine(s);
        const resultHtml = result
          ? "<div class=\\"meta history-result\\">" + escapeHtml(result) + "</div>"
          : "";
        const sid = escapeHtml(s.session_id || "");
        return "<li class=\\"tap\\" role=\\"button\\" tabindex=\\"0\\" data-session-id=\\"" +
          sid + "\\"><span class=\\"chev\\" aria-hidden=\\"true\\">›</span><div>" +
          escapeHtml(title) + typeBadge + badge + gtBadge + "</div>" +
          "<div class=\\"meta\\">" + escapeHtml(meta) + "</div>" + resultHtml + notes + "</li>";
      }).join("");
    }

    function escapeHtml(s) {
      return String(s)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function setDossierViewMode(mode) {
      dossierView = mode === "board" ? "board" : "list";
      $("view-list").classList.toggle("active", dossierView === "list");
      $("view-board").classList.toggle("active", dossierView === "board");
      const hasLaps = $("dossier-lap-list").children.length > 0;
      $("dossier-empty").classList.toggle("is-hidden", hasLaps);
      $("dossier-lap-list").classList.toggle(
        "is-hidden", !hasLaps || dossierView !== "list"
      );
      $("dossier-lap-board").classList.toggle(
        "is-hidden", !hasLaps || dossierView !== "board"
      );
    }

    function renderDossierLaps(laps) {
      const list = $("dossier-lap-list");
      const body = $("dossier-lap-board-body");
      list.innerHTML = "";
      body.innerHTML = "";
      if (!laps || !laps.length) {
        setDossierViewMode(dossierView);
        return;
      }
      list.innerHTML = laps.map((lap) => {
        const n = lap.lap_number != null ? String(lap.lap_number) : "—";
        const t = lap.lap_time || "—";
        const d = lap.delta_text || "—";
        const cls = lap.is_best ? " class=\\"best\\"" : "";
        return "<li" + cls + "><span class=\\"n\\">#" +
          escapeHtml(n) + "</span><span class=\\"t\\">" + escapeHtml(t) +
          "</span><span class=\\"d\\">" + escapeHtml(d) + "</span></li>";
      }).join("");
      body.innerHTML = laps.map((lap) => {
        const n = lap.lap_number != null ? String(lap.lap_number) : "—";
        const t = lap.lap_time || "—";
        const d = lap.delta_text || "—";
        const best = lap.is_best ? " class=\\"best\\"" : "";
        return "<tr" + best + "><td>" + escapeHtml(n) + "</td><td>" +
          escapeHtml(t) + "</td><td class=\\"gap\\">" + escapeHtml(d) +
          "</td></tr>";
      }).join("");
      setDossierViewMode(dossierView);
    }

    function renderDossier(payload) {
      const session = (payload && payload.session) || {};
      const summary = (payload && payload.summary) || {};
      // Dossier B: track · car (+ type / GT badges); muted stamp · status · hash4.
      const typeBadge = " " + renderTypeBadge(session.session_type);
      const gtBadge = summary.gt_confirmed
        ? " <span class=\\"badge gt\\">GT confirmed</span>"
        : "";
      $("dossier-title").innerHTML =
        escapeHtml(formatSessionIdentity(session)) + typeBadge + gtBadge;
      $("dossier-meta").textContent =
        sessionStamp(session) +
        " · " +
        (session.status || "—") +
        " · " +
        sessionHash4(session);
      const result = formatRaceResultLine(session);
      const resultEl = $("dossier-result");
      if (result) {
        resultEl.textContent = result;
        resultEl.classList.remove("is-hidden");
      } else {
        resultEl.textContent = "";
        resultEl.classList.add("is-hidden");
      }
      const notes = (session.notes || "").trim();
      const notesEl = $("dossier-notes");
      if (notes) {
        notesEl.textContent = notes;
        notesEl.classList.remove("empty");
      } else {
        notesEl.textContent = "No notes.";
        notesEl.classList.add("empty");
      }
      $("dossier-laps-n").textContent =
        summary.lap_count != null ? String(summary.lap_count) : "—";
      $("dossier-best").textContent = summary.best_lap_time || "—";
      $("dossier-pace-5").textContent = summary.pace_5_lap_time || "—";
      $("dossier-pace-10").textContent = summary.pace_10_lap_time || "—";
      renderDossierLaps(summary.laps || []);
    }

    async function loadDossier(sessionId) {
      if (!sessionId) return;
      // Keep prior content on poll refresh; only show Loading on first open / session switch.
      const showLoading = dossierId !== sessionId;
      dossierId = sessionId;
      document.body.classList.add("dossier");
      if (showLoading) $("dossier-title").textContent = "Loading…";
      try {
        const r = await fetch(
          "/api/sessions/" + encodeURIComponent(sessionId) + "/summary"
        );
        const d = await r.json().catch(() => ({}));
        if (!r.ok) {
          $("dossier-title").textContent = "Session not found";
          $("dossier-meta").textContent = d.detail || ("HTTP " + r.status);
          renderDossierLaps([]);
          return;
        }
        renderDossier(d);
      } catch (e) {
        $("dossier-title").textContent = "Could not load session";
        $("dossier-meta").textContent = String(e);
        renderDossierLaps([]);
      }
    }

    function openDossier(sessionId) {
      if (!sessionId) return;
      if (location.hash !== "#session/" + sessionId) {
        location.hash = "session/" + sessionId;
        return;
      }
      loadDossier(sessionId);
      if (dossierPoll) clearInterval(dossierPoll);
      // Refresh while a live session dossier is open (no main-page stint scroll).
      dossierPoll = setInterval(() => {
        if (dossierId) loadDossier(dossierId);
      }, 5000);
    }

    function closeDossier() {
      dossierId = null;
      document.body.classList.remove("dossier");
      if (dossierPoll) {
        clearInterval(dossierPoll);
        dossierPoll = null;
      }
      if (location.hash.indexOf("#session/") === 0) {
        history.replaceState(null, "", location.pathname + location.search);
      }
    }

    function syncHashRoute() {
      const m = /^#session\\/([^/]+)$/.exec(location.hash || "");
      if (m) openDossier(decodeURIComponent(m[1]));
      else closeDossier();
    }

    function renderDetectHealth(det) {
      // Distinct from Capture: capture.running can stay true while detect dies.
      if (!det || det.enabled === false) {
        return '<span class="dot muted"></span>off';
      }
      if (det.health === "ok") {
        return '<span class="dot on"></span>ok';
      }
      if (det.health === "degraded") {
        return '<span class="dot warn"></span>degraded';
      }
      return '<span class="dot off"></span>stopped';
    }

    async function refreshStatus() {
      try {
        const r = await fetch("/api/status");
        const d = await r.json();
        const on = d.running;
        $("running").innerHTML =
          '<span class="dot ' + (on ? "on" : "off") + '"></span>' +
          (on ? "running" : "stopped");
        $("detect-health").innerHTML = renderDetectHealth(d.detect);
        $("backend").textContent = d.backend;
        $("profile").textContent = d.profile;
        $("fps").textContent =
          (d.measured_fps ?? "—") + " / " + (d.target_fps ?? "—");
        renderCurrent(d.session || null);
        const lap = d.lap || {};
        $("lap-display").textContent = lap.displayed_time || "—";
        $("lap-recorded").textContent = lap.last_recorded_time || "—";
        $("lap-number").textContent =
          (lap.lap_number != null ? lap.lap_number : "—");
        $("lap-reader").textContent =
          (lap.enabled === false ? "off" : (lap.reader || "—"));
        // Stint list: poll with status so new laps appear without a second timer.
        refreshStint();
      } catch (e) {
        $("running").textContent = "unreachable";
        $("detect-health").textContent = "unreachable";
      }
    }

    async function refreshHistory() {
      try {
        const r = await fetch("/api/sessions?limit=20");
        const d = await r.json();
        const sessions = d.sessions || [];
        renderHistory(sessions);
        if (d.current) renderCurrent(d.current);
        else prefillFromLastSession(sessions);
      } catch (e) {
        $("history").innerHTML = "<li class=\\"meta\\">Could not load history.</li>";
      }
    }

    function fillSuggestionList(datalistId, values) {
      // DOM option.value avoids HTML injection from stored track/car strings.
      const list = $(datalistId);
      list.innerHTML = "";
      (values || []).forEach((value) => {
        const opt = document.createElement("option");
        opt.value = String(value);
        list.appendChild(opt);
      });
    }

    async function refreshSuggestions() {
      // From sessions.csv via GET /api/sessions/suggestions — fail silently.
      try {
        const r = await fetch("/api/sessions/suggestions");
        if (!r.ok) return;
        const d = await r.json();
        fillSuggestionList("track-suggestions", d.tracks);
        fillSuggestionList("car-suggestions", d.cars);
      } catch (e) { /* offline / API error — keep typing */ }
    }

    // Select-all on focus: easy replace while typing. Clear button empties the
    // field so native datalist can show the full suggestion list (browsers
    // otherwise filter by the current value — painful on mobile Safari/Chrome).
    ["track", "car"].forEach((id) => {
      $(id).addEventListener("focus", function () { this.select(); });
    });
    $("track-clear").addEventListener("click", () => {
      $("track").value = "";
      $("track").focus();
    });
    $("car-clear").addEventListener("click", () => {
      $("car").value = "";
      $("car").focus();
    });

    $("history").addEventListener("click", (ev) => {
      const li = ev.target.closest("li[data-session-id]");
      if (!li) return;
      openDossier(li.getAttribute("data-session-id"));
    });
    $("history").addEventListener("keydown", (ev) => {
      if (ev.key !== "Enter" && ev.key !== " ") return;
      const li = ev.target.closest("li[data-session-id]");
      if (!li) return;
      ev.preventDefault();
      openDossier(li.getAttribute("data-session-id"));
    });
    $("dossier-back").addEventListener("click", () => {
      closeDossier();
    });
    document.querySelector(".view-toggle").addEventListener("click", (ev) => {
      const btn = ev.target.closest("button[data-view]");
      if (!btn) return;
      setDossierViewMode(btn.getAttribute("data-view"));
    });
    window.addEventListener("hashchange", syncHashRoute);

    // Phone end-session picker: allow long stints without capping mid-race.
    const DRIVEN_LAPS_MAX = 99;

    function notesWithDrivenLaps(notes, n) {
      // Append a clear driven-laps line for later GT / accuracy review.
      const line = "Driven laps: " + n;
      const trimmed = (notes || "").trim();
      return trimmed ? trimmed + "\\n" + line : line;
    }

    function fillDrivenLapsOptions() {
      const sel = $("driven-laps");
      if (sel.options.length) return;
      for (let i = 0; i <= DRIVEN_LAPS_MAX; i++) {
        const opt = document.createElement("option");
        opt.value = String(i);
        opt.textContent = String(i);
        sel.appendChild(opt);
      }
    }

    function openEndDialog() {
      fillDrivenLapsOptions();
      // Starting guess from recorded stint rows; operator corrects for misses/extras.
      const recorded = document.querySelectorAll("#stint li:not(.empty)").length;
      $("driven-laps").value = String(Math.min(DRIVEN_LAPS_MAX, Math.max(0, recorded)));
      fillRacePickers();
      $("finish-position").value = "";
      syncRaceFields();
      $("end-dialog").classList.remove("is-hidden");
    }

    function closeEndDialog() {
      $("end-dialog").classList.add("is-hidden");
    }

    sessionTypeInputs().forEach((el) => {
      el.addEventListener("change", () => {
        saveSessionTypeChoice();
        syncRaceFields();
      });
    });
    loadSessionTypeChoice();
    $("grid-size").addEventListener("change", fillRacePickers);
    syncRaceFields();

    $("btn-start").addEventListener("click", async () => {
      setMsg("Starting…");
      saveSessionTypeChoice();
      try {
        const r = await fetch("/api/sessions", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            track: $("track").value.trim(),
            car: $("car").value.trim(),
            notes: $("notes").value.trim(),
            session_type: selectedSessionType(),
            opposition: selectedSessionType() === "r" ? $("opposition").value : "",
            grid_size: selectedSessionType() === "r" ? $("grid-size").value : "",
            grid_position: selectedSessionType() === "r" ? $("grid-position").value : "",
          }),
        });
        const d = await r.json().catch(() => ({}));
        if (!r.ok) {
          setMsg(d.detail || ("HTTP " + r.status), true);
          return;
        }
        setMsg("Session started.");
        renderCurrent(d.session);
        refreshStint();
        refreshHistory();
        refreshSuggestions();
      } catch (e) {
        setMsg(String(e), true);
      }
    });

    $("btn-end").addEventListener("click", () => {
      if (!currentId) return;
      openEndDialog();
    });

    $("btn-end-cancel").addEventListener("click", () => {
      closeEndDialog();
    });

    $("end-dialog").addEventListener("click", (ev) => {
      if (ev.target === $("end-dialog")) closeEndDialog();
    });

    $("btn-end-confirm").addEventListener("click", async () => {
      if (!currentId) return;
      const driven = $("driven-laps").value;
      const notes = notesWithDrivenLaps($("notes").value, driven);
      $("notes").value = notes;
      closeEndDialog();
      setMsg("Ending…");
      try {
        // Flush mid-session form edits onto the stopped row (start alone is not enough).
        const r = await fetch("/api/sessions/" + encodeURIComponent(currentId) + "/end", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            track: $("track").value.trim(),
            car: $("car").value.trim(),
            notes: notes,
            opposition: isRaceUi() ? $("opposition").value : "",
            grid_size: isRaceUi() ? $("grid-size").value : "",
            grid_position: isRaceUi() ? $("grid-position").value : "",
            finish_position: isRaceUi() ? $("finish-position").value : "",
          }),
        });
        const d = await r.json().catch(() => ({}));
        if (!r.ok) {
          setMsg(d.detail || ("HTTP " + r.status), true);
          return;
        }
        setMsg("Session ended.");
        // Keep car/track for the next session; clear notes only.
        const ended = d.session || {};
        $("track").value = ended.track || "";
        $("car").value = ended.car || "";
        $("notes").value = "";
        $("opposition").value = "";
        $("grid-size").value = "";
        $("grid-position").value = "";
        $("finish-position").value = "";
        fillRacePickers();
        renderCurrent(null);
        refreshStint();
        refreshHistory();
        refreshSuggestions();
      } catch (e) {
        setMsg(String(e), true);
      }
    });

    refreshStatus();
    refreshHistory();
    refreshSuggestions();
    syncHashRoute();
    refreshStint();
    setInterval(refreshStatus, 2000);
    setInterval(refreshHistory, 10000);
  </script>
</body>
</html>
"""

STATUS_HTML = (
    _STATUS_HTML.replace("/*__SESSION_TITLE_JS__*/", SESSION_TITLE_JS)
    .replace("/*__STINT_SCROLL_JS__*/", STINT_SCROLL_JS)
    .replace("__GIT_SHA__", short_git_sha())
)

DEBUG_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>AC Telemetry — ROI debug</title>
  <style>
    :root {
      --bg: #10151b; --panel: #1a222c; --text: #e8eef4; --muted: #8b9aab;
      --bad: #d35a5a; --accent: #4a8fd4; --line: #2a3542; --lap: #e6c07b;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; padding: 1rem 1rem 2.5rem;
      font-family: "IBM Plex Sans", "Segoe UI", sans-serif;
      background: var(--bg); color: var(--text); min-height: 100vh;
    }
    h1 { font-size: 1.25rem; font-weight: 600; margin: 0 0 0.25rem; }
    .sub { color: var(--muted); margin: 0 0 1rem; font-size: 0.9rem; }
    .err {
      background: #2a1818; border: 1px solid #5a2a2a; color: var(--bad);
      border-radius: 6px; padding: 0.75rem 0.85rem; margin: 0 0 1rem;
      font-size: 0.9rem; white-space: pre-wrap; max-width: 960px;
    }
    .err.empty { display: none; }
    .meta {
      display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
      gap: 0.5rem; max-width: 960px; margin-bottom: 1rem;
    }
    .stat {
      background: var(--panel); border: 1px solid var(--line);
      border-radius: 6px; padding: 0.65rem 0.75rem;
    }
    .stat .label { color: var(--muted); font-size: 0.7rem; text-transform: uppercase; }
    .stat .value { margin-top: 0.15rem; font-variant-numeric: tabular-nums; font-size: 0.95rem; }
    figure { margin: 0 0 1.25rem; max-width: 960px; }
    figcaption { color: var(--muted); font-size: 0.8rem; margin: 0.4rem 0 0.5rem; }
    img {
      display: block; max-width: 100%; height: auto;
      background: #000; border: 1px solid var(--line); border-radius: 4px;
    }
    .crop img { max-width: 320px; image-rendering: pixelated; }
    a { color: var(--accent); }
    .actions { display: flex; gap: 0.6rem; flex-wrap: wrap; margin: 0 0 1.25rem; max-width: 960px; }
    .btn-download {
      display: inline-block; text-decoration: none;
      background: var(--accent); color: #061018; font-weight: 600;
      border-radius: 6px; padding: 0.7rem 1rem; font-size: 0.95rem;
    }
    .btn-download:hover { filter: brightness(1.08); }
    .glyph-panel {
      background: var(--panel); border: 1px solid var(--line);
      border-radius: 6px; padding: 0.85rem 1rem; margin: 0 0 1.25rem; max-width: 960px;
    }
    .glyph-panel label {
      display: block; color: var(--muted); font-size: 0.72rem;
      text-transform: uppercase; letter-spacing: 0.04em; margin: 0 0 0.35rem;
    }
    .glyph-row { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; }
    .glyph-row input, .glyph-row select {
      background: #0f1419; color: var(--text); border: 1px solid var(--line);
      border-radius: 6px; padding: 0.55rem 0.65rem; font: inherit; font-size: 1rem;
    }
    .glyph-row button {
      border: 0; border-radius: 6px; font: inherit; font-weight: 600;
      font-size: 0.95rem; cursor: pointer; padding: 0.65rem 1rem;
      background: #3dba7a; color: #062016;
    }
    .glyph-row button.secondary { background: #2a3542; color: var(--text); }
    .glyph-row button:disabled { opacity: 0.45; cursor: not-allowed; }
    .glyph-msg { margin: 0.55rem 0 0; font-size: 0.85rem; color: var(--muted); min-height: 1.2em; }
    .glyph-msg.err { color: var(--bad); }
    .glyph-msg.ok { color: #3dba7a; }
    .crop-wrap {
      position: relative; display: inline-block; max-width: 100%;
      cursor: crosshair; user-select: none; touch-action: none;
    }
    .crop-wrap img { max-width: 320px; image-rendering: pixelated; }
    .sel {
      position: absolute; border: 1px solid #e6c07b; background: rgba(230, 192, 123, 0.2);
      pointer-events: none; display: none;
    }
    footer { margin-top: 1.5rem; color: var(--muted); font-size: 0.78rem; }
    code { font-size: 0.85em; }
  </style>
</head>
<body>
  <h1>ROI debug</h1>
  <p class="sub">
    Latest capture frame + <code>rois.lap_time</code> overlay.
    Auto-refreshes. No ffmpeg — JPEG from the in-memory handoff.
  </p>

  <div class="err empty" id="last-error"></div>

  <div class="meta">
    <div class="stat"><div class="label">Backend</div><div class="value" id="backend">…</div></div>
    <div class="stat"><div class="label">Frame size</div><div class="value" id="size">…</div></div>
    <div class="stat"><div class="label">ROI lap_time</div><div class="value" id="roi">…</div></div>
    <div class="stat"><div class="label">Displayed</div><div class="value" id="displayed" style="color:var(--lap)">…</div></div>
    <div class="stat"><div class="label">Reader</div><div class="value" id="reader">…</div></div>
    <div class="stat"><div class="label">Session</div><div class="value" id="session">…</div></div>
  </div>

  <div class="actions">
    <a class="btn-download" id="btn-download"
       href="/api/debug/rois.jpg"
       download="ac-telemetry-rois.jpg">
      Download full-res ROI screenshot
    </a>
  </div>
  <p class="sub" style="margin-top:-0.5rem; max-width:960px">
    Saves the capture-resolution JPEG (all configured ROI boxes drawn) so you
    can measure pixels locally — the preview below is scaled to the page.
    Direct URL: <code>/api/debug/rois.jpg</code>
  </p>

  <div class="glyph-panel">
    <label for="glyph-symbol">Save glyph from lap_time ROI</label>
    <p class="sub" style="margin:0 0 0.65rem">
      Writes a PNG under <code id="glyphs-dir">glyphs_dir</code>
      (bundled <code>ac_*</code> templates may be ACC — capture real AC digits here).
      Optional: click-drag on the ROI crop below to save a sub-rect; clear selection
      to save the full strip. Leave symbol empty for <code>pending/&lt;timestamp&gt;.png</code>.
    </p>
    <div class="glyph-row">
      <select id="glyph-symbol" aria-label="Symbol">
        <option value="">(pending dump)</option>
        <option>0</option><option>1</option><option>2</option><option>3</option>
        <option>4</option><option>5</option><option>6</option><option>7</option>
        <option>8</option><option>9</option>
        <option value=":">:</option>
        <option value=".">.</option>
      </select>
      <button type="button" id="btn-save-glyph">Save glyph</button>
      <button type="button" class="secondary" id="btn-clear-sel">Clear selection</button>
    </div>
    <p class="glyph-msg" id="glyph-msg"></p>
  </div>

  <figure>
    <figcaption>Overlay preview — green box is <code>rois.lap_time</code>
      (<a href="/api/debug/overlay/lap_time.jpg" target="_blank">inline JPEG</a>)</figcaption>
    <img id="overlay" alt="Frame with lap_time ROI" src="/api/debug/overlay/lap_time.jpg" />
  </figure>

  <figure class="crop">
    <figcaption>ROI crop
      (<a href="/api/debug/roi/lap_time.jpg" target="_blank">/api/debug/roi/lap_time.jpg</a>)
      · full frame
      (<a href="/api/debug/frame.jpg" target="_blank">/api/debug/frame.jpg</a>)
      · drag to select a single glyph</figcaption>
    <div class="crop-wrap" id="crop-wrap">
      <img id="crop" alt="lap_time ROI crop" src="/api/debug/roi/lap_time.jpg" draggable="false" />
      <div class="sel" id="sel"></div>
    </div>
  </figure>

  <p class="sub" style="max-width:960px">
    Empty lap UI usually means: OCR miss, wrong ROI, no open session
    (laps not persisted), or reader/import error — see <code>last_error</code> above.
  </p>

  <footer><a href="/">← Status UI</a></footer>

  <script>
    const $ = (id) => document.getElementById(id);
    let selection = null; // {x,y,width,height} in natural image pixels
    let drag = null;

    function bust(img) {
      const base = img.getAttribute("src").split("?")[0];
      img.src = base + "?t=" + Date.now();
    }

    function setGlyphMsg(text, kind) {
      const el = $("glyph-msg");
      el.textContent = text || "";
      el.className = "glyph-msg" + (kind ? " " + kind : "");
    }

    function clearSelection() {
      selection = null;
      $("sel").style.display = "none";
      setGlyphMsg("Selection cleared — Save glyph writes the full ROI strip.");
    }

    function clientToNatural(ev) {
      const img = $("crop");
      const rect = img.getBoundingClientRect();
      const sx = img.naturalWidth / rect.width;
      const sy = img.naturalHeight / rect.height;
      const x = Math.max(0, Math.min(rect.width, ev.clientX - rect.left)) * sx;
      const y = Math.max(0, Math.min(rect.height, ev.clientY - rect.top)) * sy;
      return { x: x, y: y };
    }

    function paintSelection() {
      const img = $("crop");
      const box = $("sel");
      if (!selection || !img.naturalWidth) {
        box.style.display = "none";
        return;
      }
      const rect = img.getBoundingClientRect();
      const sx = rect.width / img.naturalWidth;
      const sy = rect.height / img.naturalHeight;
      box.style.display = "block";
      box.style.left = (selection.x * sx) + "px";
      box.style.top = (selection.y * sy) + "px";
      box.style.width = (selection.width * sx) + "px";
      box.style.height = (selection.height * sy) + "px";
    }

    function onPointerDown(ev) {
      if (!$("crop").naturalWidth) return;
      ev.preventDefault();
      const p = clientToNatural(ev);
      drag = { x0: p.x, y0: p.y };
      selection = { x: Math.floor(p.x), y: Math.floor(p.y), width: 1, height: 1 };
      paintSelection();
    }
    function onPointerMove(ev) {
      if (!drag) return;
      ev.preventDefault();
      const p = clientToNatural(ev);
      const x0 = Math.min(drag.x0, p.x);
      const y0 = Math.min(drag.y0, p.y);
      const x1 = Math.max(drag.x0, p.x);
      const y1 = Math.max(drag.y0, p.y);
      selection = {
        x: Math.floor(x0),
        y: Math.floor(y0),
        width: Math.max(1, Math.ceil(x1 - x0)),
        height: Math.max(1, Math.ceil(y1 - y0)),
      };
      paintSelection();
    }
    function onPointerUp(ev) {
      if (!drag) return;
      onPointerMove(ev);
      drag = null;
      if (selection) {
        setGlyphMsg(
          "Selection " + selection.width + "×" + selection.height +
          " @(" + selection.x + "," + selection.y + ") — pick a symbol and Save glyph."
        );
      }
    }

    const wrap = $("crop-wrap");
    wrap.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
    $("btn-clear-sel").addEventListener("click", clearSelection);

    $("btn-save-glyph").addEventListener("click", async () => {
      const symbol = $("glyph-symbol").value;
      const body = {};
      if (symbol) body.symbol = symbol;
      if (selection) {
        body.x = selection.x;
        body.y = selection.y;
        body.width = selection.width;
        body.height = selection.height;
      }
      setGlyphMsg("Saving…");
      try {
        const r = await fetch("/api/debug/glyphs/save", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        const d = await r.json().catch(() => ({}));
        if (!r.ok) {
          const detail = d.detail || ("HTTP " + r.status);
          setGlyphMsg(typeof detail === "string" ? detail : JSON.stringify(detail), "err");
          return;
        }
        setGlyphMsg(
          "Saved " + d.filename + " (" + d.width + "×" + d.height + ") → " + d.path,
          "ok"
        );
      } catch (e) {
        setGlyphMsg(String(e), "err");
      }
    });

    async function refreshMeta() {
      try {
        const r = await fetch("/api/status");
        const d = await r.json();
        const lap = d.lap || {};
        const errEl = $("last-error");
        const err = lap.last_error || d.last_error || "";
        if (err) {
          errEl.textContent = "last_error: " + err;
          errEl.classList.remove("empty");
        } else {
          errEl.textContent = "";
          errEl.classList.add("empty");
        }
        $("backend").textContent = d.backend || "—";
        $("size").textContent =
          (d.width && d.height) ? (d.width + "×" + d.height) : "—";
        $("displayed").textContent = lap.displayed_time || "—";
        $("reader").textContent =
          lap.enabled === false ? "off" : (lap.reader || "—");
        $("session").textContent =
          d.session_id || (d.session && d.session.session_id) || "(none)";
      } catch (e) {
        const errEl = $("last-error");
        errEl.textContent = "status unreachable: " + e;
        errEl.classList.remove("empty");
      }
      try {
        const r = await fetch("/api/debug/info");
        const d = await r.json();
        const roi = d.roi || {};
        if (roi.x != null) {
          $("roi").textContent =
            roi.x + "," + roi.y + " " + roi.width + "×" + roi.height;
        } else {
          $("roi").textContent = "(missing)";
        }
        if (d.glyphs_dir) $("glyphs-dir").textContent = d.glyphs_dir;
      } catch (e) { /* ignore */ }
    }

    function refreshImages() {
      // Skip bust while dragging so selection coords stay aligned.
      if (drag) return;
      bust($("overlay"));
      bust($("crop"));
    }

    $("crop").addEventListener("load", paintSelection);

    refreshMeta();
    setInterval(refreshMeta, 2000);
    setInterval(refreshImages, 1500);
  </script>
</body>
</html>
"""
