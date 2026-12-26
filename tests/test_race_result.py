"""Race opposition, grid, and finish: validation, CSV migrate, non-race blanks."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ac_telemetry.api import create_app
from ac_telemetry.capture import CaptureService
from ac_telemetry.settings import load_settings
from ac_telemetry.store import SESSION_FIELDS, RaceResultError, SessionStore
from ac_telemetry.store.race_result import (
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


def test_opposition_and_position_validation() -> None:
    assert normalize_opposition("") == ""
    assert normalize_opposition("H") == "h"
    assert normalize_opposition("hu") == "hu"
    with pytest.raises(RaceResultError):
        normalize_opposition("hard")
    with pytest.raises(RaceResultError):
        normalize_opposition("xx")

    assert normalize_grid_position(None) == ""
    assert normalize_grid_position(1) == "1"
    assert normalize_grid_position("16") == "16"
    with pytest.raises(RaceResultError):
        normalize_grid_position(0)
    with pytest.raises(RaceResultError):
        normalize_grid_position(17)

    assert normalize_finish_position(0) == "0"
    assert normalize_finish_position("16") == "16"
    with pytest.raises(RaceResultError):
        normalize_finish_position(-1)
    with pytest.raises(RaceResultError):
        normalize_finish_position(17)

    assert normalize_grid_size("") == ""
    assert normalize_grid_size(1) == "1"
    assert normalize_grid_size("16") == "16"
    with pytest.raises(RaceResultError):
        normalize_grid_size(0)
    with pytest.raises(RaceResultError):
        normalize_grid_size(17)
    assert normalize_grid_position(12, grid_size="12") == "12"
    with pytest.raises(RaceResultError):
        normalize_grid_position(13, grid_size="12")
    assert normalize_grid_position(16, grid_size="16") == "16"
    assert normalize_finish_position(0, grid_size="12") == "0"
    with pytest.raises(RaceResultError):
        normalize_finish_position(13, grid_size="12")


def test_format_race_result_line_omits_blanks_and_marks_dnf() -> None:
    assert (
        format_race_result_line(
            session_type="r",
            opposition="h",
            grid_position="4",
            finish_position="2",
        )
        == "Hard · P4 → P2"
    )
    assert (
        format_race_result_line(
            session_type="r",
            opposition="h",
            grid_position="4",
            finish_position="2",
            grid_size="16",
        )
        == "Hard · P4/16 → P2"
    )
    assert (
        format_race_result_line(
            session_type="r",
            opposition="",
            grid_position="4",
            finish_position="0",
        )
        == "P4 → DNF"
    )
    assert (
        format_race_result_line(
            session_type="r",
            opposition="vh",
            grid_position="",
            finish_position="",
        )
        == "Very Hard"
    )
    assert (
        format_race_result_line(
            session_type="p",
            opposition="h",
            grid_position="4",
            finish_position="2",
        )
        == ""
    )


def test_sessions_csv_migrates_new_columns_without_dropping_data(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "sessions"
    data_dir.mkdir()
    path = data_dir / "sessions.csv"
    legacy_fields = [f for f in SESSION_FIELDS if f not in (
        "opposition",
        "grid_position",
        "finish_position",
        "grid_size",
    )]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=legacy_fields)
        writer.writeheader()
        writer.writerow(
            {
                **{k: "" for k in legacy_fields},
                "session_id": "abc123def456",
                "started_at": "2026-10-14T19:15:00+00:00",
                "ended_at": "2026-10-14T19:40:00+00:00",
                "track": "Spa",
                "car": "Porsche 911 GT3 R",
                "notes": "night race",
                "session_type": "r",
                "status": "stopped",
            }
        )

    store = SessionStore(data_dir)
    store.ensure()
    header = path.read_text(encoding="utf-8").splitlines()[0]
    assert header.split(",") == SESSION_FIELDS
    row = store.get_session("abc123def456")
    assert row is not None
    assert row["track"] == "Spa"
    assert row["car"] == "Porsche 911 GT3 R"
    assert row["notes"] == "night race"
    assert row["session_type"] == "r"
    assert row["opposition"] == ""
    assert row["grid_position"] == ""
    assert row["finish_position"] == ""
    assert row["grid_size"] == ""


def test_sessions_csv_migrates_grid_size_onto_prior_race_columns(
    tmp_path: Path,
) -> None:
    """A file that already has opposition/grid/finish still gains grid_size."""
    data_dir = tmp_path / "sessions"
    data_dir.mkdir()
    path = data_dir / "sessions.csv"
    prior_fields = [f for f in SESSION_FIELDS if f != "grid_size"]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=prior_fields)
        writer.writeheader()
        writer.writerow(
            {
                **{k: "" for k in prior_fields},
                "session_id": "raceprior01",
                "started_at": "2026-10-14T19:15:00+00:00",
                "track": "Spa",
                "car": "Porsche",
                "session_type": "r",
                "status": "stopped",
                "opposition": "h",
                "grid_position": "4",
                "finish_position": "2",
            }
        )

    store = SessionStore(data_dir)
    store.ensure()
    header = path.read_text(encoding="utf-8").splitlines()[0]
    assert header.split(",") == SESSION_FIELDS
    row = store.get_session("raceprior01")
    assert row is not None
    assert row["opposition"] == "h"
    assert row["grid_position"] == "4"
    assert row["finish_position"] == "2"
    assert row["grid_size"] == ""


def test_race_start_end_persists_optional_result_fields(tmp_path: Path) -> None:
    client = _client(tmp_path)
    created = client.post(
        "/api/sessions",
        json={
            "track": "Spa",
            "car": "Porsche",
            "session_type": "r",
            "opposition": "h",
            "grid_position": 4,
            "grid_size": 16,
        },
    )
    assert created.status_code == 201
    session = created.json()["session"]
    assert session["opposition"] == "h"
    assert session["grid_position"] == "4"
    assert session["grid_size"] == "16"
    assert session["finish_position"] == ""
    sid = session["session_id"]

    ended = client.post(
        f"/api/sessions/{sid}/end",
        json={
            "track": "Spa",
            "car": "Porsche",
            "notes": "Driven laps: 8",
            "opposition": "vh",
            "grid_position": 5,
            "grid_size": 16,
            "finish_position": 2,
        },
    )
    assert ended.status_code == 200
    stopped = ended.json()["session"]
    assert stopped["opposition"] == "vh"
    assert stopped["grid_position"] == "5"
    assert stopped["grid_size"] == "16"
    assert stopped["finish_position"] == "2"

    dnf = client.post(
        "/api/sessions",
        json={"track": "Monza", "session_type": "r"},
    )
    assert dnf.status_code == 201
    dnf_id = dnf.json()["session"]["session_id"]
    dnf_end = client.post(
        f"/api/sessions/{dnf_id}/end",
        json={"finish_position": 0, "grid_position": 4},
    )
    assert dnf_end.status_code == 200
    assert dnf_end.json()["session"]["finish_position"] == "0"
    assert dnf_end.json()["session"]["grid_position"] == "4"


def test_non_race_sessions_store_blank_race_fields(tmp_path: Path) -> None:
    client = _client(tmp_path)
    for session_type in ("p", "t"):
        created = client.post(
            "/api/sessions",
            json={
                "track": "Imola",
                "car": "Ferrari",
                "session_type": session_type,
                "opposition": "h",
                "grid_position": 4,
                "grid_size": 16,
            },
        )
        assert created.status_code == 201
        session = created.json()["session"]
        assert session["session_type"] == session_type
        assert session["opposition"] == ""
        assert session["grid_position"] == ""
        assert session["finish_position"] == ""
        assert session["grid_size"] == ""
        sid = session["session_id"]
        ended = client.post(
            f"/api/sessions/{sid}/end",
            json={
                "opposition": "a",
                "grid_position": 2,
                "grid_size": 14,
                "finish_position": 1,
            },
        )
        assert ended.status_code == 200
        stopped = ended.json()["session"]
        assert stopped["opposition"] == ""
        assert stopped["grid_position"] == ""
        assert stopped["finish_position"] == ""
        assert stopped["grid_size"] == ""


def test_race_api_rejects_out_of_range_values(tmp_path: Path) -> None:
    client = _client(tmp_path)
    bad_grid = client.post(
        "/api/sessions",
        json={"session_type": "r", "grid_position": 17},
    )
    assert bad_grid.status_code == 400
    bad_opp = client.post(
        "/api/sessions",
        json={"session_type": "r", "opposition": "impossible"},
    )
    assert bad_opp.status_code == 400

    created = client.post("/api/sessions", json={"session_type": "r"})
    assert created.status_code == 201
    sid = created.json()["session"]["session_id"]
    bad_finish = client.post(
        f"/api/sessions/{sid}/end",
        json={"finish_position": 17},
    )
    assert bad_finish.status_code == 400
    still = client.get("/api/sessions/current")
    assert still.json()["session"]["session_id"] == sid
    ok = client.post(f"/api/sessions/{sid}/end", json={"finish_position": 0})
    assert ok.status_code == 200
    assert ok.json()["session"]["finish_position"] == "0"


def test_race_api_caps_places_when_grid_size_is_set(tmp_path: Path) -> None:
    client = _client(tmp_path)
    too_big = client.post(
        "/api/sessions",
        json={"session_type": "r", "grid_size": 12, "grid_position": 13},
    )
    assert too_big.status_code == 400
    size_range = client.post(
        "/api/sessions",
        json={"session_type": "r", "grid_size": 17},
    )
    assert size_range.status_code == 400

    created = client.post(
        "/api/sessions",
        json={"session_type": "r", "grid_size": 12, "grid_position": 4},
    )
    assert created.status_code == 201
    sid = created.json()["session"]["session_id"]
    over_finish = client.post(
        f"/api/sessions/{sid}/end",
        json={"finish_position": 13},
    )
    assert over_finish.status_code == 400
    still = client.get("/api/sessions/current")
    assert still.json()["session"]["session_id"] == sid
    ok = client.post(
        f"/api/sessions/{sid}/end",
        json={"finish_position": 0, "grid_size": 12},
    )
    assert ok.status_code == 200
    assert ok.json()["session"]["finish_position"] == "0"
    assert ok.json()["session"]["grid_size"] == "12"

    wide = client.post(
        "/api/sessions",
        json={"session_type": "r", "grid_size": 16, "grid_position": 16},
    )
    assert wide.status_code == 201
    wide_id = wide.json()["session"]["session_id"]
    wide_end = client.post(
        f"/api/sessions/{wide_id}/end",
        json={"finish_position": 16, "grid_size": 16},
    )
    assert wide_end.status_code == 200
    assert wide_end.json()["session"]["grid_position"] == "16"
    assert wide_end.json()["session"]["finish_position"] == "16"


def test_phone_html_has_opposition_slider_and_steppers() -> None:
    assert ">Opposition</label>" in STATUS_HTML or "for=\"opposition-slider\">Opposition" in STATUS_HTML
    assert 'id="opposition-slider"' in STATUS_HTML
    assert 'min="0"' in STATUS_HTML
    assert 'min="-1"' not in STATUS_HTML
    assert 'max="6"' in STATUS_HTML
    assert "Very Easy" in STATUS_HTML
    assert "Very Hard" in STATUS_HTML
    assert "Alien" in STATUS_HTML
    assert "Human" in STATUS_HTML
    assert 'id="grid-position"' in STATUS_HTML
    assert 'for="grid-position">Grid position' in STATUS_HTML
    assert 'for="grid-position">Starting grid' not in STATUS_HTML
    assert 'id="grid-size"' in STATUS_HTML
    assert "Grid size" in STATUS_HTML
    assert "opposition-clear" not in STATUS_HTML
    assert "grid-size-clear" not in STATUS_HTML
    assert "grid-picker-clear" not in STATUS_HTML
    assert 'id="finish-position"' in STATUS_HTML
    assert "0 (DNF)" in STATUS_HTML
    assert "DEFAULT_FINISH = 0" in STATUS_HTML
    assert "GRID_SIZE_MAX = 16" in STATUS_HTML
    assert "prefillRaceFromLastSession" in STATUS_HTML
    assert "raceFieldsTouched" in STATUS_HTML
    assert "raceStartPayload" in STATUS_HTML
    assert "raceEndPayload" in STATUS_HTML
    assert "onRaceSessionRendered" in STATUS_HTML
    assert "formatRaceResultLine" in STATUS_HTML
    assert 'parts.push("Opposition: " + label)' not in STATUS_HTML
    assert "if (label) parts.push(label);" in STATUS_HTML
    start_block = STATUS_HTML.split('$("btn-start").addEventListener', 1)[1]
    start_body = start_block.split('$("btn-end").addEventListener', 1)[0]
    assert "raceStartPayload()" in start_body
    end_block = STATUS_HTML.split('$("btn-end-confirm").addEventListener', 1)[1]
    assert "raceEndPayload()" in end_block


def test_review_payload_and_views_include_race_result() -> None:
    enriched = enrich_session(
        {
            "session_id": "race01",
            "started_at": "2026-10-14T19:15:00+00:00",
            "track": "Spa",
            "car": "Porsche",
            "notes": "",
            "session_type": "r",
            "status": "stopped",
            "opposition": "h",
            "grid_position": "4",
            "finish_position": "2",
            "grid_size": "16",
        },
        [],
    )
    assert enriched["race_result"] == "Hard · P4/16 → P2"
    assert "Opposition:" not in enriched["race_result"]
    assert enriched["grid_size"] == "16"
    practice = enrich_session(
        {
            "session_id": "prac01",
            "started_at": "2026-10-14T19:15:00+00:00",
            "track": "Spa",
            "car": "Porsche",
            "session_type": "p",
            "opposition": "h",
            "grid_position": "4",
            "finish_position": "2",
        },
        [],
    )
    assert practice["race_result"] == ""
    assert "renderRaceResultLine" in REVIEW_HELPERS_JS
    assert "renderRaceResultLine(s)" in REVIEW_HELPERS_JS
    assert "helpers.renderSessionCardBody(s, state)" in REVIEW_OVERVIEW_JS
    assert "helpers.renderSessionCardBody(s, state, { showCombo: false })" in REVIEW_PROGRESSION_JS
    assert "helpers.renderRaceResultLine(inspected)" not in REVIEW_PROGRESSION_JS
    assert "helpers.renderRaceResultLine(s)" in REVIEW_STINTS_JS
