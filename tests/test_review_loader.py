"""Review loader: one laps.csv pass, chronological order, and lap cap."""

from __future__ import annotations

import csv
from pathlib import Path

from ac_telemetry.store import LAP_FIELDS, SESSION_FIELDS, LapStore, SessionStore
from ac_telemetry.web.review import build_review_payload, load_enriched_sessions
from ac_telemetry.web.review.loader import MAX_STORE_LIMIT


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def _session_row(
    sid: str,
    *,
    started_at: str,
    track: str = "Monza",
    car: str = "Ferrari 488 GT3",
    notes: str = "",
    session_type: str = "p",
) -> dict[str, str]:
    return {
        "session_id": sid,
        "started_at": started_at,
        "ended_at": started_at,
        "track": track,
        "car": car,
        "notes": notes,
        "session_type": session_type,
        "status": "stopped",
    }


def _lap_row(sid: str, n: int, ms: int, *, note: str = "") -> dict[str, str]:
    return {
        "session_id": sid,
        "lap_number": str(n),
        "lap_time": f"{ms // 60000}:{(ms % 60000) // 1000:02d}.{ms % 1000:03d}",
        "lap_time_ms": str(ms),
        "recorded_at": "2026-10-14T19:20:00+00:00",
        "source": "mock",
        "raw_text": "",
        "note": note,
    }


def test_grouped_lap_read_matches_per_session_list_laps(tmp_path: Path) -> None:
    data_dir = tmp_path / "sessions"
    _write_csv(
        data_dir / "sessions.csv",
        SESSION_FIELDS,
        [
            _session_row("s_a", started_at="2026-10-14T19:00:00+00:00"),
            _session_row(
                "s_b",
                started_at="2026-10-15T19:00:00+00:00",
                track="Spa",
                session_type="r",
            ),
        ],
    )
    _write_csv(
        data_dir / "laps.csv",
        LAP_FIELDS,
        [
            _lap_row("s_a", 1, 105_000, note="out-lap"),
            _lap_row("s_b", 1, 96_000, note="gt_double"),
            _lap_row("s_a", 2, 95_000, note="gt_confirmed"),
            _lap_row("s_b", 2, 95_500),
            _lap_row("s_a", 3, 95_400),
        ],
    )
    store = SessionStore(data_dir)
    lap_store = LapStore(data_dir)

    grouped, gt_ids = lap_store.laps_grouped_by_session()
    for sid in ("s_a", "s_b"):
        expected = list(
            reversed(lap_store.list_laps(session_id=sid, limit=MAX_STORE_LIMIT))
        )
        assert [row["lap_number"] for row in grouped[sid]] == [
            row["lap_number"] for row in expected
        ]
        assert [row["note"] for row in grouped[sid]] == [
            row["note"] for row in expected
        ]
    assert gt_ids == {"s_a", "s_b"}
    assert gt_ids == lap_store.session_ids_with_gt_confirmed()

    enriched = load_enriched_sessions(store, lap_store, data_dir=data_dir)
    by_id = {row["session_id"]: row for row in enriched}
    assert [lap["lap_number"] for lap in by_id["s_a"]["laps"]] == [1, 2, 3]
    assert [lap["lap_number"] for lap in by_id["s_b"]["laps"]] == [1, 2]
    assert by_id["s_a"]["gt_confirmed"] is True
    assert by_id["s_b"]["gt_confirmed"] is True


def test_review_loader_does_not_call_list_laps_per_session(
    tmp_path: Path, monkeypatch
) -> None:
    data_dir = tmp_path / "sessions"
    _write_csv(
        data_dir / "sessions.csv",
        SESSION_FIELDS,
        [
            _session_row("s1", started_at="2026-10-14T19:00:00+00:00"),
            _session_row("s2", started_at="2026-10-15T19:00:00+00:00"),
        ],
    )
    _write_csv(
        data_dir / "laps.csv",
        LAP_FIELDS,
        [
            _lap_row("s1", 1, 95_000),
            _lap_row("s2", 1, 96_000),
        ],
    )
    store = SessionStore(data_dir)
    lap_store = LapStore(data_dir)

    def _boom(*_args, **_kwargs):
        raise AssertionError("review loader must not call list_laps per session")

    monkeypatch.setattr(lap_store, "list_laps", _boom)
    payload = build_review_payload(
        store, lap_store, data_dir=data_dir, hide_empty=False
    )
    assert payload["summary"]["total_sessions"] == 2
    assert payload["summary"]["raw_laps"] == 2


def test_grouped_read_keeps_newest_500_laps_chronological(tmp_path: Path) -> None:
    data_dir = tmp_path / "sessions"
    _write_csv(
        data_dir / "sessions.csv",
        SESSION_FIELDS,
        [_session_row("s_long", started_at="2026-10-14T19:00:00+00:00")],
    )
    laps = [
        _lap_row(
            "s_long",
            n,
            95_000,
            note="gt_confirmed" if n == 1 else "",
        )
        for n in range(1, 503)
    ]
    _write_csv(data_dir / "laps.csv", LAP_FIELDS, laps)

    store = SessionStore(data_dir)
    lap_store = LapStore(data_dir)
    grouped, gt_ids = lap_store.laps_grouped_by_session()
    assert len(grouped["s_long"]) == 500
    assert grouped["s_long"][0]["lap_number"] == "3"
    assert grouped["s_long"][-1]["lap_number"] == "502"
    assert gt_ids == {"s_long"}

    expected = list(
        reversed(lap_store.list_laps(session_id="s_long", limit=MAX_STORE_LIMIT))
    )
    assert [row["lap_number"] for row in grouped["s_long"]] == [
        row["lap_number"] for row in expected
    ]

    enriched = load_enriched_sessions(
        store, lap_store, data_dir=data_dir, trim_outliers=False
    )
    assert enriched[0]["lap_count"] == 500
    assert [lap["lap_number"] for lap in enriched[0]["laps"]] == list(range(3, 503))
    assert enriched[0]["gt_confirmed"] is True


