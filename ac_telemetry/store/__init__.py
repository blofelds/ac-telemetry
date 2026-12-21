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
from ac_telemetry.store.race_result import (
    RaceResultError,
    apply_race_result,
    format_race_result_line,
)

logger = logging.getLogger(__name__)

__all__ = [
    "LAP_FIELDS",
    "LapStore",
    "SESSION_FIELDS",
    "SESSION_TYPE_PRACTICE",
    "SESSION_TYPE_RACE",
    "SESSION_TYPE_TECHNIQUE",
    "RaceResultError",
    "SessionConflict",
    "SessionNotFound",
    "SessionStore",
    "distinct_recent_values",
    "format_race_result_line",
    "normalize_session_type",
]

SESSION_FIELDS = [
    "session_id",
    "started_at",
    "ended_at",
    "track",
    "car",
    "notes",
    "session_type",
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
    "opposition",
    "grid_position",
    "finish_position",
    "grid_size",
]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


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
        stats: CaptureStats | None = None,
        opposition: Any = None,
        grid_position: Any = None,
        grid_size: Any = None,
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
            row = _empty_row(
                session_id=session_id,
                started_at=_utc_now_iso(),
                track=(track or "").strip(),
                car=(car or "").strip(),
                notes=(notes or "").strip(),
                session_type=normalize_session_type(session_type, race=race),
                status="running",
            )
            apply_race_result(
                row,
                opposition="" if opposition is None else opposition,
                grid_position="" if grid_position is None else grid_position,
                grid_size="" if grid_size is None else grid_size,
                allow_finish=False,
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
        grid_position: Any = None,
        grid_size: Any = None,
    ) -> dict:
        """Update metadata on a running session and append a CSV row (last wins).

        Omitted kwargs (``None``) leave the existing value alone. Race fields
        are ignored (stored blank) unless the running session is a race.
        Finish is not writable here — only on end.
        """
        if (
            track is None
            and car is None
            and notes is None
            and opposition is None
            and grid_position is None
            and grid_size is None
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
            updated = dict(row)
            self._apply_metadata(updated, track=track, car=car, notes=notes)
            apply_race_result(
                updated,
                opposition=opposition,
                grid_position=grid_position,
                grid_size=grid_size,
                allow_finish=False,
            )
            row.clear()
            row.update(updated)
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
        stats: CaptureStats | None = None,
        opposition: Any = None,
        grid_position: Any = None,
        finish_position: Any = None,
        grid_size: Any = None,
    ) -> dict:
        """Mark a session stopped and append the final CSV row.

        Optional ``track`` / ``car`` / ``notes`` flush phone edits made after
        start onto the stopped row (last-row-wins). Race opposition/grid may
        also flush here; finish is recorded only on this end path.
        """
        self.ensure()
        with self._lock:
            live = self._open.get(session_id)
            if live is not None:
                row = live
            else:
                # Recover from process restart: load last known row from CSV.
                row = self._lookup_unlocked(session_id)
                if row is None:
                    raise SessionNotFound(f"Unknown session: {session_id}")
                if row.get("status") == "stopped" and row.get("ended_at"):
                    raise SessionConflict(f"Session {session_id} already ended")
                row = dict(row)
            updated = dict(row)
            self._apply_metadata(updated, track=track, car=car, notes=notes)
            apply_race_result(
                updated,
                opposition=opposition,
                grid_position=grid_position,
                finish_position=finish_position,
                grid_size=grid_size,
                allow_finish=True,
            )
            updated["ended_at"] = _utc_now_iso()
            updated["status"] = "stopped"
            if live is not None:
                self._open.pop(session_id, None)
            row.clear()
            row.update(updated)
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
        stats: CaptureStats | None = None,
        opposition: Any = None,
        grid_position: Any = None,
        finish_position: Any = None,
        grid_size: Any = None,
    ) -> dict:
        current = self.current_session()
        if current is None:
            raise SessionNotFound("No running session")
        return self.end_session(
            current["session_id"],
            track=track,
            car=car,
            notes=notes,
            stats=stats,
            opposition=opposition,
            grid_position=grid_position,
            finish_position=finish_position,
            grid_size=grid_size,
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
