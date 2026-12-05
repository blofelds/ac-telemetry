"""GET /api/sessions/suggestions: folding, dedupe, ordering, blanks."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from ac_telemetry.api import create_app
from ac_telemetry.capture import CaptureService
from ac_telemetry.settings import load_settings
from ac_telemetry.store import SessionStore, distinct_recent_values


def _client(tmp_path: Path) -> tuple[TestClient, SessionStore]:
    settings = load_settings()
    settings.data_dir = tmp_path / "sessions"
    settings.backend = "mock"
    store = SessionStore(settings.data_dir)
    store.ensure()
    capture = CaptureService(settings=settings)
    app = create_app(settings, capture, store)
    return TestClient(app), store


def test_distinct_recent_values_dedupe_and_order() -> None:
    """Case-insensitive dedupe prefers common spelling; order is newest-first."""
    sessions = [
        {"track": "spa"},  # newest
        {"track": "Spa"},
        {"track": "Monza"},
        {"track": "  "},
        {"track": ""},
        {"track": "Spa"},
        {"track": "monza"},
    ]
    assert distinct_recent_values(sessions, "track") == ["Spa", "Monza"]


def test_distinct_recent_values_tie_keeps_most_recent_spelling() -> None:
    """Equal counts keep the spelling from the more recent folded row."""
    sessions = [
        {"car": "ferrari"},  # newest, count 1
        {"car": "Ferrari"},  # older, count 1
    ]
    assert distinct_recent_values(sessions, "car") == ["ferrari"]


def test_suggestions_endpoint_folds_last_row_and_orders(tmp_path: Path) -> None:
    """Endpoint uses SessionStore folding (last row wins) and ignores blanks."""
    client, store = _client(tmp_path)

    empty = client.get("/api/sessions/suggestions")
    assert empty.status_code == 200
    assert empty.json() == {"tracks": [], "cars": []}

    first = client.post(
        "/api/sessions",
        json={"track": "Monza", "car": "Ferrari 488 GT3", "notes": ""},
    )
    assert first.status_code == 201
    sid1 = first.json()["session"]["session_id"]
    # Mid-session edit appends a CSV row; folded value must be Spa.
    patched = client.patch(
        f"/api/sessions/{sid1}",
        json={"track": "Spa", "car": ""},
    )
    assert patched.status_code == 200
    assert client.post(f"/api/sessions/{sid1}/end").status_code == 200
    time.sleep(1.05)

    second = client.post(
        "/api/sessions",
        json={"track": "  monza  ", "car": "Porsche 911 GT3 R"},
    )
    assert second.status_code == 201
    sid2 = second.json()["session"]["session_id"]
    assert client.post(f"/api/sessions/{sid2}/end").status_code == 200
    time.sleep(1.05)

    third = client.post(
        "/api/sessions",
        json={"track": "Spa", "car": "  "},
    )
    assert third.status_code == 201
    sid3 = third.json()["session"]["session_id"]
    assert client.post(f"/api/sessions/{sid3}/end").status_code == 200
    time.sleep(1.05)

    # Blank-only track session should not pollute suggestions.
    blank = client.post("/api/sessions", json={"track": "   ", "car": "   "})
    assert blank.status_code == 201
    sid4 = blank.json()["session"]["session_id"]
    assert client.post(f"/api/sessions/{sid4}/end").status_code == 200

    listed = store.list_sessions(limit=50)
    # Folded first session is Spa (patched), not Monza; blank car after patch.
    by_id = {row["session_id"]: row for row in listed}
    assert by_id[sid1]["track"] == "Spa"
    assert by_id[sid1]["car"] == ""
    assert by_id[sid4]["track"] == ""

    resp = client.get("/api/sessions/suggestions")
    assert resp.status_code == 200
    body = resp.json()
    # Newest non-blank track use: Spa (sid3), then monza (sid2); Spa wins spelling.
    assert body["tracks"] == ["Spa", "monza"]
    assert body["cars"] == ["Porsche 911 GT3 R"]


def test_suggestions_route_not_captured_as_session_id(tmp_path: Path) -> None:
    """Static /suggestions must not 404 as an unknown session id."""
    client, _store = _client(tmp_path)
    resp = client.get("/api/sessions/suggestions")
    assert resp.status_code == 200
    assert "tracks" in resp.json()
    assert "cars" in resp.json()
