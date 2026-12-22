"""Phone race-result controls: opposition slider and grid/finish steppers.

Markup and CSS are spliced into the status page. Browser helpers format the
same short line as ``format_race_result_line`` for history and dossier.
"""

from __future__ import annotations

RACE_RESULT_CSS = """
    .race-fields {
      margin-top: 0.85rem;
      padding-top: 0.75rem;
      border-top: 1px solid var(--line);
    }
    .race-fields.is-hidden { display: none !important; }
    .opposition-readout {
      font-size: 1.05rem;
      font-weight: 600;
      margin: 0.15rem 0 0.35rem;
      min-height: 1.3em;
    }
    .opposition-row {
      display: flex;
      align-items: center;
      gap: 0.5rem;
    }
    .opposition-row input[type="range"] {
      flex: 1;
      min-width: 0;
      width: auto;
      height: 2.75rem;
      padding: 0;
      accent-color: var(--accent);
      background: transparent;
      border: 0;
    }
    .stepper {
      display: flex;
      align-items: stretch;
      gap: 0.4rem;
    }
    .stepper-btn {
      flex: 0 0 3rem;
      width: 3rem;
      min-height: 3rem;
      padding: 0;
      background: #2a3542;
      color: var(--text);
      font-size: 1.45rem;
      line-height: 1;
    }
    .stepper-value {
      flex: 1;
      min-height: 3rem;
      background: var(--input);
      color: var(--text);
      border: 1px solid var(--line);
      font-variant-numeric: tabular-nums;
      font-size: 1.15rem;
    }
    .stepper-btn:focus-visible,
    .stepper-value:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }
    .grid-picker-cells {
      display: grid;
      grid-template-columns: repeat(6, minmax(0, 1fr));
      gap: 0.35rem;
      margin: 0.65rem 0;
      max-height: calc(100vh - 12rem);
      overflow-y: auto;
      -webkit-overflow-scrolling: touch;
    }
    .grid-picker-cells button {
      min-height: 3rem;
      padding: 0;
      background: #2a3542;
      color: var(--text);
      font-variant-numeric: tabular-nums;
    }
    .grid-picker-cells button.is-selected {
      background: var(--accent);
      color: #061018;
    }
    .race-result-line {
      color: var(--muted);
      font-size: 0.82rem;
      margin-top: 0.25rem;
    }
    .dossier-race-result {
      color: var(--muted);
      font-size: 0.88rem;
      margin: -0.45rem 0 0.85rem;
    }
"""

RACE_FIELDS_HTML = """
    <div class="race-fields is-hidden" id="race-fields">
      <label for="opposition-slider">Opposition</label>
      <div class="opposition-readout" id="opposition-label">Very Easy</div>
      <div class="opposition-row">
        <input type="range" id="opposition-slider" min="0" max="6" step="1"
               value="0" aria-valuetext="Very Easy" />
      </div>
      <label for="grid-position">Starting grid</label>
      <div class="stepper" id="grid-stepper">
        <button type="button" class="stepper-btn" id="grid-minus"
                aria-label="Decrease starting grid">−</button>
        <button type="button" class="stepper-value" id="grid-position"
                aria-label="Starting grid, tap to pick">1</button>
        <button type="button" class="stepper-btn" id="grid-plus"
                aria-label="Increase starting grid">+</button>
      </div>
      <label for="grid-size">Grid size</label>
      <div class="stepper" id="grid-size-stepper">
        <button type="button" class="stepper-btn" id="grid-size-minus"
                aria-label="Decrease grid size">−</button>
        <button type="button" class="stepper-value" id="grid-size"
                aria-label="Grid size, tap to pick">16</button>
        <button type="button" class="stepper-btn" id="grid-size-plus"
                aria-label="Increase grid size">+</button>
      </div>
    </div>
"""