def _count_grouped_reads(lap_store: LapStore, monkeypatch) -> dict[str, int]:
    calls = {"n": 0}
    original = lap_store.laps_grouped_by_session

    def _wrapped(*args, **kwargs):
        calls["n"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(lap_store, "laps_grouped_by_session", _wrapped)
    return calls


def test_filter_trim_and_hide_empty_reuse_cached_enrich(
    tmp_path: Path, monkeypatch
) -> None:
    data_dir = tmp_path / "sessions"
    _write_csv(
        data_dir / "sessions.csv",
        SESSION_FIELDS,
        [
            _session_row(
                "s_keep",
                started_at="2026-10-14T19:00:00+00:00",
                notes="keep me",
            ),
            _session_row(
                "s_empty",
                started_at="2026-10-15T19:00:00+00:00",
                track="Spa",
                notes="empty",
            ),
        ],
    )
    _write_csv(
        data_dir / "laps.csv",
        LAP_FIELDS,
        [
            _lap_row("s_keep", 1, 105_000, note="out-lap"),
            _lap_row("s_keep", 2, 95_000),
            _lap_row("s_keep", 3, 95_400),
        ],
    )
    store = SessionStore(data_dir)
    lap_store = LapStore(data_dir)
    calls = _count_grouped_reads(lap_store, monkeypatch)

    first = build_review_payload(store, lap_store, data_dir=data_dir)
    assert calls["n"] == 1
    assert first["summary"]["session_count"] == 1
    assert first["summary"]["visible_laps"] == 2

    filtered = build_review_payload(
        store,
        lap_store,
        data_dir=data_dir,
        track="Monza",
        notes_query="out-lap",
        hide_empty=False,
    )
    trimmed_off = build_review_payload(
        store,
        lap_store,
        data_dir=data_dir,
        trim_outliers=False,
        hide_empty=False,
    )
    assert calls["n"] == 1
    assert [s["session_id"] for s in filtered["sessions"]] == ["s_keep"]
    assert trimmed_off["summary"]["session_count"] == 2
    assert trimmed_off["summary"]["visible_laps"] == 3
    assert first["sessions"][0]["visible_lap_count"] == 2


def test_appended_session_or_lap_rebuilds_review_cache(
    tmp_path: Path, monkeypatch
) -> None:
    data_dir = tmp_path / "sessions"
    _write_csv(
        data_dir / "sessions.csv",
        SESSION_FIELDS,
        [_session_row("s1", started_at="2026-10-14T19:00:00+00:00")],
    )
    _write_csv(
        data_dir / "laps.csv",
        LAP_FIELDS,
        [
            _lap_row("s1", 1, 95_000),
            _lap_row("s1", 2, 95_200),
            _lap_row("s1", 3, 95_100),
        ],
    )
    store = SessionStore(data_dir)
    lap_store = LapStore(data_dir)
    calls = _count_grouped_reads(lap_store, monkeypatch)

    first = build_review_payload(store, lap_store, data_dir=data_dir)
    assert first["summary"]["raw_laps"] == 3
    assert calls["n"] == 1

    lap_store.append_lap(_lap_row("s1", 4, 95_050))
    after_lap = build_review_payload(store, lap_store, data_dir=data_dir)
    assert calls["n"] == 2
    assert after_lap["summary"]["raw_laps"] == 4

    store.start_session(track="Spa", car="BMW M4 GT3", notes="new")
    after_session = build_review_payload(
        store, lap_store, data_dir=data_dir, hide_empty=False
    )
    assert calls["n"] == 3
    assert after_session["summary"]["total_sessions"] == 2
    assert any(s["track"] == "Spa" for s in after_session["sessions"])


def test_open_session_overlay_rebuilds_review_cache(
    tmp_path: Path, monkeypatch
) -> None:
    data_dir = tmp_path / "sessions"
    store = SessionStore(data_dir)
    lap_store = LapStore(data_dir)
    store.ensure()
    lap_store.ensure()
    started = store.start_session(track="Monza", car="Ferrari 488 GT3", notes="live")
    calls = _count_grouped_reads(lap_store, monkeypatch)

    first = build_review_payload(
        store, lap_store, data_dir=data_dir, hide_empty=False
    )
    assert calls["n"] == 1
    assert first["sessions"][0]["notes"] == "live"

    with store._lock:
        store._open[started["session_id"]]["notes"] = "edited live"
    updated = build_review_payload(
        store, lap_store, data_dir=data_dir, hide_empty=False
    )
    assert calls["n"] == 2
    assert updated["sessions"][0]["notes"] == "edited live"
