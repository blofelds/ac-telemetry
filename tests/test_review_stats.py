"""Unit tests for review lap statistics, outlier trimming, and session filtering."""

from __future__ import annotations

from ac_telemetry.store import (
    SESSION_TYPE_PRACTICE,
    SESSION_TYPE_RACE,
    SESSION_TYPE_TECHNIQUE,
)
from ac_telemetry.web.review.stats import (
    OUTLIER_THRESHOLD_RATIO,
    compute_lap_stats,
    enrich_session,
    filter_sessions,
    format_delta_ms,
    format_lap_ms,
    parse_notes_query,
    quantile,
    resolve_session_type,
)


def _make_session_row(
    sid: str,
    *,
    started_at: str = "2026-10-14T19:15:00+00:00",
    track: str = "Vallelunga",
    car: str = "Porsche 911 GT3 R",
    notes: str = "",
    session_type: str = "p",
    status: str = "stopped",
) -> dict[str, str]:
    return {
        "session_id": sid,
        "started_at": started_at,
        "ended_at": started_at,
        "track": track,
        "car": car,
        "notes": notes,
        "session_type": session_type,
        "status": status,
    }


def _make_lap_row(
    sid: str,
    n: int,
    ms: int,
    *,
    note: str = "",
) -> dict[str, object]:
    return {
        "session_id": sid,
        "lap_number": str(n),
        "lap_time": format_lap_ms(ms),
        "lap_time_ms": str(ms),
        "recorded_at": "2026-10-14T19:20:00+00:00",
        "source": "mock",
        "raw_text": format_lap_ms(ms),
        "note": note,
    }


def test_format_helpers() -> None:
    assert format_lap_ms(None) == "--:--.---"
    assert format_lap_ms(95_090) == "1:35.090"
    assert format_lap_ms(55_400.6) == "0:55.401"
    assert format_delta_ms(None) == "--"
    assert format_delta_ms(0) == "+0.000s"
    assert format_delta_ms(420) == "+0.420s"
    assert format_delta_ms(-125) == "-0.125s"


def test_quantile_and_compute_lap_stats() -> None:
    assert quantile([], 0.5) is None
    assert quantile([95_000], 0.25) == 95_000.0
    assert quantile([95_000], 0.75) == 95_000.0

    stats = compute_lap_stats([100_000, 94_000, 96_000, 98_000])
    assert stats["best_ms"] == 94_000
    assert stats["worst_ms"] == 100_000
    assert stats["median_ms"] == 97_000.0
    assert stats["q1_ms"] == 95_500.0
    assert stats["q3_ms"] == 98_500.0
    assert stats["iqr_ms"] == 3_000.0
    assert stats["mean_ms"] == 97_000.0

    odd = compute_lap_stats([90_000, 92_000, 94_000, 96_000, 98_000])
    assert odd["best_ms"] == 90_000
    assert odd["q1_ms"] == 92_000.0
    assert odd["median_ms"] == 94_000.0
    assert odd["q3_ms"] == 96_000.0
    assert odd["iqr_ms"] == 4_000.0
    assert odd["worst_ms"] == 98_000

    empty = compute_lap_stats([])
    assert all(v is None for v in empty.values())


def test_outlier_trimming_at_107_percent_boundary() -> None:
    assert OUTLIER_THRESHOLD_RATIO == 1.07
    srow = _make_session_row("s1", notes="soft tyres")
    laps = [
        _make_lap_row("s1", 1, 107_001, note="out-lap, cold tyres"),
        _make_lap_row("s1", 2, 100_000),
        _make_lap_row("s1", 3, 101_000),
        _make_lap_row("s1", 4, 102_000),
        _make_lap_row("s1", 5, 107_000, note="on boundary"),
    ]

    trimmed = enrich_session(srow, laps, trim_outliers=True)
    assert trimmed["best_ms"] == 100_000
    assert trimmed["lap_count"] == 5
    assert trimmed["outlier_count"] == 1
    assert trimmed["visible_lap_count"] == 4
    assert [l["lap_number"] for l in trimmed["visible_laps"]] == [2, 3, 4, 5]
    assert trimmed["median_ms"] == 101_500.0
    assert trimmed["worst_ms"] == 107_000
    # Pop-under gaps read this payload field; Auto-trim still keeps outliers on laps.
    assert [lap["delta_ms"] for lap in trimmed["laps"]] == [7_001, 0, 1_000, 2_000, 7_000]
    assert trimmed["laps"][1]["is_best"] is True

    raw = enrich_session(srow, laps, trim_outliers=False)
    assert raw["outlier_count"] == 1
    assert raw["visible_lap_count"] == 5
    assert raw["median_ms"] == 102_000.0
    assert raw["worst_ms"] == 107_001


