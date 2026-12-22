"""Smoke tests for Slice 1 session API (CSV + counters)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from ac_telemetry.api import create_app
from ac_telemetry.capture import CaptureService
from ac_telemetry.metrics import REGISTRY
from ac_telemetry.settings import load_settings
from ac_telemetry.store import SessionStore


def _client(tmp_path: Path) -> TestClient:
    settings = load_settings()
    settings.data_dir = tmp_path / "sessions"
    settings.backend = "mock"
    store = SessionStore(settings.data_dir)
    store.ensure()
    capture = CaptureService(settings=settings)
    app = create_app(settings, capture, store)
    return TestClient(app)


def test_session_lifecycle_and_history(tmp_path: Path) -> None:
    client = _client(tmp_path)

    empty = client.get("/api/sessions")
    assert empty.status_code == 200
    assert empty.json()["sessions"] == []
    assert empty.json()["current"] is None

    created = client.post(
        "/api/sessions",
        json={"track": "Monza", "car": "Ferrari 488 GT3", "notes": "wet"},
    )
    assert created.status_code == 201
    session = created.json()["session"]
    assert session["track"] == "Monza"
    assert session["car"] == "Ferrari 488 GT3"
    assert session["notes"] == "wet"
    assert session["status"] == "running"
    sid = session["session_id"]

    conflict = client.post("/api/sessions", json={"track": "Spa"})
    assert conflict.status_code == 409

    current = client.get("/api/sessions/current")
    assert current.json()["session"]["session_id"] == sid

    listed = client.get("/api/sessions")
    assert len(listed.json()["sessions"]) == 1

    ended = client.post(f"/api/sessions/{sid}/end")
    assert ended.status_code == 200
    assert ended.json()["session"]["status"] == "stopped"
    assert ended.json()["session"]["ended_at"]

    after = client.get("/api/sessions/current")
    assert after.json()["session"] is None

    # CSV on disk has track/car/notes/session_type columns
    csv_path = tmp_path / "sessions" / "sessions.csv"
    text = csv_path.read_text(encoding="utf-8")
    header = text.splitlines()[0]
    assert "track,car,notes,session_type" in header
    assert "Monza" in text
    assert created.json()["session"]["session_type"] == "p"


def test_session_create_race_flag_sets_session_type(tmp_path: Path) -> None:
    """POST /api/sessions race checkbox → session_type r/p on the session row."""
    client = _client(tmp_path)

    race = client.post(
        "/api/sessions",
        json={"track": "Monza", "car": "Ferrari", "notes": "", "race": True},
    )
    assert race.status_code == 201
    assert race.json()["session"]["session_type"] == "r"
    sid = race.json()["session"]["session_id"]
    assert client.post(f"/api/sessions/{sid}/end").status_code == 200

    practice = client.post(
        "/api/sessions",
        json={"track": "Spa", "car": "Porsche", "race": False},
    )
    assert practice.status_code == 201
    assert practice.json()["session"]["session_type"] == "p"

    csv_path = tmp_path / "sessions" / "sessions.csv"
    header = csv_path.read_text(encoding="utf-8").splitlines()[0]
    assert "session_type" in header.split(",")


def test_status_html_tyre_spelling_and_last_session_prefill() -> None:
    """Phone UI: British 'tyre' placeholder; car/track/race fields from newest /api/sessions."""
    from ac_telemetry.web import STATUS_HTML

    assert "tyre set" in STATUS_HTML
    assert "tire set" not in STATUS_HTML
    assert "prefillFromLastSession" in STATUS_HTML
    assert "prefillRaceFromLastSession" in STATUS_HTML
    assert "GET /api/sessions" in STATUS_HTML or "/api/sessions?limit=20" in STATUS_HTML
    # End Session must flush form values — empty-body end discarded mid-session edits.
    # Confirm button (not the opener) posts /end with track/car/notes.
    end_block = STATUS_HTML.split('$("btn-end-confirm").addEventListener', 1)[1]
    assert "/end" in end_block
    assert "JSON.stringify" in end_block
    assert 'track: $("track").value.trim()' in end_block
    assert 'car: $("car").value.trim()' in end_block
    assert "notes: notes" in end_block
    assert "notesWithDrivenLaps" in end_block


def test_status_html_session_type_radios_before_start() -> None:
    """Phone UI: Practice/Race/Technique radios; localStorage + session_type on start."""
    from ac_telemetry.web import STATUS_HTML

    assert 'role="radiogroup"' in STATUS_HTML
    assert "session-type-group" in STATUS_HTML
    assert "Practice" in STATUS_HTML
    assert "Race" in STATUS_HTML
    assert "Technique" in STATUS_HTML
    assert "ac_telemetry_session_type" in STATUS_HTML
    assert "localStorage" in STATUS_HTML
    assert "loadSessionTypeChoice" in STATUS_HTML
    assert "saveSessionTypeChoice" in STATUS_HTML
    start_block = STATUS_HTML.split('$("btn-start").addEventListener', 1)[1]
    start_body = start_block.split('$("btn-end").addEventListener', 1)[0]
    assert "session_type: selectedSessionType()" in start_body
    assert "openEndDialog" not in start_body
    assert "session-type-group" in STATUS_HTML.split('id="btn-start"', 1)[0]


def test_status_html_end_session_driven_laps_prompt() -> None:
    """Stop-session dialog: driven-laps stepper, shared picker, notes append."""
    from ac_telemetry.web import STATUS_HTML

    assert 'id="end-dialog"' in STATUS_HTML
    assert 'id="driven-laps"' in STATUS_HTML
    assert 'id="driven-laps-stepper"' in STATUS_HTML
    assert 'id="driven-laps-minus"' in STATUS_HTML
    assert 'id="driven-laps-plus"' in STATUS_HTML
    assert "Driven laps, tap to pick" in STATUS_HTML
    assert '<select id="driven-laps"' not in STATUS_HTML
    assert "Driven laps" in STATUS_HTML
    assert "Last recorded" in STATUS_HTML
    assert "notesWithDrivenLaps" in STATUS_HTML
    assert '"Driven laps: "' in STATUS_HTML or "'Driven laps: '" in STATUS_HTML
    assert "openEndDialog" in STATUS_HTML
    assert '$("btn-end").addEventListener' in STATUS_HTML
    assert '$("btn-end-confirm").addEventListener' in STATUS_HTML
    assert 'openGridPicker("driven")' in STATUS_HTML
    assert 'pickerKind === "driven"' in STATUS_HTML
    assert 'kind === "driven"' in STATUS_HTML
    assert "setDrivenLaps(recorded)" in STATUS_HTML
    # Opener shows the prompt; it must not post /end itself.
    opener = STATUS_HTML.split('$("btn-end").addEventListener', 1)[1]
    opener_body = opener.split('$("btn-end-confirm").addEventListener', 1)[0]
    assert "openEndDialog" in opener_body
    assert "/end" not in opener_body
    # Long stints need up to 99; picker range and preselect clamp share one constant.
    assert "const DRIVEN_LAPS_MAX = 99" in STATUS_HTML
    assert "DRIVEN_LAPS_MAX" in STATUS_HTML
    assert "Math.min(DRIVEN_LAPS_MAX," in STATUS_HTML
    assert "i <= 40" not in STATUS_HTML
    assert "Math.min(40," not in STATUS_HTML
    # Driven laps 0 stays 0; only Finish labels zero as DNF.
    picker = STATUS_HTML.split("function openGridPicker", 1)[1].split(
        "function closeGridPicker", 1
    )[0]
    assert 'isFinish && n === 0 ? "0 DNF"' in picker
    assert "isDriven && n === 0" not in picker
    assert "0 DNF" not in picker.split("isFinish && n === 0", 1)[0]
    # Overflow keeps the previous offset; opening must show the low lap numbers.
    assert "cells.scrollTop = 0" in picker
    # 0–99 is taller than a phone; cap the shared cell grid so 0 stays on screen.
    cells_css = STATUS_HTML.split(".grid-picker-cells {", 1)[1].split("}", 1)[0]
    assert "repeat(6, minmax(0, 1fr))" in cells_css
    assert "max-height: calc(100vh - 12rem)" in cells_css
    assert "overflow-y: auto" in cells_css
    assert "min-height: 3rem" in STATUS_HTML.split(".grid-picker-cells button {", 1)[1].split(
        "}", 1
    )[0]


def test_end_session_flushes_mid_session_track_car_notes(tmp_path: Path) -> None:
    """Edits made after Start must land on the stopped row / CSV (last wins)."""
    client = _client(tmp_path)

    created = client.post(
        "/api/sessions",
        json={"track": "Monza", "car": "Ferrari", "notes": "start notes"},
    )
    assert created.status_code == 201
    sid = created.json()["session"]["session_id"]

    ended = client.post(
        f"/api/sessions/{sid}/end",
        json={"track": "Spa", "car": "Porsche", "notes": "end notes"},
    )
    assert ended.status_code == 200
    session = ended.json()["session"]
    assert session["status"] == "stopped"
    assert session["track"] == "Spa"
    assert session["car"] == "Porsche"
    assert session["notes"] == "end notes"

    listed = client.get("/api/sessions")
    assert listed.json()["sessions"][0]["track"] == "Spa"
    assert listed.json()["sessions"][0]["car"] == "Porsche"
    assert listed.json()["sessions"][0]["notes"] == "end notes"

    got = client.get(f"/api/sessions/{sid}")
    assert got.json()["session"]["track"] == "Spa"

    csv_text = (tmp_path / "sessions" / "sessions.csv").read_text(encoding="utf-8")
    # Last data row wins: stopped row carries Spa/Porsche/end notes.
    last = [ln for ln in csv_text.splitlines() if ln and not ln.startswith("session_id")][
        -1
    ]
    assert "Spa" in last
    assert "Porsche" in last
    assert "end notes" in last


def test_end_without_body_keeps_start_metadata(tmp_path: Path) -> None:
    """Empty-body end stays backward-compatible (CLI / old clients)."""
    client = _client(tmp_path)
    created = client.post(
        "/api/sessions",
        json={"track": "Imola", "car": "Lambo", "notes": "keep"},
    )
    sid = created.json()["session"]["session_id"]
    ended = client.post(f"/api/sessions/{sid}/end")
    assert ended.status_code == 200
    assert ended.json()["session"]["track"] == "Imola"
    assert ended.json()["session"]["car"] == "Lambo"
    assert ended.json()["session"]["notes"] == "keep"


def test_patch_session_updates_running_metadata(tmp_path: Path) -> None:
    """Optional mid-session PATCH appends a CSV row; last row wins."""
    client = _client(tmp_path)
    created = client.post(
        "/api/sessions",
        json={"track": "Monza", "car": "Ferrari", "notes": ""},
    )
    sid = created.json()["session"]["session_id"]

    patched = client.patch(
        f"/api/sessions/{sid}",
        json={"track": "Nurburgring", "notes": "set 2"},
    )
    assert patched.status_code == 200
    assert patched.json()["session"]["track"] == "Nurburgring"
    assert patched.json()["session"]["car"] == "Ferrari"  # omitted → unchanged
    assert patched.json()["session"]["notes"] == "set 2"
    assert patched.json()["session"]["status"] == "running"

    current = client.get("/api/sessions/current")
    assert current.json()["session"]["track"] == "Nurburgring"

    missing = client.patch("/api/sessions/does-not-exist", json={"car": "X"})
    assert missing.status_code == 404

    ended = client.post(f"/api/sessions/{sid}/end")
    assert ended.status_code == 200
    assert ended.json()["session"]["track"] == "Nurburgring"
    assert ended.json()["session"]["notes"] == "set 2"


def test_list_sessions_newest_first_exposes_last_car_track(tmp_path: Path) -> None:
    """History order is the source for last-session car/track prefill."""
    import time

    client = _client(tmp_path)

    first = client.post(
        "/api/sessions",
        json={"track": "Monza", "car": "Ferrari 488 GT3"},
    )
    assert first.status_code == 201
    sid1 = first.json()["session"]["session_id"]
    assert client.post(f"/api/sessions/{sid1}/end").status_code == 200
    # started_at is second-precision ISO; wait so newest-first sort is stable.
    time.sleep(1.05)

    second = client.post(
        "/api/sessions",
        json={"track": "Spa", "car": "Porsche 911 GT3 R"},
    )
    assert second.status_code == 201
    sid2 = second.json()["session"]["session_id"]
    assert client.post(f"/api/sessions/{sid2}/end").status_code == 200

    listed = client.get("/api/sessions")
    assert listed.status_code == 200
    sessions = listed.json()["sessions"]
    assert len(sessions) == 2
    assert sessions[0]["track"] == "Spa"
    assert sessions[0]["car"] == "Porsche 911 GT3 R"
    assert sessions[0]["session_id"] == sid2


def test_metrics_include_session_counters(tmp_path: Path) -> None:
    # Fresh registry counters are process-global; just assert names exist after a start.
    client = _client(tmp_path)
    client.post("/api/sessions", json={"track": "Imola", "car": "Porsche"})
    body = client.get("/metrics").text
    assert "ac_telemetry_sessions_started_total" in body
    assert "ac_telemetry_sessions_ended_total" in body
    assert "ac_telemetry_sessions_open" in body
    # Silence unused import lint if any tooling complains
    assert REGISTRY is not None
