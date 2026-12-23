"""Race results Grid / Size / Finish matching, places, and caption helpers."""

from __future__ import annotations

REVIEW_RACE_RESULTS_RULES_JS = r"""
(function () {
  const GRID_FRONT_MAX = 4;
  const GRID_BACK_COUNT = 4;
  const SIZE_SHORT_MAX = 8;
  const SIZE_FULL = 16;
  const PODIUM_MAX = 3;
  const DEFAULT_BAR_SIZE = 16;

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
    return parseIntField(session && session.finish_position, 0, cap);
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

  window.REVIEW_RACE_RESULTS = {
    GRID_FRONT_MAX,
    GRID_BACK_COUNT,
    SIZE_SHORT_MAX,
    SIZE_FULL,
    PODIUM_MAX,
    DEFAULT_BAR_SIZE,
    parseGridSize,
    parseGrid,
    parseFinish,
    gridBand,
    matchesRaceFilters,
    raceSessionsFromPayload,
    placesDelta,
    formatPlaces,
    placesClass,
    matchSummary,
    gridText,
    sizeText,
    finishText,
  };
})();
""".strip()