def test_resolve_session_type_uses_sessions_csv_only() -> None:
    eff, legacy = resolve_session_type({"session_type": ""})
    assert eff == SESSION_TYPE_PRACTICE
    assert legacy is True

    assert resolve_session_type({"session_type": "p"}) == (SESSION_TYPE_PRACTICE, False)
    assert resolve_session_type({"session_type": "r"}) == (SESSION_TYPE_RACE, False)
    assert resolve_session_type({"session_type": "t"}) == (SESSION_TYPE_TECHNIQUE, False)

    # Enriched session ignores any legacy session_type key on lap rows.
    enriched = enrich_session(
        _make_session_row("s-legacy", session_type=""),
        [{**_make_lap_row("s-legacy", 1, 95_000), "session_type": "r"}],
    )
    assert enriched["effective_type"] == SESSION_TYPE_PRACTICE
    assert enriched["is_legacy_blank_type"] is True
    assert "session_type" not in enriched["laps"][0]


def test_hide_sessions_with_fewer_than_three_laps_and_notes_search() -> None:
    s1 = enrich_session(
        _make_session_row("s1", notes="soft tyres, 15L fuel", session_type=""),
        [
            _make_lap_row("s1", 1, 108_000, note="spin at Tornantino"),
            _make_lap_row("s1", 2, 95_000, note="clean lap"),
            _make_lap_row("s1", 3, 95_400, note="clean lap"),
        ],
        trim_outliers=True,
    )
    s2 = enrich_session(
        _make_session_row(
            "s2",
            started_at="2026-10-15T19:00:00+00:00",
            notes="aborted capture",
            session_type="p",
        ),
        [],
        trim_outliers=True,
    )
    s3 = enrich_session(
        _make_session_row(
            "s3",
            started_at="2026-10-16T19:00:00+00:00",
            track="Monza",
            car="Ferrari 488 GT3",
            notes="10-lap sprint race",
            session_type="r",
        ),
        [
            _make_lap_row("s3", 1, 110_000, note="T1 chicane traffic"),
            _make_lap_row("s3", 2, 109_200, note="clean lap"),
            _make_lap_row("s3", 3, 108_800, note="clean lap"),
        ],
        trim_outliers=True,
    )
    s4 = enrich_session(
        _make_session_row(
            "s4",
            started_at="2026-10-17T19:00:00+00:00",
            notes="one flying lap",
            session_type="p",
        ),
        [_make_lap_row("s4", 1, 96_000, note="out lap")],
        trim_outliers=True,
    )
    s5 = enrich_session(
        _make_session_row(
            "s5",
            started_at="2026-10-18T19:00:00+00:00",
            notes="two-lap shakedown",
            session_type="r",
        ),
        [
            _make_lap_row("s5", 1, 97_000),
            _make_lap_row("s5", 2, 96_500),
        ],
        trim_outliers=True,
    )

    sessions = [s1, s2, s3, s4, s5]
    visible = filter_sessions(sessions, hide_empty=True)
    assert [s["session_id"] for s in visible] == ["s1", "s3"]

    with_short = filter_sessions(sessions, hide_empty=False)
    assert [s["session_id"] for s in with_short] == ["s1", "s2", "s3", "s4", "s5"]

    practice = filter_sessions(sessions, session_type="p", hide_empty=True)
    assert [s["session_id"] for s in practice] == ["s1"]

    race = filter_sessions(sessions, session_type="r", hide_empty=True)
    assert [s["session_id"] for s in race] == ["s3"]

    assert [
        s["session_id"]
        for s in filter_sessions(sessions, notes_query="SOFT TYRES")
    ] == ["s1"]
    assert [
        s["session_id"]
        for s in filter_sessions(sessions, notes_query="tornantino")
    ] == ["s1"]
    assert [
        s["session_id"]
        for s in filter_sessions(sessions, notes_query="chicane")
    ] == ["s3"]
    assert [
        s["session_id"]
        for s in filter_sessions(sessions, notes_query="ferrari")
    ] == ["s3"]
    assert [
        s["session_id"]
        for s in filter_sessions(sessions, notes_query="out-lap")
    ] == []


def _three_laps(sid: str, *, first_note: str = "") -> list[dict[str, object]]:
    return [
        _make_lap_row(sid, 1, 96_000, note=first_note),
        _make_lap_row(sid, 2, 95_400),
        _make_lap_row(sid, 3, 95_200),
    ]


def test_parse_notes_query_leading_minus_and_escape() -> None:
    assert parse_notes_query("") == ("", False)
    assert parse_notes_query("  traffic  ") == ("traffic", False)
    assert parse_notes_query("-traffic") == ("traffic", True)
    assert parse_notes_query("  -TRAFFIC ") == ("traffic", True)
    assert parse_notes_query("-") == ("-", False)
    assert parse_notes_query("  -  ") == ("-", False)
    assert parse_notes_query("\\-traffic") == ("-traffic", False)
    assert parse_notes_query("out-lap") == ("out-lap", False)


