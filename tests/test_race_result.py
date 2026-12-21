"""Race opposition, grid, and finish capture on sessions.csv and the APIs."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from ac_telemetry.api import create_app
from ac_telemetry.capture import CaptureService
from ac_telemetry.settings import load_settings
from ac_telemetry.store import (
    SESSION_FIELDS,
    SessionStore,
    format_race_result_line,
    normalize_finish_position,
    normalize_grid_position,
    normalize_grid_size,
    normalize_opposition,
)
from ac_telemetry.web import STATUS_HTML
from ac_telemetry.web.review.helpers_js import REVIEW_HELPERS_JS
from ac_telemetry.web.review.stats import enrich_session
from ac_telemetry.web.review.view_overview_js import REVIEW_OVERVIEW_JS
from ac_telemetry.web.review.view_progression_js import REVIEW_PROGRESSION_JS
from ac_telemetry.web.review.view_stints_js import REVIEW_STINTS_JS


def _client(tmp_path: Path) -> TestClient:
    settings = load_settings()
    settings.data_dir = tmp_path / "sessions"
    settings.backend = "mock"
    store = SessionStore(settings.data_dir)
    store.ensure()
    capture = CaptureService(settings=settings)
    app = create_app(settings, capture, store)
    return TestClient(app)


def test_normalize_race_fields_accepts_blank_and_valid_ranges() -> None:
    assert normalize_opposition("") == ""
    assert normalize_opposition(" H ") == "h"
    assert normalize_grid_position("") == ""
    assert normalize_grid_position(1) == "1"
    assert normalize_grid_position("24") == "24"
    assert normalize_grid_size("") == ""
    assert normalize_grid_size(1) == "1"
    assert normalize_grid_size("30") == "30"
    assert normalize_finish_position("") == ""
    assert normalize_finish_position(0) == "0"
    assert normalize_finish_position("24") == "24"


def test_normalize_race_fields_rejects_out_of_range_values() -> None:
    for bad in ("hard", "xx", "Very Easy"):
        try:
            normalize_opposition(bad)
        except ValueError as exc:
            assert "opposition" in str(exc)
        else:
            raise AssertionError(f"expected opposition {bad!r} to fail")
    for bad in (0, 25, "x", -1):
        try:
            normalize_grid_position(bad)
        except ValueError as exc:
            assert "grid_position" in str(exc)
        else:
            raise AssertionError(f"expected grid {bad!r} to fail")
    for bad in (-1, 25, "dnf"):
        try:
            normalize_finish_position(bad)
        except ValueError as exc:
            assert "finish_position" in str(exc)
        else:
            raise AssertionError(f"expected finish {bad!r} to fail")
    for bad in (0, 31, "x", -1):
        try:
            normalize_grid_size(bad)
        except ValueError as exc:
            assert "grid_size" in str(exc)
        else:
            raise AssertionError(f"expected grid size {bad!r} to fail")


def test_format_race_result_line_omits_blanks_and_maps_dnf() -> None:
    assert (
        format_race_result_line(
            "r", opposition="h", grid_position="4", finish_position="2"
        )
        == "Opposition: Hard · P4 → P2"
    )
    assert (
        format_race_result_line(
            "r", opposition="h", grid_position="4", finish_position="0"
        )
        == "Opposition: Hard · P4 → DNF"
    )
    assert format_race_result_line("r", grid_position="4") == "P4"
    assert (
        format_race_result_line(
            "r", grid_size="20", grid_position="4", finish_position="2"
        )
        == "P4/20 → P2"
    )
    assert (
        format_race_result_line(
            "r", grid_size="20", grid_position="4", finish_position="0"
        )
        == "P4/20 → DNF"
    )
    assert format_race_result_line("r") == ""
    assert (
        format_race_result_line(
            "p", opposition="h", grid_position="4", finish_position="2"
        )
        == ""
    )


def test_sessions_csv_header_migrate_adds_race_columns_without_dropping_data(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "sessions"
    data_dir.mkdir(parents=True)
    path = data_dir / "sessions.csv"
    path.write_text(
        "session_id,started_at,ended_at,track,car,notes,session_type,"
        "backend,profile,device,width,height,target_fps,frames,errors,avg_fps,status\n"
        "abc123,2026-10-14T19:00:00+00:00,2026-10-14T19:20:00+00:00,"
        "Spa,Porsche 911 GT3 R,wet,r,mock,pi2b,,1280,720,10,12,0,9.8,stopped\n",
        encoding="utf-8",
    )
    store = SessionStore(data_dir)
    store.ensure()
    header = path.read_text(encoding="utf-8").splitlines()[0].split(",")
    assert header == SESSION_FIELDS
    assert "opposition" in header
    assert "grid_size" in header
    assert "grid_position" in header
    assert "finish_position" in header
    row = store.get_session("abc123")
    assert row is not None
    assert row["track"] == "Spa"
    assert row["car"] == "Porsche 911 GT3 R"
    assert row["notes"] == "wet"
    assert row["session_type"] == "r"
    assert row["status"] == "stopped"
    assert row["opposition"] == ""
    assert row["grid_size"] == ""
    assert row["grid_position"] == ""
    assert row["finish_position"] == ""


def test_sessions_csv_migrate_adds_grid_size_to_prior_race_header(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "sessions"
    data_dir.mkdir(parents=True)
    path = data_dir / "sessions.csv"
    path.write_text(
        "session_id,started_at,ended_at,track,car,notes,session_type,"
        "opposition,grid_position,finish_position,"
        "backend,profile,device,width,height,target_fps,frames,errors,avg_fps,status\n"
        "race99,2026-10-14T19:00:00+00:00,2026-10-14T19:20:00+00:00,"
        "Spa,Porsche 911 GT3 R,wet,r,h,4,2,mock,pi2b,,1280,720,10,12,0,9.8,stopped\n",
        encoding="utf-8",
    )
    store = SessionStore(data_dir)
    store.ensure()
    header = path.read_text(encoding="utf-8").splitlines()[0].split(",")
    assert header == SESSION_FIELDS
    row = store.get_session("race99")
    assert row is not None
    assert row["opposition"] == "h"
    assert row["grid_position"] == "4"
    assert row["finish_position"] == "2"
    assert row["grid_size"] == ""
    assert row["notes"] == "wet"


def test_race_start_and_end_persist_result_fields(tmp_path: Path) -> None:
    client = _client(tmp_path)
    created = client.post(
        "/api/sessions",
        json={
            "track": "Spa",
            "car": "Porsche 911 GT3 R",
            "session_type": "r",
            "opposition": "h",
            "grid_size": 20,
            "grid_position": 4,
            "finish_position": 2,
        },
    )
    assert created.status_code == 201
    session = created.json()["session"]
    assert session["opposition"] == "h"
    assert session["grid_size"] == "20"
    assert session["grid_position"] == "4"
    # Finish is unknown at start even if a client sends it.
    assert session["finish_position"] == ""
    sid = session["session_id"]

    ended = client.post(
        f"/api/sessions/{sid}/end",
        json={
            "opposition": "vh",
            "grid_size": "22",
            "grid_position": "5",
            "finish_position": 0,
        },
    )
    assert ended.status_code == 200
    stopped = ended.json()["session"]
    assert stopped["opposition"] == "vh"
    assert stopped["grid_size"] == "22"
    assert stopped["grid_position"] == "5"
    assert stopped["finish_position"] == "0"

    listed = client.get("/api/sessions").json()["sessions"][0]
    assert listed["finish_position"] == "0"


def test_non_race_sessions_store_blank_race_fields(tmp_path: Path) -> None:
    client = _client(tmp_path)
    for kind in ("p", "t"):
        created = client.post(
            "/api/sessions",
            json={
                "track": "Monza",
                "car": "Ferrari",
                "session_type": kind,
                "opposition": "h",
                "grid_size": 20,
                "grid_position": 4,
            },
        )
        assert created.status_code == 201
        session = created.json()["session"]
        assert session["session_type"] == kind
        assert session["opposition"] == ""
        assert session["grid_size"] == ""
        assert session["grid_position"] == ""
        assert session["finish_position"] == ""
        sid = session["session_id"]
        ended = client.post(
            f"/api/sessions/{sid}/end",
            json={
                "opposition": "a",
                "grid_size": 18,
                "grid_position": 2,
                "finish_position": 1,
            },
        )
        assert ended.status_code == 200
        stopped = ended.json()["session"]
        assert stopped["opposition"] == ""
        assert stopped["grid_size"] == ""
        assert stopped["grid_position"] == ""
        assert stopped["finish_position"] == ""


def test_race_fields_are_optional_and_validated_when_present(
    tmp_path: Path,
) -> None:
    client = _client(tmp_path)
    blank = client.post(
        "/api/sessions",
        json={"track": "Spa", "session_type": "r"},
    )
    assert blank.status_code == 201
    sid = blank.json()["session"]["session_id"]
    assert blank.json()["session"]["opposition"] == ""
    ended = client.post(f"/api/sessions/{sid}/end", json={})
    assert ended.status_code == 200
    assert ended.json()["session"]["finish_position"] == ""

    bad_opp = client.post(
        "/api/sessions",
        json={"session_type": "r", "opposition": "hard"},
    )
    assert bad_opp.status_code == 422

    started = client.post("/api/sessions", json={"session_type": "r"})
    sid = started.json()["session"]["session_id"]
    bad_grid = client.post(
        f"/api/sessions/{sid}/end",
        json={"grid_position": 25},
    )
    assert bad_grid.status_code == 422
    still = client.get("/api/sessions/current").json()["session"]
    assert still["session_id"] == sid
    bad_finish = client.post(
        f"/api/sessions/{sid}/end",
        json={"finish_position": 25},
    )
    assert bad_finish.status_code == 422
    ok = client.post(
        f"/api/sessions/{sid}/end",
        json={"finish_position": 0},
    )
    assert ok.status_code == 200
    assert ok.json()["session"]["finish_position"] == "0"


def test_phone_html_race_pickers_and_result_line() -> None:
    assert "Opposition" in STATUS_HTML
    assert 'id="opposition"' in STATUS_HTML
    assert "Very Easy" in STATUS_HTML
    assert "Human" in STATUS_HTML
    assert 'id="grid-position"' in STATUS_HTML
    assert 'id="finish-position"' in STATUS_HTML
    assert "0 (DNF)" in STATUS_HTML
    assert "Finishing position" in STATUS_HTML
    assert "Starting grid" in STATUS_HTML
    assert "Grid size" in STATUS_HTML
    assert 'id="grid-size"' in STATUS_HTML
    assert "formatRaceResultLine" in STATUS_HTML
    assert "runningSessionType" in STATUS_HTML
    start_block = STATUS_HTML.split('$("btn-start").addEventListener', 1)[1]
    start_body = start_block.split('$("btn-end").addEventListener', 1)[0]
    assert "opposition:" in start_body
    assert "grid_size:" in start_body
    assert "grid_position:" in start_body
    assert "finish_position" not in start_body
    end_block = STATUS_HTML.split('$("btn-end-confirm").addEventListener', 1)[1]
    assert "finish_position:" in end_block
    # Practice / Technique hide the race block.
    assert 'id="race-start-fields"' in STATUS_HTML
    assert "is-hidden" in STATUS_HTML


def test_review_enrich_and_views_include_race_result() -> None:
    enriched = enrich_session(
        {
            "session_id": "race1",
            "started_at": "2026-10-14T19:15:00+00:00",
            "track": "Spa",
            "car": "Porsche 911 GT3 R",
            "notes": "",
            "session_type": "r",
            "opposition": "h",
            "grid_size": "20",
            "grid_position": "4",
            "finish_position": "2",
            "status": "stopped",
        },
        [],
    )
    assert enriched["race_result"] == "Opposition: Hard · P4/20 → P2"
    dnf = enrich_session(
        {
            "session_id": "race2",
            "session_type": "r",
            "opposition": "",
            "grid_position": "4",
            "finish_position": "0",
        },
        [],
    )
    assert dnf["race_result"] == "P4 → DNF"
    sized = enrich_session(
        {
            "session_id": "race3",
            "session_type": "r",
            "grid_size": "20",
            "grid_position": "4",
            "finish_position": "2",
        },
        [],
    )
    assert sized["race_result"] == "P4/20 → P2"
    practice = enrich_session(
        {
            "session_id": "prac1",
            "session_type": "p",
            "opposition": "h",
            "grid_position": "4",
            "finish_position": "2",
        },
        [],
    )
    assert practice["race_result"] == ""
    assert "renderRaceResult" in REVIEW_HELPERS_JS


def test_grid_size_bounds_positions_when_set(tmp_path: Path) -> None:
    client = _client(tmp_path)
    too_big = client.post(
        "/api/sessions",
        json={"session_type": "r", "grid_size": 31},
    )
    assert too_big.status_code == 422

    over_grid = client.post(
        "/api/sessions",
        json={"session_type": "r", "grid_size": 20, "grid_position": 21},
    )
    assert over_grid.status_code == 422

    started = client.post(
        "/api/sessions",
        json={"session_type": "r", "grid_size": 20, "grid_position": 4},
    )
    assert started.status_code == 201
    sid = started.json()["session"]["session_id"]
    assert started.json()["session"]["grid_size"] == "20"

    over_finish = client.post(
        f"/api/sessions/{sid}/end",
        json={"finish_position": 21},
    )
    assert over_finish.status_code == 422
    still = client.get("/api/sessions/current").json()["session"]
    assert still["session_id"] == sid

    dnf = client.post(
        f"/api/sessions/{sid}/end",
        json={"finish_position": 0},
    )
    assert dnf.status_code == 200
    assert dnf.json()["session"]["finish_position"] == "0"
    assert dnf.json()["session"]["grid_size"] == "20"

    shrunk = client.post(
        "/api/sessions",
        json={"session_type": "r", "grid_size": 20, "grid_position": 8},
    )
    sid = shrunk.json()["session"]["session_id"]
    too_small = client.post(
        f"/api/sessions/{sid}/end",
        json={"grid_size": 6},
    )
    assert too_small.status_code == 422
    ended = client.post(f"/api/sessions/{sid}/end", json={"finish_position": 2})
    assert ended.status_code == 200
    assert ended.json()["session"]["grid_position"] == "8"
    assert "helpers.renderRaceResult(s)" in REVIEW_OVERVIEW_JS
    assert "helpers.renderRaceResult(s)" in REVIEW_PROGRESSION_JS
    assert "helpers.renderRaceResult(inspected)" in REVIEW_PROGRESSION_JS
    assert "helpers.renderRaceResult(s)" in REVIEW_STINTS_JS