RACE_END_HTML = """
      <div class="race-fields is-hidden" id="race-end-fields">
        <label for="finish-position">Finishing position</label>
        <p class="dialog-hint" id="finish-grid-caption"></p>
        <div class="stepper" id="finish-stepper">
          <button type="button" class="stepper-btn" id="finish-minus"
                  aria-label="Decrease finishing position">−</button>
          <button type="button" class="stepper-value" id="finish-position"
                  aria-label="Finishing position, tap to pick">0 (DNF)</button>
          <button type="button" class="stepper-btn" id="finish-plus"
                  aria-label="Increase finishing position">+</button>
        </div>
      </div>
"""

RACE_PICKER_HTML = """
  <div id="grid-picker" class="dialog-backdrop is-hidden" role="dialog"
       aria-modal="true" aria-labelledby="grid-picker-title">
    <div class="dialog">
      <div class="dialog-title" id="grid-picker-title">Starting grid</div>
      <div class="grid-picker-cells" id="grid-picker-cells"></div>
      <div class="actions">
        <button type="button" class="btn-start" id="grid-picker-done">Done</button>
      </div>
    </div>
  </div>
"""

RACE_RESULT_JS = r"""
    const OPPOSITION_LEVELS = [
      ["ve", "Very Easy"],
      ["e", "Easy"],
      ["m", "Medium"],
      ["h", "Hard"],
      ["vh", "Very Hard"],
      ["a", "Alien"],
      ["hu", "Human"],
    ];
    const GRID_MIN = 1;
    const GRID_MAX = 16;
    const FINISH_MIN = 0;
    const GRID_SIZE_MIN = 1;
    const GRID_SIZE_MAX = 16;
    const DEFAULT_OPPOSITION = "ve";
    const DEFAULT_GRID = 1;
    const DEFAULT_GRID_SIZE = 16;
    const DEFAULT_FINISH = 0;
    let currentSessionType = null;
    let oppositionCode = DEFAULT_OPPOSITION;
    let gridValue = DEFAULT_GRID;
    let gridSizeValue = DEFAULT_GRID_SIZE;
    let finishValue = DEFAULT_FINISH;
    let pickerKind = null;
    let raceFieldsTouched = false;

    function positionCap() {
      return gridSizeValue;
    }

    function clampPlacesToCap() {
      const cap = positionCap();
      if (gridValue > cap) gridValue = cap;
      if (finishValue !== 0 && finishValue > cap) {
        finishValue = cap;
      }
    }

    function parseRaceInt(raw, minimum, maximum) {
      const text = String(raw || "").trim();
      if (!/^[0-9]+$/.test(text)) return null;
      const number = Number(text);
      if (number < minimum || number > maximum) return null;
      return number;
    }

    function oppositionLabel(code) {
      const hit = OPPOSITION_LEVELS.find((row) => row[0] === code);
      return hit ? hit[1] : "";
    }

    function raceFieldsActive() {
      if (currentId) return currentSessionType === "r";
      return selectedSessionType() === "r";
    }

    function formatRaceResultLine(session) {
      const s = session || {};
      if (s.session_type !== "r") return "";
      const parts = [];
      const label = oppositionLabel(String(s.opposition || "").trim().toLowerCase());
      if (label) parts.push("Opposition: " + label);
      const grid = String(s.grid_position || "").trim();
      const finish = String(s.finish_position || "").trim();
      const size = String(s.grid_size || "").trim();
      const sizeOk = /^[0-9]+$/.test(size) && Number(size) >= GRID_SIZE_MIN && Number(size) <= GRID_SIZE_MAX;
      const cap = sizeOk ? Number(size) : GRID_MAX;
      const gridOk = /^[0-9]+$/.test(grid) && Number(grid) >= GRID_MIN && Number(grid) <= cap;
      const finishOk = /^[0-9]+$/.test(finish) && (Number(finish) === 0 || (Number(finish) >= 1 && Number(finish) <= cap));
      const gridTxt = gridOk ? ("P" + grid + (sizeOk ? "/" + size : "")) : "";
      if (gridOk && finishOk) {
        parts.push(gridTxt + " → " + (Number(finish) === 0 ? "DNF" : "P" + finish));
      } else if (gridOk) {
        parts.push(gridTxt);
      } else if (finishOk) {
        parts.push(Number(finish) === 0 ? "DNF" : "P" + finish);
      }
      return parts.join(" · ");
    }

    function renderRaceResultHtml(session) {
      const line = formatRaceResultLine(session);
      if (!line) return "";
      return "<div class=\"race-result-line\">" + escapeHtml(line) + "</div>";
    }

    function paintOpposition() {
      const slider = $("opposition-slider");
      const label = $("opposition-label");
      if (!oppositionLabel(oppositionCode)) oppositionCode = DEFAULT_OPPOSITION;
      const idx = OPPOSITION_LEVELS.findIndex((row) => row[0] === oppositionCode);
      slider.value = String(idx < 0 ? 0 : idx);
      const text = oppositionLabel(oppositionCode);
      label.textContent = text;
      slider.setAttribute("aria-valuetext", text);
    }

    function paintGrid() {
      $("grid-position").textContent = String(gridValue);
    }

    function paintGridSize() {
      $("grid-size").textContent = String(gridSizeValue);
    }

    function paintFinish() {
      $("finish-position").textContent = finishValue === 0 ? "0 (DNF)" : String(finishValue);
    }

    function markRaceFieldsTouched() {
      raceFieldsTouched = true;
    }

    function setOppositionFromSlider() {
      const idx = Number($("opposition-slider").value);
      oppositionCode = (OPPOSITION_LEVELS[idx] || OPPOSITION_LEVELS[0])[0];
      markRaceFieldsTouched();
      paintOpposition();
    }

    function nudgeGrid(delta) {
      const next = gridValue + delta;
      gridValue = Math.max(GRID_MIN, Math.min(positionCap(), next));
      markRaceFieldsTouched();
      paintGrid();
    }

    function nudgeGridSize(delta) {
      const next = gridSizeValue + delta;
      gridSizeValue = Math.max(GRID_SIZE_MIN, Math.min(GRID_SIZE_MAX, next));
      clampPlacesToCap();
      markRaceFieldsTouched();
      paintGridSize();
      paintGrid();
      paintFinish();
    }

    function nudgeFinish(delta) {
      const next = finishValue + delta;
      finishValue = Math.max(FINISH_MIN, Math.min(positionCap(), next));
      paintFinish();
    }

    function applyRaceDefaultsFromSession(session) {
      const s = session || {};
      const code = String(s.opposition || "").trim().toLowerCase();
      oppositionCode = oppositionLabel(code) ? code : DEFAULT_OPPOSITION;
      const size = parseRaceInt(s.grid_size, GRID_SIZE_MIN, GRID_SIZE_MAX);
      gridSizeValue = size == null ? DEFAULT_GRID_SIZE : size;
      const grid = parseRaceInt(s.grid_position, GRID_MIN, positionCap());
      gridValue = grid == null ? DEFAULT_GRID : grid;
      clampPlacesToCap();
      paintOpposition();
      paintGrid();
      paintGridSize();
    }

    function fillRaceFieldsFromSession(session) {
      applyRaceDefaultsFromSession(session);
    }

    function prefillRaceFromLastSession(sessions) {
      // Same newest-first history as track/car: GET /api/sessions, sessions[0].
      // Track/car skip filled inputs; race fields always have a value, so skip
      // after the operator has edited them (history also polls every 10s).
      if (!sessions || !sessions.length || raceFieldsTouched) return;
      applyRaceDefaultsFromSession(sessions[0]);
    }

    function resetRaceFields() {
      raceFieldsTouched = false;
      applyRaceDefaultsFromSession({});
      finishValue = DEFAULT_FINISH;
      paintFinish();
    }

    function syncRaceFieldsVisibility() {
      const show = raceFieldsActive();
      $("race-fields").classList.toggle("is-hidden", !show);
    }

    function raceStartPayload() {
      if (!raceFieldsActive()) return {};
      return {
        opposition: oppositionCode,
        grid_position: gridValue,
        grid_size: gridSizeValue,
      };
    }

    function raceEndPayload() {
      if (currentSessionType !== "r") return {};
      return {
        opposition: oppositionCode,
        grid_position: gridValue,
        grid_size: gridSizeValue,
        finish_position: finishValue,
      };
    }

    function prepareRaceEndFields() {
      const show = currentSessionType === "r";
      $("race-end-fields").classList.toggle("is-hidden", !show);
      if (!show) return;
      finishValue = DEFAULT_FINISH;
      paintFinish();
      $("finish-grid-caption").textContent =
        "Starting grid: P" + gridValue + "/" + gridSizeValue;
    }

    function openGridPicker(kind) {
      pickerKind = kind;
      const isFinish = kind === "finish";
      const isSize = kind === "size";
      const isDriven = kind === "driven";
      $("grid-picker-title").textContent = isDriven
        ? "Driven laps"
        : (isFinish
          ? "Finishing position"
          : (isSize ? "Grid size" : "Starting grid"));
      const min = isDriven ? 0 : (isFinish ? FINISH_MIN : (isSize ? GRID_SIZE_MIN : GRID_MIN));
      const max = isDriven
        ? DRIVEN_LAPS_MAX
        : (isSize ? GRID_SIZE_MAX : positionCap());
      const selected = isDriven
        ? drivenLapsValue
        : (isFinish ? finishValue : (isSize ? gridSizeValue : gridValue));
      const cells = $("grid-picker-cells");
      cells.innerHTML = "";
      for (let n = min; n <= max; n++) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = isFinish && n === 0 ? "0 DNF" : String(n);
        btn.setAttribute("data-pick", String(n));
        if (selected === n) btn.classList.add("is-selected");
        cells.appendChild(btn);
      }
      $("grid-picker").classList.remove("is-hidden");
      cells.scrollTop = 0;
    }

    function closeGridPicker() {
      pickerKind = null;
      $("grid-picker").classList.add("is-hidden");
    }

    function applyPickerValue(value) {
      if (pickerKind === "finish") {
        finishValue = value;
        paintFinish();
      } else if (pickerKind === "grid") {
        gridValue = value;
        markRaceFieldsTouched();
        paintGrid();
      } else if (pickerKind === "size") {
        gridSizeValue = value;
        clampPlacesToCap();
        markRaceFieldsTouched();
        paintGridSize();
        paintGrid();
        paintFinish();
      } else if (pickerKind === "driven") {
        setDrivenLaps(value);
      }
      closeGridPicker();
    }

    function onRaceSessionRendered(session, sessionChanged) {
      currentSessionType = session ? (session.session_type || null) : null;
      if (!session) {
        syncRaceFieldsVisibility();
        return;
      }
      if (sessionChanged) fillRaceFieldsFromSession(session);
      syncRaceFieldsVisibility();
    }

    $("opposition-slider").addEventListener("input", setOppositionFromSlider);
    $("grid-minus").addEventListener("click", () => nudgeGrid(-1));
    $("grid-plus").addEventListener("click", () => nudgeGrid(1));
    $("grid-position").addEventListener("click", () => openGridPicker("grid"));
    $("grid-size-minus").addEventListener("click", () => nudgeGridSize(-1));
    $("grid-size-plus").addEventListener("click", () => nudgeGridSize(1));
    $("grid-size").addEventListener("click", () => openGridPicker("size"));
    $("finish-minus").addEventListener("click", () => nudgeFinish(-1));
    $("finish-plus").addEventListener("click", () => nudgeFinish(1));
    $("finish-position").addEventListener("click", () => openGridPicker("finish"));
    $("grid-picker-cells").addEventListener("click", (ev) => {
      const btn = ev.target.closest("button[data-pick]");
      if (!btn) return;
      applyPickerValue(Number(btn.getAttribute("data-pick")));
    });
    $("grid-picker-done").addEventListener("click", closeGridPicker);
    $("grid-picker").addEventListener("click", (ev) => {
      if (ev.target === $("grid-picker")) closeGridPicker();
    });
    sessionTypeInputs().forEach((el) => {
      el.addEventListener("change", syncRaceFieldsVisibility);
    });
    paintOpposition();
    paintGrid();
    paintGridSize();
    paintFinish();
    syncRaceFieldsVisibility();
"""