def test_notes_search_leading_minus_absence_and_literals() -> None:
    traffic = enrich_session(
        _make_session_row(
            "s_traffic",
            notes="soft tyres",
            session_type="p",
        ),
        _three_laps("s_traffic", first_note="T1 chicane traffic"),
        trim_outliers=True,
    )
    clean = enrich_session(
        _make_session_row(
            "s_clean",
            started_at="2026-10-15T19:00:00+00:00",
            track="Monza",
            car="Ferrari 488 GT3",
            notes="soft tyres, out-lap notes",
            session_type="r",
        ),
        _three_laps("s_clean", first_note="out-lap, cold tyres"),
        trim_outliers=True,
    )
    literal = enrich_session(
        _make_session_row(
            "s_literal",
            started_at="2026-10-16T19:00:00+00:00",
            notes="marker -traffic in session notes",
            session_type="p",
        ),
        _three_laps("s_literal"),
        trim_outliers=True,
    )
    no_hyphen = enrich_session(
        _make_session_row(
            "s_plain",
            started_at="2026-10-17T19:00:00+00:00",
            track="Spa",
            car="BMW M4 GT3",
            notes="clean stint",
            session_type="t",
        ),
        _three_laps("s_plain", first_note="clean lap"),
        trim_outliers=True,
    )
    sessions = [traffic, clean, literal, no_hyphen]

    assert [
        s["session_id"] for s in filter_sessions(sessions, notes_query="traffic")
    ] == ["s_traffic", "s_literal"]
    assert [
        s["session_id"] for s in filter_sessions(sessions, notes_query="-traffic")
    ] == ["s_clean", "s_plain"]
    assert [
        s["session_id"] for s in filter_sessions(sessions, notes_query="-TRAFFIC")
    ] == ["s_clean", "s_plain"]
    assert [
        s["session_id"] for s in filter_sessions(sessions, notes_query="out-lap")
    ] == ["s_clean"]
    assert [
        s["session_id"] for s in filter_sessions(sessions, notes_query="-")
    ] == ["s_clean", "s_literal"]
    assert [
        s["session_id"] for s in filter_sessions(sessions, notes_query="\\-traffic")
    ] == ["s_literal"]
    assert [
        s["session_id"]
        for s in filter_sessions(
            sessions,
            track="Monza",
            session_type="r",
            notes_query="-traffic",
        )
    ] == ["s_clean"]
    assert [
        s["session_id"]
        for s in filter_sessions(
            sessions,
            track="Vallelunga",
            session_type="p",
            notes_query="traffic",
        )
    ] == ["s_traffic", "s_literal"]


def test_notes_search_matches_session_id_prefix_of_four_or_more() -> None:
    spa = enrich_session(
        _make_session_row(
            "65e76472f1a3",
            track="Spa",
            car="BMW M4 GT3",
            notes="soft tyres",
            session_type="p",
        ),
        _three_laps("65e76472f1a3"),
        trim_outliers=True,
    )
    monza = enrich_session(
        _make_session_row(
            "9c1cb07d2e55",
            started_at="2026-10-15T19:00:00+00:00",
            track="Monza",
            car="Ferrari 488 GT3",
            notes="race sim",
            session_type="r",
        ),
        _three_laps("9c1cb07d2e55"),
        trim_outliers=True,
    )
    sessions = [spa, monza]

    def ids(query: str, **kw: str) -> list[str]:
        return [
            s["session_id"]
            for s in filter_sessions(sessions, notes_query=query, **kw)
        ]

    assert ids("65e7") == ["65e76472f1a3"]
    assert ids("65E7") == ["65e76472f1a3"]
    assert ids("  9C1CB07D2E55 ") == ["9c1cb07d2e55"]
    assert ids("-65e7") == ["9c1cb07d2e55"]
    assert ids("-65E76472") == ["9c1cb07d2e55"]
    assert ids("65e7", track="Monza") == []
    assert ids("-9c1c", session_type="p") == ["65e76472f1a3"]
    # Prefix, not substring: the middle of an id does not match.
    assert ids("6472") == []
    assert ids("-6472") == ["65e76472f1a3", "9c1cb07d2e55"]
    # Under four characters the id is ignored and search behaves as before.
    assert ids("65e") == []
    assert ids("-65e") == ["65e76472f1a3", "9c1cb07d2e55"]
    # Escaped minus is a literal; ids never start with a hyphen.
    assert ids("\\-65e7") == []
    # Ordinary text search still works alongside the id prefix.
    assert ids("soft") == ["65e76472f1a3"]
    assert ids("-tyres") == ["9c1cb07d2e55"]
