"""Technique session type (t) — store, API, review, and phone radio semantics."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from ac_telemetry.api import create_app
from ac_telemetry.capture import CaptureService
from ac_telemetry.settings import load_settings
from ac_telemetry.store import (
    SESSION_TYPE_PRACTICE,
    SESSION_TYPE_RACE,
    SESSION_TYPE_TECHNIQUE,
    SessionStore,
    normalize_session_type,
)
from ac_telemetry.web import STATUS_HTML
from ac_telemetry.web.accuracy import ACCURACY_HELPER_HTML
from ac_telemetry.web.review import REVIEW_HTML
from ac_telemetry.web.review.comparisons import (
    build_activity_buckets,
    build_practice_vs_race,
)
from ac_telemetry.web.review.helpers_js import REVIEW_HELPERS_JS
from ac_telemetry.web.review.stats import enrich_session, filter_sessions, resolve_session_type
from ac_telemetry.web.review.view_activity_js import REVIEW_ACTIVITY_JS


def _client(tmp_path: Path) -> TestClient:
    settings = load_settings()
    settings.data_dir = tmp_path / "sessions"
    settings.backend = "mock"
    store = SessionStore(settings.data_dir)
    store.ensure()
    capture = CaptureService(settings=settings)
    app = create_app(settings, capture, store)
    return TestClient(app)


def test_normalize_session_type_accepts_technique_and_legacy_race() -> None:
    assert normalize_session_type("t") == SESSION_TYPE_TECHNIQUE
    assert normalize_session_type("technique") == SESSION_TYPE_TECHNIQUE
    assert normalize_session_type("T") == SESSION_TYPE_TECHNIQUE
    # Explicit type wins over a conflicting race flag.
    assert normalize_session_type("t", race=False) == SESSION_TYPE_TECHNIQUE
    assert normalize_session_type("r", race=False) == SESSION_TYPE_RACE
    # Legacy race bool when session_type is blank.
    assert normalize_session_type("", race=True) == SESSION_TYPE_RACE
    assert normalize_session_type(None, race=False) == SESSION_TYPE_PRACTICE
    assert normalize_session_type() == SESSION_TYPE_PRACTICE
    assert normalize_session_type("p") == SESSION_TYPE_PRACTICE
    assert normalize_session_type("r") == SESSION_TYPE_RACE


def test_api_session_type_t_and_backward_compatible_race(tmp_path: Path) -> None:
    client = _client(tmp_path)

    technique = client.post(
        "/api/sessions",
        json={"track": "Spa", "car": "Porsche", "session_type": "t"},
    )
    assert technique.status_code == 201
    assert technique.json()["session"]["session_type"] == "t"
    sid = technique.json()["session"]["session_id"]
    assert client.post(f"/api/sessions/{sid}/end").status_code == 200

    # Old clients that only send race still map to r/p.
    race = client.post(
        "/api/sessions",
        json={"track": "Monza", "car": "Ferrari", "race": True},
    )
    assert race.status_code == 201
    assert race.json()["session"]["session_type"] == "r"
    sid = race.json()["session"]["session_id"]
    assert client.post(f"/api/sessions/{sid}/end").status_code == 200

    practice = client.post(
        "/api/sessions",
        json={"track": "Brands", "car": "Audi", "race": False},
    )
    assert practice.status_code == 201
    assert practice.json()["session"]["session_type"] == "p"


def test_resolve_and_filter_treat_technique_as_own_type() -> None:
    assert resolve_session_type({"session_type": "t"}) == (SESSION_TYPE_TECHNIQUE, False)
    assert resolve_session_type({"session_type": "technique"}) == (
        SESSION_TYPE_TECHNIQUE,
        False,
    )
    # Unknown values still legacy-practice; t must not fall through there.
    assert resolve_session_type({"session_type": "x"}) == (SESSION_TYPE_PRACTICE, True)

    practice = enrich_session(
        {
            "session_id": "sp",
            "started_at": "2026-10-14T19:00:00+00:00",
            "track": "Spa",
            "car": "Porsche",
            "notes": "",
            "status": "stopped",
            "session_type": "p",
        },
        [
            {
                "lap_number": "1",
                "lap_time_ms": "95000",
                "lap_time": "1:35.000",
                "note": "",
                "recorded_at": "",
                "source": "mock",
            }
        ],
    )
    race = enrich_session(
        {
            "session_id": "sr",
            "started_at": "2026-10-14T20:00:00+00:00",
            "track": "Spa",
            "car": "Porsche",
            "notes": "",
            "status": "stopped",
            "session_type": "r",
        },
        [
            {
                "lap_number": "1",
                "lap_time_ms": "96000",
                "lap_time": "1:36.000",
                "note": "",
                "recorded_at": "",
                "source": "mock",
            }
        ],
    )
    technique = enrich_session(
        {
            "session_id": "st",
            "started_at": "2026-10-14T21:00:00+00:00",
            "track": "Spa",
            "car": "Porsche",
            "notes": "",
            "status": "stopped",
            "session_type": "t",
        },
        [
            {
                "lap_number": "1",
                "lap_time_ms": "97000",
                "lap_time": "1:37.000",
                "note": "",
                "recorded_at": "",
                "source": "mock",
            },
            {
                "lap_number": "2",
                "lap_time_ms": "97100",
                "lap_time": "1:37.100",
                "note": "",
                "recorded_at": "",
                "source": "mock",
            },
        ],
    )
    assert technique["effective_type"] == SESSION_TYPE_TECHNIQUE

    filtered = filter_sessions(
        [practice, race, technique],
        session_type="t",
        hide_empty=False,
    )
    assert [s["session_id"] for s in filtered] == ["st"]

    activity = build_activity_buckets([practice, race, technique])
    assert activity["practice_total_laps"] == 1
    assert activity["race_total_laps"] == 1
    assert activity["technique_total_laps"] == 2
    assert activity["weeks"][0]["technique_laps"] == 2

    # Technique must not appear in Practice vs Race combos.
    pvr = build_practice_vs_race([practice, race, technique])
    assert len(pvr) == 1
    assert pvr[0]["practice_sessions"] == 1
    assert pvr[0]["race_sessions"] == 1


def test_phone_session_type_radio_group_markup_and_semantics() -> None:
    assert 'role="radiogroup"' in STATUS_HTML
    assert 'id="session-type-group"' in STATUS_HTML
    assert 'name="session-type"' in STATUS_HTML
    assert 'id="session-type-p"' in STATUS_HTML
    assert 'id="session-type-r"' in STATUS_HTML
    assert 'id="session-type-t"' in STATUS_HTML
    assert "Practice" in STATUS_HTML
    assert "Technique" in STATUS_HTML
    assert "session-type-row" in STATUS_HTML
    assert "min-height: 48px" in STATUS_HTML
    assert "ac_telemetry_session_type" in STATUS_HTML
    assert "loadSessionTypeChoice" in STATUS_HTML
    assert "saveSessionTypeChoice" in STATUS_HTML
    assert "selectedSessionType" in STATUS_HTML
    # Default Practice checked; start posts session_type, not race bool.
    assert 'value="p" checked' in STATUS_HTML
    start_block = STATUS_HTML.split('$("btn-start").addEventListener', 1)[1]
    start_body = start_block.split('$("btn-end").addEventListener', 1)[0]
    assert "session_type: selectedSessionType()" in start_body
    assert 'race: $("race").checked' not in start_body
    assert 'id="race"' not in STATUS_HTML
    assert "race-check" not in STATUS_HTML
    # Whole-row labels wrap the native radio inputs.
    assert 'for="session-type-p"' in STATUS_HTML
    assert 'for="session-type-r"' in STATUS_HTML
    assert 'for="session-type-t"' in STATUS_HTML
    # Order: Practice, Race, Technique (within the radiogroup markup).
    group = STATUS_HTML.split('id="session-type-group"', 1)[1].split("</div>", 1)[0]
    p_idx = group.index('id="session-type-p"')
    r_idx = group.index('id="session-type-r"')
    t_idx = group.index('id="session-type-t"')
    assert p_idx < r_idx < t_idx
    assert group.index("Practice") < group.index("Race") < group.index("Technique")


def test_review_and_surfaces_show_technique_without_code_suffix() -> None:
    assert 'data-type="t">Technique</button>' in REVIEW_HTML
    assert "Technique (t)" not in REVIEW_HTML
    assert "Technique (T)" not in REVIEW_HTML
    assert "sessionTypeLabel" in REVIEW_HELPERS_JS
    assert 'effectiveType === "t"' in REVIEW_HELPERS_JS or '=== "t"' in REVIEW_HELPERS_JS
    assert 'name: "Technique"' in REVIEW_ACTIVITY_JS
    assert "pill-type.technique" in REVIEW_HTML or "technique" in REVIEW_HELPERS_JS
    assert "Technique" in STATUS_HTML
    assert "sessionTypeWord" in ACCURACY_HELPER_HTML
    assert 'value === "t"' in ACCURACY_HELPER_HTML
    for blob in (STATUS_HTML, ACCURACY_HELPER_HTML, REVIEW_HTML, REVIEW_HELPERS_JS):
        assert "Technique (t)" not in blob
        assert "Practice (p)" not in blob
        assert "Race (r)" not in blob
