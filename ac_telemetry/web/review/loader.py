"""CSV store loader and full payload assembler for the /review endpoint."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from ac_telemetry.accuracy.paths import gt_draft_path, gt_path, session_dir
from ac_telemetry.store import LapStore, SessionStore
from ac_telemetry.web.review.aggregations import (
    build_combo_leaderboard,
    build_pace_progression,
    build_stint_comparison,
)
from ac_telemetry.web.review.comparisons import (
    build_activity_buckets,
    build_practice_vs_race,
)
from ac_telemetry.web.review.stats import (
    MIN_REVIEW_SESSION_LAPS,
    enrich_session,
    filter_sessions,
    format_lap_ms,
)

MAX_STORE_LIMIT = 500

_CACHE_LOCK = threading.Lock()
_REVIEW_LOAD_CACHE: dict[str, dict[str, Any]] = {}


def _has_gt_artefact(
    data_dir: Path | None, session_id: str, accuracy_subdir: str
) -> bool:
    if data_dir is None or not session_id:
        return False
    sdir = session_dir(data_dir, session_id, subdir=accuracy_subdir)
    return gt_path(sdir).is_file() or gt_draft_path(sdir).is_file()


def _csv_identity(path: Path) -> tuple[str, int | None, int | None, int | None]:
    """File identity for cache keys: path, inode, mtime, and size."""
    try:
        resolved = str(path.resolve())
    except OSError:
        resolved = str(path)
    try:
        st = path.stat()
    except OSError:
        return (resolved, None, None, None)
    return (resolved, int(st.st_ino), int(st.st_mtime_ns), int(st.st_size))


def _open_session_identity(store: SessionStore) -> tuple[tuple[str, str], ...] | None:
    current = store.current_session()
    if not current:
        return None
    return tuple(
        sorted(
            (str(key), "" if value is None else str(value))
            for key, value in current.items()
        )
    )


def _review_cache_slot(store: SessionStore, lap_store: LapStore | None) -> str:
    lap_path = str(lap_store.path) if lap_store is not None else ""
    return f"{store.path}|{lap_path}"


def _review_cache_key(
    store: SessionStore,
    lap_store: LapStore | None,
    *,
    data_dir: Path | None,
    accuracy_subdir: str,
    limit: int,
) -> tuple[Any, ...]:
    store.ensure()
    if lap_store is not None:
        lap_store.ensure()
    resolved_dir = data_dir if data_dir is not None else store.data_dir
    return (
        _csv_identity(store.path),
        _csv_identity(lap_store.path) if lap_store is not None else None,
        _open_session_identity(store),
        str(resolved_dir) if resolved_dir is not None else "",
        accuracy_subdir,
        int(limit),
    )


def _enrich_loaded_sessions(
    raw_sessions: list[dict[str, Any]],
    laps_by_session: dict[str, list[dict[str, Any]]],
    gt_csv_ids: set[str],
    *,
    data_dir: Path | None,
    accuracy_subdir: str,
    trim_outliers: bool,
) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for srow in raw_sessions:
        sid = str(srow.get("session_id") or "").strip()
        if not sid:
            continue
        laps_chrono = list(laps_by_session.get(sid, ()))
        gt_confirmed = sid in gt_csv_ids or _has_gt_artefact(
            data_dir, sid, accuracy_subdir
        )
        enriched.append(
            enrich_session(
                srow,
                laps_chrono,
                gt_confirmed=gt_confirmed,
                trim_outliers=trim_outliers,
            )
        )
    enriched.sort(
        key=lambda r: (str(r.get("started_at") or ""), str(r.get("session_id") or ""))
    )
    return enriched


def _load_review_sources(
    store: SessionStore,
    lap_store: LapStore | None,
    *,
    limit: int,
) -> tuple[
    list[dict[str, Any]],
    dict[str, list[dict[str, Any]]],
    set[str],
]:
    raw_sessions = store.list_sessions(limit=limit)
    if lap_store is not None:
        laps_by_session, gt_csv_ids = lap_store.laps_grouped_by_session(
            per_session_limit=MAX_STORE_LIMIT
        )
    else:
        laps_by_session = {}
        gt_csv_ids = set()
    return raw_sessions, laps_by_session, gt_csv_ids


def load_enriched_sessions(
    store: SessionStore,
    lap_store: LapStore | None,
    *,
    data_dir: Path | None = None,
    accuracy_subdir: str = "accuracy",
    trim_outliers: bool = True,
    limit: int = MAX_STORE_LIMIT,
) -> list[dict[str, Any]]:
    """Load sessions and laps through existing CSV stores and enrich them.

    The grouped lap read and unfiltered enrich stay in process memory until
    ``sessions.csv``, ``laps.csv``, or the open session changes. Filter, trim,
    and hide-empty reuse that cache.
    """
    resolved_dir = data_dir if data_dir is not None else store.data_dir
    slot = _review_cache_slot(store, lap_store)
    key = _review_cache_key(
        store,
        lap_store,
        data_dir=resolved_dir,
        accuracy_subdir=accuracy_subdir,
        limit=limit,
    )
    trim_flag = bool(trim_outliers)

    with _CACHE_LOCK:
        cached = _REVIEW_LOAD_CACHE.get(slot)
        if cached is not None and cached["key"] == key:
            enriched_by_trim: dict[bool, list[dict[str, Any]]] = cached["enriched_by_trim"]
            hit = enriched_by_trim.get(trim_flag)
            if hit is not None:
                return list(hit)
            raw_sessions = cached["raw_sessions"]
            laps_by_session = cached["laps_by_session"]
            gt_csv_ids = cached["gt_csv_ids"]
        else:
            raw_sessions = None
            laps_by_session = None
            gt_csv_ids = None

    if raw_sessions is None or laps_by_session is None or gt_csv_ids is None:
        raw_sessions, laps_by_session, gt_csv_ids = _load_review_sources(
            store, lap_store, limit=limit
        )
        key = _review_cache_key(
            store,
            lap_store,
            data_dir=resolved_dir,
            accuracy_subdir=accuracy_subdir,
            limit=limit,
        )

    enriched = _enrich_loaded_sessions(
        raw_sessions,
        laps_by_session,
        gt_csv_ids,
        data_dir=resolved_dir,
        accuracy_subdir=accuracy_subdir,
        trim_outliers=trim_flag,
    )

    with _CACHE_LOCK:
        cached = _REVIEW_LOAD_CACHE.get(slot)
        if cached is None or cached["key"] != key:
            cached = {
                "key": key,
                "raw_sessions": raw_sessions,
                "laps_by_session": laps_by_session,
                "gt_csv_ids": gt_csv_ids,
                "enriched_by_trim": {},
            }
            _REVIEW_LOAD_CACHE[slot] = cached
        cached["enriched_by_trim"][trim_flag] = enriched
        return list(enriched)


def build_review_payload(
    store: SessionStore,
    lap_store: LapStore | None,
    *,
    data_dir: Path | None = None,
    accuracy_subdir: str = "accuracy",
    track: str = "All",
    car: str = "All",
    session_type: str = "all",
    notes_query: str = "",
    trim_outliers: bool = True,
    hide_empty: bool = True,
) -> dict[str, Any]:
    """Build the full ``/api/review`` payload for all five review views."""
    all_sessions = load_enriched_sessions(
        store,
        lap_store,
        data_dir=data_dir,
        accuracy_subdir=accuracy_subdir,
        trim_outliers=trim_outliers,
    )
    all_tracks = sorted({s["track"] for s in all_sessions})
    all_cars = sorted({s["car"] for s in all_sessions})
    empty_session_count = sum(
        1 for s in all_sessions if s["lap_count"] < MIN_REVIEW_SESSION_LAPS
    )

    filtered = filter_sessions(
        all_sessions,
        track=track,
        car=car,
        session_type=session_type,
        notes_query=notes_query,
        hide_empty=hide_empty,
    )

    combos = build_combo_leaderboard(filtered)
    pvr = build_practice_vs_race(filtered)
    activity = build_activity_buckets(filtered)

    active_combo = None
    if track != "All" and car != "All":
        active_combo = next(
            (c for c in combos if c["track"] == track and c["car"] == car),
            None,
        )
    if active_combo is None and combos:
        active_combo = combos[0]

    progression = (
        build_pace_progression(
            filtered,
            track=active_combo["track"],
            car=active_combo["car"],
        )
        if active_combo is not None
        else {
            "track": None,
            "car": None,
            "pb_ms": None,
            "pb_time": format_lap_ms(None),
            "first_best_ms": None,
            "latest_best_ms": None,
            "gain_ms": None,
            "gain_text": "--",
            "points": [],
        }
    )

    combo_sessions = (
        [
            s
            for s in filtered
            if s["track"] == active_combo["track"]
            and s["car"] == active_combo["car"]
        ]
        if active_combo is not None
        else []
    )
    stints = build_stint_comparison(combo_sessions)

    return {
        "filters": {
            "track": track,
            "car": car,
            "session_type": session_type,
            "notes_query": notes_query,
            "trim_outliers": bool(trim_outliers),
            "hide_empty": bool(hide_empty),
        },
        "options": {
            "tracks": all_tracks,
            "cars": all_cars,
        },
        "summary": {
            "total_sessions": len(all_sessions),
            "session_count": len(filtered),
            "empty_session_count": empty_session_count,
            "visible_laps": sum(s["visible_lap_count"] for s in filtered),
            "raw_laps": sum(s["lap_count"] for s in filtered),
            "outlier_count": sum(s["outlier_count"] for s in filtered),
            "gt_confirmed_count": sum(1 for s in filtered if s["gt_confirmed"]),
            "legacy_blank_count": sum(
                1 for s in filtered if s["is_legacy_blank_type"]
            ),
            "combo_count": len(combos),
            "pvr_combo_count": len(pvr),
        },
        "sessions": filtered,
        "combos": combos,
        "progression": progression,
        "stints": stints,
        "practice_vs_race": pvr,
        "activity": activity,
    }
