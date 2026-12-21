"""CSV session + lap stores.

SQLite is intentionally deferred. Stable columns here so later migration
stays boring. Capture no longer owns session lifecycle; the phone API does.
Ending a session may snapshot current capture stats into the row.
"""

from __future__ import annotations

import csv
import logging
import threading
import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ac_telemetry.capture import CaptureStats
from ac_telemetry.store.laps import (
    LAP_FIELDS,
    SESSION_TYPE_PRACTICE,
    SESSION_TYPE_RACE,
    SESSION_TYPE_TECHNIQUE,
    LapStore,
    normalize_session_type,
)

logger = logging.getLogger(__name__)

__all__ = [
    "LAP_FIELDS",
    "LapStore",
    "SESSION_FIELDS",
    "SESSION_TYPE_PRACTICE",
    "SESSION_TYPE_RACE",
    "SESSION_TYPE_TECHNIQUE",
    "SessionConflict",
    "SessionNotFound",
    "SessionStore",
    "distinct_recent_values",
    "format_race_result_line",
    "normalize_finish_position",
    "normalize_grid_position",
    "normalize_grid_size",
    "normalize_opposition",
    "normalize_session_type",
    "race_result_fields",
]

SESSION_FIELDS = [
    "session_id",
    "started_at",
    "ended_at",
    "track",
    "car",
    "notes",
    "session_type",
    "opposition",
    "grid_size",
    "grid_position",
    "finish_position",
    "backend",
    "profile",
    "device",
    "width",
    "height",
    "target_fps",
    "frames",
    "errors",
    "avg_fps",
    "status",
]


# Named AI / human opposition levels. CSV stores the stable code, not the label.
OPPOSITION_LEVELS: tuple[tuple[str, str], ...] = (
    ("ve", "Very Easy"),
    ("e", "Easy"),
    ("m", "Medium"),
    ("h", "Hard"),
    ("vh", "Very Hard"),
    ("a", "Alien"),
    ("hu", "Human"),
)
OPPOSITION_CODES = tuple(code for code, _label in OPPOSITION_LEVELS)
OPPOSITION_LABELS = dict(OPPOSITION_LEVELS)
GRID_POSITION_MIN = 1
GRID_POSITION_MAX = 24
GRID_SIZE_MIN = 1
GRID_SIZE_MAX = 30
FINISH_POSITION_MIN = 0
FINISH_POSITION_MAX = 24


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _blank_to_none(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


def normalize_opposition(value: Any) -> str:
    """Return a stable opposition code, or ``""`` when blank.

    Raises ``ValueError`` when a non-blank value is not one of the codes.
    """
    raw = _blank_to_none(value)
    if raw is None:
        return ""
    code = str(raw).strip().lower()
    if code not in OPPOSITION_LABELS:
        allowed = ", ".join(OPPOSITION_CODES)
        raise ValueError(f"opposition must be one of: {allowed}")
    return code


def _normalize_bounded_int(
    value: Any,
    *,
    field: str,
    minimum: int,
    maximum: int,
) -> str:
    raw = _blank_to_none(value)
    if raw is None:
        return ""
    if isinstance(raw, bool):
        raise ValueError(f"{field} must be an integer from {minimum} to {maximum}")
    try:
        if isinstance(raw, int):
            number = raw
        else:
            text = str(raw).strip()
            if text.startswith("+"):
                text = text[1:]
            number = int(text, 10)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"{field} must be an integer from {minimum} to {maximum}"
        ) from exc
    if number < minimum or number > maximum:
        raise ValueError(f"{field} must be an integer from {minimum} to {maximum}")
    return str(number)


def normalize_grid_size(value: Any) -> str:
    """Return grid size ``1``–``30``, or ``""`` when blank."""
    return _normalize_bounded_int(
        value,
        field="grid_size",
        minimum=GRID_SIZE_MIN,
        maximum=GRID_SIZE_MAX,
    )


def normalize_grid_position(value: Any) -> str:
    """Return starting grid ``1``–``24``, or ``""`` when blank."""
    return _normalize_bounded_int(
        value,
        field="grid_position",
        minimum=GRID_POSITION_MIN,
        maximum=GRID_POSITION_MAX,
    )


def assert_positions_fit_grid_size(
    grid_size: Any,
    *,
    grid_position: Any = "",
    finish_position: Any = "",
) -> None:
    """When grid size is set, starting grid and a non-DNF finish cannot exceed it."""
    size = normalize_grid_size(grid_size)
    if not size:
        return
    limit = int(size)
    grid = str(grid_position or "").strip()
    if grid and int(grid) > limit:
        raise ValueError("grid_position cannot exceed grid_size")
    finish = str(finish_position or "").strip()
    if finish and finish != "0" and int(finish) > limit:
        raise ValueError("finish_position cannot exceed grid_size")


def normalize_finish_position(value: Any) -> str:
    """Return finishing position ``0``–``24`` (``0`` = DNF), or ``""`` when blank."""
    return _normalize_bounded_int(
        value,
        field="finish_position",
        minimum=FINISH_POSITION_MIN,
        maximum=FINISH_POSITION_MAX,
    )


def race_result_fields(
    session_type: str,
    *,
    opposition: Any = "",
    grid_size: Any = "",
    grid_position: Any = "",
    finish_position: Any = "",
) -> dict[str, str]:
    """Validate race-result values, then blank them unless the session is a race."""
    opp = normalize_opposition(opposition)
    size = normalize_grid_size(grid_size)
    grid = normalize_grid_position(grid_position)
    finish = normalize_finish_position(finish_position)
    assert_positions_fit_grid_size(
        size, grid_position=grid, finish_position=finish
    )
    if session_type != SESSION_TYPE_RACE:
        return {
            "opposition": "",
            "grid_size": "",
            "grid_position": "",
            "finish_position": "",
        }
    return {
        "opposition": opp,
        "grid_size": size,
        "grid_position": grid,
        "finish_position": finish,
    }


def format_race_result_line(
    session_type: Any,
    *,
    opposition: Any = "",
    grid_size: Any = "",
    grid_position: Any = "",
    finish_position: Any = "",
) -> str:
    """Short display line such as ``Opposition: Hard · P4/20 → P2``.

    Blank parts are omitted. Grid size is shown with the starting grid as
    ``P4/20``. Finish ``0`` is shown as DNF. Non-race sessions return an
    empty string.
    """
    if str(session_type or "").strip().lower() not in (SESSION_TYPE_RACE, "race"):
        return ""
    parts: list[str] = []
    code = str(opposition or "").strip().lower()
    label = OPPOSITION_LABELS.get(code)
    if label:
        parts.append(f"Opposition: {label}")
    grid = str(grid_position or "").strip()
    size = str(grid_size or "").strip()
    grid_text = f"P{grid}/{size}" if grid and size else (f"P{grid}" if grid else "")
    finish = str(finish_position or "").strip()
    finish_text = "DNF" if finish == "0" else (f"P{finish}" if finish else "")
    if grid_text and finish_text:
        parts.append(f"{grid_text} → {finish_text}")
    elif grid_text:
        parts.append(grid_text)
    elif finish_text:
        parts.append(finish_text)
    return " · ".join(parts)


def _empty_row(**overrides: Any) -> dict[str, Any]:
    row = {k: "" for k in SESSION_FIELDS}
    row.update(overrides)
    return row


def distinct_recent_values(
    sessions: Sequence[Mapping[str, Any]],
    field: str,
) -> list[str]:
    """Distinct non-blank values for ``field`` from folded sessions.

    ``sessions`` must be newest-first (as ``SessionStore.list_sessions`` returns).
    Blank/whitespace-only values are ignored. Case-insensitive duplicates keep
    the most common spelling; ties keep the most recently used spelling.
    Results are ordered by most recent use first.
    """
    groups: dict[str, dict[str, Any]] = {}
    next_order = 0
    next_spell = 0
    for row in sessions:
        raw = str(row.get(field) or "").strip()
        if not raw:
            continue
        key = raw.casefold()
        group = groups.get(key)
        if group is None:
            group = {
                "order": next_order,
                "counts": Counter(),
                "spell_order": {},
            }
            groups[key] = group
            next_order += 1
        counts: Counter[str] = group["counts"]
        counts[raw] += 1
        spell_order: dict[str, int] = group["spell_order"]
        if raw not in spell_order:
            spell_order[raw] = next_spell
            next_spell += 1

    out: list[str] = []
    for group in sorted(groups.values(), key=lambda g: int(g["order"])):
        counts = group["counts"]
        max_n = max(counts.values())
        tied = [spelling for spelling, n in counts.items() if n == max_n]
        tied.sort(key=lambda spelling: int(group["spell_order"][spelling]))
        out.append(tied[0])
    return out


class SessionStore:
    """Append-only sessions.csv under data_dir; last row per id wins."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.path = data_dir / "sessions.csv"
        self._lock = threading.Lock()
        self._open: dict[str, dict] = {}

    def ensure(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            with self.path.open("w", newline="", encoding="utf-8") as fh:
                csv.DictWriter(fh, fieldnames=SESSION_FIELDS).writeheader()
            return
        self._migrate_header_if_needed()

    def _migrate_header_if_needed(self) -> None:
        """Rewrite CSV if Slice 0 columns lack track/car/notes."""
        with self.path.open(encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None:
                return
            if list(reader.fieldnames) == SESSION_FIELDS:
                return
            rows = list(reader)
        logger.info(
            "Migrating sessions.csv header %s → Slice 1 columns",
            reader.fieldnames,
        )
        with self.path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=SESSION_FIELDS)
            writer.writeheader()
            for raw in rows:
                writer.writerow({k: raw.get(k, "") for k in SESSION_FIELDS})

    def current_session(self) -> dict | None:
        with self._lock:
            if not self._open:
                return None
            # At most one open session in Slice 1 (single-driver Pi).
            return dict(next(iter(self._open.values())))

    def start_session(
        self,
        *,
        track: str = "",
        car: str = "",
        notes: str = "",
        race: bool | None = None,
        session_type: str = "",
        opposition: Any = "",
        grid_size: Any = "",
        grid_position: Any = "",
        stats: CaptureStats | None = None,
    ) -> dict:
        """Create a running session from phone/API metadata."""
        self.ensure()
        with self._lock:
            if self._open:
                open_id = next(iter(self._open))
                raise SessionConflict(
                    f"Session {open_id} is already running; end it first"
                )
            session_id = uuid.uuid4().hex[:12]
            kind = normalize_session_type(session_type, race=race)
            # Finish is unknown at start; opposition, grid size, and grid are stored.
            race_meta = race_result_fields(
                kind,
                opposition=opposition,
                grid_size=grid_size,
                grid_position=grid_position,
                finish_position="",
            )
            row = _empty_row(
                session_id=session_id,
                started_at=_utc_now_iso(),
                track=(track or "").strip(),
                car=(car or "").strip(),
                notes=(notes or "").strip(),
                session_type=kind,
                opposition=race_meta["opposition"],
                grid_size=race_meta["grid_size"],
                grid_position=race_meta["grid_position"],
                finish_position="",
                status="running",
            )
            if stats is not None:
                self._apply_capture_snapshot(row, stats, ending=False)
            self._open[session_id] = row
            self._append(row)
        logger.info(
            "Session started id=%s track=%r car=%r",
            session_id,
            row["track"],
            row["car"],
        )
        return dict(row)

    def update_session(
        self,
        session_id: str,
        *,
        track: str | None = None,
        car: str | None = None,
        notes: str | None = None,
        opposition: Any = None,
        grid_size: Any = None,
        grid_position: Any = None,
    ) -> dict:
        """Update metadata on a running session and append a CSV row (last wins).

        Track / car / notes / opposition / grid size / grid may change. Finish
        is stored only on end. Omitted kwargs (``None``) leave the existing
        value alone.
        """
        if (
            track is None
            and car is None
            and notes is None
            and opposition is None
            and grid_size is None
            and grid_position is None
        ):
            row = self.get_session(session_id)
            if row is None:
                raise SessionNotFound(f"Unknown session: {session_id}")
            return row
        self.ensure()
        with self._lock:
            row = self._open.get(session_id)
            if row is None:
                raise SessionNotFound(f"No running session: {session_id}")
            # Validate before mutating so a 422 cannot leave a half-updated row.
            self._validate_race_inputs(
                opposition=opposition,
                grid_size=grid_size,
                grid_position=grid_position,
                finish_position=None,
                allow_finish=False,
            )
            self._assert_row_fits_grid_size(
                row,
                grid_size=grid_size,
                grid_position=grid_position,
                finish_position=None,
                allow_finish=False,
            )
            self._apply_metadata(row, track=track, car=car, notes=notes)
            self._apply_race_metadata(
                row,
                opposition=opposition,
                grid_size=grid_size,
                grid_position=grid_position,
                finish_position=None,
                allow_finish=False,
            )
            self._append(row)
        logger.info(
            "Session updated id=%s track=%r car=%r",
            session_id,
            row["track"],
            row["car"],
        )
        return dict(row)

    def end_session(
        self,
        session_id: str,
        *,
        track: str | None = None,
        car: str | None = None,
        notes: str | None = None,
        opposition: Any = None,
        grid_size: Any = None,
        grid_position: Any = None,
        finish_position: Any = None,
        stats: CaptureStats | None = None,
    ) -> dict:
        """Mark a session stopped and append the final CSV row.

        Optional ``track`` / ``car`` / ``notes`` / race fields flush phone edits
        made after start onto the stopped row (last-row-wins).
        """
        self.ensure()
        with self._lock:
            row = self._open.get(session_id)
            recovered = False
            if row is None:
                # Recover from process restart: load last known row from CSV.
                row = self._lookup_unlocked(session_id)
                if row is None:
                    raise SessionNotFound(f"Unknown session: {session_id}")
                if row.get("status") == "stopped" and row.get("ended_at"):
                    raise SessionConflict(f"Session {session_id} already ended")
                row = dict(row)
                recovered = True
            # Validate before pop so a bad finish/grid cannot drop the live session.
            self._validate_race_inputs(
                opposition=opposition,
                grid_size=grid_size,
                grid_position=grid_position,
                finish_position=finish_position,
                allow_finish=True,
            )
            self._assert_row_fits_grid_size(
                row,
                grid_size=grid_size,
                grid_position=grid_position,
                finish_position=finish_position,
                allow_finish=True,
            )
            if not recovered:
                self._open.pop(session_id, None)
            self._apply_metadata(row, track=track, car=car, notes=notes)
            self._apply_race_metadata(
                row,
                opposition=opposition,
                grid_size=grid_size,
                grid_position=grid_position,
                finish_position=finish_position,
                allow_finish=True,
            )
            row["ended_at"] = _utc_now_iso()
            row["status"] = "stopped"
            if stats is not None:
                self._apply_capture_snapshot(row, stats, ending=True)
            self._append(row)
        logger.info("Session stopped id=%s", session_id)
        return dict(row)

    def end_current(
        self,
        *,
        track: str | None = None,
        car: str | None = None,
        notes: str | None = None,
        opposition: Any = None,
        grid_size: Any = None,
        grid_position: Any = None,
        finish_position: Any = None,
        stats: CaptureStats | None = None,
    ) -> dict:
        current = self.current_session()
        if current is None:
            raise SessionNotFound("No running session")
        return self.end_session(
            current["session_id"],
            track=track,
            car=car,
            notes=notes,
            opposition=opposition,
            grid_size=grid_size,
            grid_position=grid_position,
            finish_position=finish_position,
            stats=stats,
        )

    @staticmethod
    def _apply_metadata(
        row: dict,
        *,
        track: str | None,
        car: str | None,
        notes: str | None,
    ) -> None:
        if track is not None:
            row["track"] = track.strip()
        if car is not None:
            row["car"] = car.strip()
        if notes is not None:
            row["notes"] = notes.strip()

    @staticmethod
    def _validate_race_inputs(
        *,
        opposition: Any,
        grid_size: Any,
        grid_position: Any,
        finish_position: Any,
        allow_finish: bool,
    ) -> None:
        if opposition is not None:
            normalize_opposition(opposition)
        if grid_size is not None:
            normalize_grid_size(grid_size)
        if grid_position is not None:
            normalize_grid_position(grid_position)
        if allow_finish and finish_position is not None:
            normalize_finish_position(finish_position)

    @staticmethod
    def _assert_row_fits_grid_size(
        row: dict,
        *,
        grid_size: Any,
        grid_position: Any,
        finish_position: Any,
        allow_finish: bool,
    ) -> None:
        if str(row.get("session_type") or "") != SESSION_TYPE_RACE:
            return
        size = (
            normalize_grid_size(grid_size)
            if grid_size is not None
            else str(row.get("grid_size") or "")
        )
        grid = (
            normalize_grid_position(grid_position)
            if grid_position is not None
            else str(row.get("grid_position") or "")
        )
        if allow_finish:
            finish = (
                normalize_finish_position(finish_position)
                if finish_position is not None
                else str(row.get("finish_position") or "")
            )
        else:
            finish = ""
        assert_positions_fit_grid_size(
            size, grid_position=grid, finish_position=finish
        )

    @staticmethod
    def _apply_race_metadata(
        row: dict,
        *,
        opposition: Any,
        grid_size: Any,
        grid_position: Any,
        finish_position: Any,
        allow_finish: bool,
    ) -> None:
        kind = str(row.get("session_type") or "")
        if kind != SESSION_TYPE_RACE:
            row["opposition"] = ""
            row["grid_size"] = ""
            row["grid_position"] = ""
            row["finish_position"] = ""
            # Still reject out-of-range values so bad clients fail loudly.
            if opposition is not None:
                normalize_opposition(opposition)
            if grid_size is not None:
                normalize_grid_size(grid_size)
            if grid_position is not None:
                normalize_grid_position(grid_position)
            if allow_finish and finish_position is not None:
                normalize_finish_position(finish_position)
            return
        if opposition is not None:
            row["opposition"] = normalize_opposition(opposition)
        if grid_size is not None:
            row["grid_size"] = normalize_grid_size(grid_size)
        if grid_position is not None:
            row["grid_position"] = normalize_grid_position(grid_position)
        if allow_finish and finish_position is not None:
            row["finish_position"] = normalize_finish_position(finish_position)
        elif not allow_finish:
            row["finish_position"] = row.get("finish_position") or ""

    @staticmethod
    def _apply_capture_snapshot(
        row: dict, stats: CaptureStats, *, ending: bool
    ) -> None:
        row["backend"] = stats.backend
        row["profile"] = stats.profile
        row["device"] = stats.device
        row["width"] = stats.width
        row["height"] = stats.height
        row["target_fps"] = stats.target_fps
        if ending:
            row["frames"] = stats.frames
            row["errors"] = stats.errors
            row["avg_fps"] = round(stats.measured_fps, 2)

    def _append(self, row: dict) -> None:
        with self.path.open("a", newline="", encoding="utf-8") as fh:
            csv.DictWriter(fh, fieldnames=SESSION_FIELDS).writerow(
                {k: row.get(k, "") for k in SESSION_FIELDS}
            )

    def _lookup_unlocked(self, session_id: str) -> dict | None:
        by_id = self._all_by_id_unlocked()
        return by_id.get(session_id)

    def _all_by_id_unlocked(self) -> dict[str, dict]:
        if not self.path.exists():
            return {}
        with self.path.open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        by_id: dict[str, dict] = {}
        for row in rows:
            sid = row.get("session_id") or ""
            if sid:
                by_id[sid] = row
        return by_id

    def get_session(self, session_id: str) -> dict | None:
        self.ensure()
        with self._lock:
            if session_id in self._open:
                return dict(self._open[session_id])
            return self._lookup_unlocked(session_id)

    def list_sessions(self, limit: int = 50) -> list[dict]:
        """Newest-first history; open in-memory rows win over CSV."""
        self.ensure()
        limit = max(1, min(limit, 500))
        with self._lock:
            by_id = self._all_by_id_unlocked()
            by_id.update(self._open)
            ordered = list(by_id.values())
        # Prefer started_at then file order; reverse for newest first.
        ordered.sort(key=lambda r: r.get("started_at") or "", reverse=True)
        return ordered[:limit]

    def recent_sessions(self, limit: int = 10) -> list[dict]:
        """Alias kept for Slice 0 callers."""
        return self.list_sessions(limit=limit)

    def list_suggestions(self, limit: int = 500) -> dict[str, list[str]]:
        """Distinct tracks/cars from folded history for phone form datalists."""
        sessions = self.list_sessions(limit=limit)
        return {
            "tracks": distinct_recent_values(sessions, "track"),
            "cars": distinct_recent_values(sessions, "car"),
        }


class SessionNotFound(Exception):
    """Requested session id does not exist."""


class SessionConflict(Exception):
    """Invalid session state transition (already open / already ended)."""
