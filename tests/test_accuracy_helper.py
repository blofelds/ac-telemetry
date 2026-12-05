"""GT eyeballing helper — crops, confirm API, stint CSV note/times."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ac_telemetry.accuracy.helper import (
    GT_CONFIRMED_NOTE,
    detect_gt_confirmed,
    resolve_roi_file,
    select_display_crops,
)
from ac_telemetry.accuracy.paths import (
    gt_draft_path,
    gt_path,
    laps_written_path,
    session_dir,
)
from ac_telemetry.accuracy.score import load_laps_written
from ac_telemetry.api import create_app
from ac_telemetry.capture import CaptureService
from ac_telemetry.settings import load_settings
from ac_telemetry.store import LapStore, SessionStore
from ac_telemetry.store.laps import LAP_FIELDS


def test_detect_gt_confirmed_via_files_or_csv_note(tmp_path: Path) -> None:
    data_dir = tmp_path / "sessions"
    sid = "sess-confirm"
    sdir = session_dir(data_dir, sid, subdir="accuracy")
    sdir.mkdir(parents=True)

    empty = detect_gt_confirmed(data_dir=data_dir, session_id=sid, subdir="accuracy")
    assert empty == {"session_id": sid, "gt_confirmed": False, "via": []}

    gt_path(sdir).write_text(
        json.dumps({"laps": ["1:07.717"]}) + "\n", encoding="utf-8"
    )
    via_gt = detect_gt_confirmed(data_dir=data_dir, session_id=sid, subdir="accuracy")
    assert via_gt["gt_confirmed"] is True
    assert via_gt["via"] == ["gt.json"]

    gt_path(sdir).unlink()
    gt_draft_path(sdir).write_text(
        json.dumps({"laps": ["1:07.717"]}) + "\n", encoding="utf-8"
    )
    via_draft = detect_gt_confirmed(
        data_dir=data_dir, session_id=sid, subdir="accuracy"
    )
    assert via_draft["via"] == ["gt_draft.json"]

    gt_draft_path(sdir).unlink()
    store = LapStore(data_dir)
    store.ensure()
    store.append_lap(
        {
            "session_id": sid,
            "lap_number": 1,
            "lap_time": "1:07.717",
            "lap_time_ms": 67_717,
            "source": "mock",
            "raw_text": "1:07.717",
            "note": GT_CONFIRMED_NOTE,
        }
    )
    via_csv = detect_gt_confirmed(
        data_dir=data_dir, session_id=sid, lap_store=store, subdir="accuracy"
    )
    assert via_csv["via"] == ["laps.csv"]


def test_select_display_crops_first_and_last() -> None:
    frames = [{"seq": i} for i in (1, 2, 3)]
    picked = select_display_crops(frames, max_display=2)
    assert [f["seq"] for f in picked] == [1, 3]


def test_select_display_crops_when_only_two() -> None:
    frames = [{"seq": 1}, {"seq": 2}]
    assert select_display_crops(frames, max_display=2) == frames


def test_lap_store_note_column_migration(tmp_path: Path) -> None:
    data_dir = tmp_path / "sessions"
    data_dir.mkdir(parents=True)
    legacy = data_dir / "laps.csv"
    legacy.write_text(
        "session_id,lap_number,lap_time,lap_time_ms,recorded_at,source,raw_text\n"
        "s1,1,1:07.717,67717,2026-01-01T00:00:00+00:00,mock,1:07.717\n",
        encoding="utf-8",
    )
    store = LapStore(data_dir)
    store.ensure()
    header = legacy.read_text(encoding="utf-8").splitlines()[0]
    assert header.split(",") == LAP_FIELDS
    assert "session_type" not in header.split(",")
    rows = store.list_laps(session_id="s1", limit=10)
    assert rows[0]["lap_time"] == "1:07.717"
    assert rows[0].get("note", "") == ""
    assert "session_type" not in rows[0]


def test_legacy_laps_written_with_session_type_loads_on_reconfirm(
    tmp_path: Path,
) -> None:
    """Frozen legacy laps_written.csv with session_type still scores and stays intact."""
    client, _store, lap_store, data_dir = _enabled_client(tmp_path)
    created = client.post(
        "/api/sessions",
        json={"track": "Monza", "car": "Test", "race": True},
    )
    assert created.status_code == 201
    sid = created.json()["session"]["session_id"]
    client.post("/api/sessions/current/end")

    sdir = session_dir(data_dir, sid, subdir="accuracy")
    sdir.mkdir(parents=True)
    frozen = laps_written_path(sdir)
    legacy_written = (
        "session_id,session_type,lap_number,lap_time,lap_time_ms,recorded_at,source,raw_text,note\n"
        f"{sid},r,1,1:07.717,67717,2026-11-22T12:00:00+00:00,mock,1:07.717,\n"
    )
    frozen.write_text(legacy_written, encoding="utf-8")

    resp = client.post(
        f"/api/accuracy/sessions/{sid}/gt/confirm",
        json={
            "laps": [{"lap_time": "1:07.717", "csv_lap_number": 1, "mark": "normal"}],
            "score": True,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["laps_written_frozen"] is False
    assert body["score"]["csv_source"] == "laps_written.csv"
    assert body["score"]["write_pct"] == 100.0
    assert frozen.read_text(encoding="utf-8") == legacy_written

    customer_header = (data_dir / "laps.csv").read_text(encoding="utf-8").splitlines()[0]
    assert customer_header.split(",") == LAP_FIELDS
    assert "session_type" not in customer_header.split(",")
    customer_rows = lap_store.list_laps(session_id=sid, limit=10)
    assert len(customer_rows) == 1
    assert "session_type" not in customer_rows[0]
    assert customer_rows[0]["lap_time"] == "1:07.717"


def test_build_gt_customer_rows_omits_session_type() -> None:
    """Confirm rewrite builds contiguous GT rows without a per-lap session_type."""
    from ac_telemetry.accuracy.helper import build_gt_customer_rows
    from ac_telemetry.accuracy.score import load_gt_list

    ocr = [
        {
            "session_id": "race1",
            "session_type": "r",
            "lap_number": "1",
            "lap_time": "1:00.000",
            "lap_time_ms": "60000",
            "recorded_at": "2026-10-11T12:00:00+00:00",
            "source": "mock",
            "raw_text": "1:00.000",
            "note": "",
        },
        {
            "session_id": "race1",
            "session_type": "r",
            "lap_number": "2",
            "lap_time": "1:01.000",
            "lap_time_ms": "61000",
            "recorded_at": "2026-10-11T12:01:00+00:00",
            "source": "mock",
            "raw_text": "1:01.000",
            "note": "",
        },
    ]
    gt = load_gt_list(
        [
            {"lap_time": "1:00.000", "mark": "normal", "csv_lap_number": 1},
            {"lap_time": "1:00.500", "mark": "skip"},
            {"lap_time": "1:01.000", "mark": "normal", "csv_lap_number": 2},
        ]
    )
    rows = build_gt_customer_rows(
        session_id="race1", gt_laps=gt, ocr_chrono=ocr, note=GT_CONFIRMED_NOTE
    )
    assert len(rows) == 3
    assert all("session_type" not in r for r in rows)
    assert rows[1]["source"] == "gt_skip"


def test_lap_store_update_session_laps_note_and_times(tmp_path: Path) -> None:
    store = LapStore(tmp_path / "sessions")
    store.ensure()
    store.append_lap(
        {
            "session_id": "s1",
            "lap_number": 1,
            "lap_time": "1:07.717",
            "lap_time_ms": 67_717,
            "source": "mock",
            "raw_text": "1:07.717",
        }
    )
    store.append_lap(
        {
            "session_id": "s1",
            "lap_number": 2,
            "lap_time": "1:08.100",
            "lap_time_ms": 68_100,
            "source": "mock",
            "raw_text": "1:08.100",
        }
    )
    store.append_lap(
        {
            "session_id": "other",
            "lap_number": 1,
            "lap_time": "2:00.000",
            "lap_time_ms": 120_000,
            "source": "mock",
            "raw_text": "2:00.000",
        }
    )
    result = store.update_session_laps(
        "s1",
        note=GT_CONFIRMED_NOTE,
        lap_updates=[
            {"lap_number": 1, "lap_time": "1:07.800"},
            {"lap_number": 2, "lap_time": "1:08.100"},
        ],
    )
    assert result["updated"] == 2
    assert result["times_changed"] == 1
    s1 = list(reversed(store.list_laps(session_id="s1", limit=10)))
    assert [r["note"] for r in s1] == [GT_CONFIRMED_NOTE, GT_CONFIRMED_NOTE]
    assert s1[0]["lap_time"] == "1:07.800"
    assert s1[0]["lap_time_ms"] == "67800"
    assert s1[1]["lap_time"] == "1:08.100"
    other = store.list_laps(session_id="other", limit=5)[0]
    assert other.get("note", "") == ""
    assert other["lap_time"] == "2:00.000"


def _enabled_client(tmp_path: Path) -> tuple[TestClient, SessionStore, LapStore, Path]:
    from ac_telemetry.accuracy import maybe_accuracy_session

    settings = load_settings()
    settings.data_dir = tmp_path / "sessions"
    settings.backend = "mock"
    settings.accuracy.enabled = True
    settings.accuracy.roi_tee = False
    settings.accuracy.ocr_log = True
    settings.accuracy.with_session = False

    store = SessionStore(settings.data_dir)
    store.ensure()
    lap_store = LapStore(settings.data_dir)
    lap_store.ensure()
    capture = CaptureService(settings=settings)
    accuracy = maybe_accuracy_session(settings.accuracy, settings.data_dir)
    assert accuracy is not None
    app = create_app(
        settings,
        capture,
        store,
        lap_store=lap_store,
        accuracy=accuracy,
    )
    return TestClient(app), store, lap_store, settings.data_dir


def test_helper_routes_404_when_disabled(tmp_path: Path) -> None:
    settings = load_settings()
    settings.data_dir = tmp_path / "sessions"
    settings.backend = "mock"
    settings.accuracy.enabled = False
    store = SessionStore(settings.data_dir)
    store.ensure()
    capture = CaptureService(settings=settings)
    app = create_app(settings, capture, store, accuracy=None)
    client = TestClient(app)
    assert client.get("/accuracy").status_code == 404
    assert client.get("/api/accuracy/sessions/x/helper").status_code == 404


def test_helper_page_and_confirm(tmp_path: Path) -> None:
    client, store, lap_store, data_dir = _enabled_client(tmp_path)
    created = client.post(
        "/api/sessions",
        json={
            "track": "Monza",
            "car": "Test",
            "notes": "Soft tyre set, cool evening",
        },
    )
    assert created.status_code == 201
    sid = created.json()["session"]["session_id"]
    client.post("/api/sessions/current/end")

    lap_store.append_lap(
        {
            "session_id": sid,
            "lap_number": 1,
            "lap_time": "1:07.717",
            "lap_time_ms": 67_717,
            "source": "mock",
            "raw_text": "1:07.717",
        }
    )
    lap_store.append_lap(
        {
            "session_id": sid,
            "lap_number": 2,
            "lap_time": "1:08.200",
            "lap_time_ms": 68_200,
            "source": "mock",
            "raw_text": "1:08.200",
        }
    )

    # Tee artefacts: three frames in one hold → helper shows first+last.
    sdir = session_dir(data_dir, sid, subdir="accuracy")
    roi = sdir / "roi"
    roi.mkdir(parents=True)
    manifest_lines = []
    for seq, mono in ((1, 100), (2, 200), (3, 300)):
        name = f"{seq:06d}_{mono}.jpg"
        (roi / name).write_bytes(b"\xff\xd8\xff\xd9")  # minimal JPEG marker
        manifest_lines.append(
            json.dumps(
                {
                    "seq": seq,
                    "session_id": sid,
                    "mono_s": mono / 1000.0,
                    "wall_s": 1000.0 + seq,
                    "ok": True,
                    "text": "1:07.717",
                    "lap_time_ms": 67_717,
                    "path": f"roi/{name}",
                }
            )
        )
    # Second hold for lap 2 (two frames only).
    for seq, mono in ((4, 400), (5, 500)):
        name = f"{seq:06d}_{mono}.jpg"
        (roi / name).write_bytes(b"\xff\xd8\xff\xd9")
        manifest_lines.append(
            json.dumps(
                {
                    "seq": seq,
                    "session_id": sid,
                    "mono_s": mono / 1000.0,
                    "wall_s": 2000.0 + seq,
                    "ok": True,
                    "text": "1:08.200",
                    "lap_time_ms": 68_200,
                    "path": f"roi/{name}",
                }
            )
        )
    (sdir / "roi_manifest.jsonl").write_text(
        "\n".join(manifest_lines) + "\n", encoding="utf-8"
    )

    page = client.get("/accuracy")
    assert page.status_code == 200
    assert "GT eyeball" in page.text
    # True 2× of native tee height (~17px → 34px); not the unused 112px cap.
    assert "height: 34px; width: auto" in page.text
    assert "height: 112px" not in page.text
    assert "min-height: 112px" not in page.text
    assert "max-height: 112px" not in page.text
    assert "GT confirmed" in page.text
    assert "GT not confirmed" in page.text
    assert 'id="session-notes"' in page.text
    assert "Session notes" in page.text
    assert "function setSessionNotes" in page.text

    page_sid = client.get(f"/accuracy/{sid}")
    assert page_sid.status_code == 200

    before = detect_gt_confirmed(
        data_dir=data_dir, session_id=sid, lap_store=lap_store, subdir="accuracy"
    )
    assert before["gt_confirmed"] is False
    assert before["via"] == []

    status = client.get("/api/accuracy/sessions/gt-status")
    assert status.status_code == 200
    assert status.json()["sessions"][sid]["gt_confirmed"] is False

    helper = client.get(f"/api/accuracy/sessions/{sid}/helper")
    assert helper.status_code == 200
    body = helper.json()
    assert body["session_id"] == sid
    assert body["gt_confirmed"] is False
    assert body["gt_confirmed_via"] == []
    assert body["session_notes"] == "Soft tyre set, cool evening"
    assert len(body["laps"]) == 2
    assert len(body["laps"][0]["crops"]) == 2
    assert body["laps"][0]["crops"][0]["seq"] == 1
    assert body["laps"][0]["crops"][1]["seq"] == 3
    assert len(body["laps"][1]["crops"]) == 2
    assert body["laps"][1]["crops"][0]["seq"] == 4
    assert body["laps"][1]["crops"][1]["seq"] == 5

    crop = client.get(body["laps"][0]["crops"][0]["url"])
    assert crop.status_code == 200
    assert crop.headers["content-type"].startswith("image/jpeg")

    # Non-JPEG / unsafe names rejected (URL normalizers may collapse "../").
    assert (
        client.get(f"/api/accuracy/sessions/{sid}/roi/not-a-jpeg.png").status_code
        == 400
    )
    with pytest.raises(ValueError):
        resolve_roi_file(
            data_dir=data_dir,
            session_id=sid,
            filename="../gt.json",
            subdir="accuracy",
        )

    confirmed = client.post(
        f"/api/accuracy/sessions/{sid}/gt/confirm",
        json={
            "laps": [
                {
                    "lap_time": "1:07.800",
                    "csv_lap_number": 1,
                    "note": "gt_confirmed",
                    "mark": "normal",
                },
                {
                    "lap_time": "1:08.200",
                    "csv_lap_number": 2,
                    "mark": "normal",
                },
            ],
            "score": True,
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    payload = confirmed.json()
    assert payload["ok"] is True
    assert payload["csv_laps_updated"] == 2
    assert payload["csv_note"] == GT_CONFIRMED_NOTE
    assert payload["laps_written_frozen"] is True
    # write% vs frozen OCR: lap1 corrected (miss) + lap2 exact (match) → 50%.
    assert payload["score"]["write_pct"] == 50.0
    assert payload["score"]["write_matches"] == 1
    assert payload["score"]["csv_source"] == "laps_written.csv"

    draft = gt_draft_path(sdir)
    gt = gt_path(sdir)
    written = laps_written_path(sdir)
    assert draft.is_file()
    assert gt.is_file()
    assert written.is_file()
    draft_data = json.loads(draft.read_text(encoding="utf-8"))
    assert draft_data["laps"][0]["lap_time"] == "1:07.800"
    assert draft_data["laps"][0]["mark"] == "normal"

    # Customer CSV is GT times; frozen written keeps OCR-as-written strings.
    chrono = list(reversed(lap_store.list_laps(session_id=sid, limit=10)))
    assert all(r["note"] == GT_CONFIRMED_NOTE for r in chrono)
    assert chrono[0]["lap_time"] == "1:07.800"
    assert chrono[0]["lap_time_ms"] == "67800"
    assert chrono[1]["lap_time"] == "1:08.200"
    frozen = list(reversed(load_laps_written(sdir) or []))
    assert frozen[0]["lap_time"] == "1:07.717"
    assert frozen[1]["lap_time"] == "1:08.200"

    after = detect_gt_confirmed(
        data_dir=data_dir, session_id=sid, lap_store=lap_store, subdir="accuracy"
    )
    assert after["gt_confirmed"] is True
    assert "gt.json" in after["via"]
    assert "gt_draft.json" in after["via"]
    assert "laps.csv" in after["via"]

    helper_after = client.get(f"/api/accuracy/sessions/{sid}/helper")
    assert helper_after.status_code == 200
    assert helper_after.json()["gt_confirmed"] is True
    assert "gt.json" in helper_after.json()["gt_confirmed_via"]

    status_after = client.get(f"/api/accuracy/sessions/gt-status?session_id={sid}")
    assert status_after.status_code == 200
    assert status_after.json()["sessions"][sid]["gt_confirmed"] is True

    # Phone History / dossier expose the GT confirmed flag from customer CSV notes.
    sessions = client.get("/api/sessions?limit=20")
    assert sessions.status_code == 200
    row = next(s for s in sessions.json()["sessions"] if s["session_id"] == sid)
    assert row["gt_confirmed"] is True
    summary = client.get(f"/api/sessions/{sid}/summary")
    assert summary.status_code == 200
    assert summary.json()["summary"]["gt_confirmed"] is True


def test_helper_confirm_persists_double_and_skip(tmp_path: Path) -> None:
    client, store, lap_store, data_dir = _enabled_client(tmp_path)
    created = client.post(
        "/api/sessions", json={"track": "Monza", "car": "Test", "notes": ""}
    )
    assert created.status_code == 201
    sid = created.json()["session"]["session_id"]
    client.post("/api/sessions/current/end")

    lap_store.append_lap(
        {
            "session_id": sid,
            "lap_number": 1,
            "lap_time": "1:07.717",
            "lap_time_ms": 67_717,
            "source": "mock",
            "raw_text": "1:07.717",
        }
    )
    lap_store.append_lap(
        {
            "session_id": sid,
            "lap_number": 2,
            "lap_time": "1:07.727",
            "lap_time_ms": 67_727,
            "source": "mock",
            "raw_text": "1:07.727",
        }
    )
    lap_store.append_lap(
        {
            "session_id": sid,
            "lap_number": 3,
            "lap_time": "1:08.200",
            "lap_time_ms": 68_200,
            "source": "mock",
            "raw_text": "1:08.200",
        }
    )

    page = client.get("/accuracy")
    assert page.status_code == 200
    assert "mark double/skip" in page.text
    assert "Add skip lap" not in page.text
    assert "id=\"add-skip\"" not in page.text
    assert "function addSkipLap" not in page.text
    assert "Insert skip after" in page.text
    assert "function insertSkipAfter" in page.text
    assert "CSV-backed row — use Insert skip after" in page.text
    # Skip mark is disabled on CSV-backed rows; doubles stay for false extras.
    assert "if (mark === \"skip\" && hasCsvLap(pageLaps[idx])) return;" in page.text

    helper = client.get(f"/api/accuracy/sessions/{sid}/helper")
    assert helper.status_code == 200
    assert helper.json()["marks"] == ["normal", "double", "skip"]
    assert helper.json()["session_notes"] == ""

    confirmed = client.post(
        f"/api/accuracy/sessions/{sid}/gt/confirm",
        json={
            "laps": [
                {
                    "lap_time": "1:07.717",
                    "csv_lap_number": 1,
                    "mark": "normal",
                },
                {
                    "lap_time": "1:07.727",
                    "csv_lap_number": 2,
                    "mark": "double",
                },
                {
                    "lap_time": "1:07.900",
                    "mark": "skip",
                },
                {
                    "lap_time": "1:08.200",
                    "csv_lap_number": 3,
                    "mark": "normal",
                },
            ],
            "score": True,
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    payload = confirmed.json()
    assert payload["gt_doubles"] == 1
    assert payload["gt_skips"] == 1
    assert payload["score"]["write_matches"] == 2
    assert payload["score"]["write_misses"] == 1
    assert payload["score"]["write_extras"] == 0
    assert payload["score"]["write_doubles"] == 1
    assert payload["score"]["csv_source"] == "laps_written.csv"
    # 2 matches / 3 scoring GT (2 normal + 1 skip)
    assert payload["score"]["write_pct"] == round(100.0 * 2 / 3, 2)

    sdir = session_dir(data_dir, sid, subdir="accuracy")
    draft = json.loads(gt_draft_path(sdir).read_text(encoding="utf-8"))
    gt = json.loads(gt_path(sdir).read_text(encoding="utf-8"))
    assert [lap["mark"] for lap in draft["laps"]] == [
        "normal",
        "double",
        "skip",
        "normal",
    ]
    assert [lap["mark"] for lap in gt["laps"]] == [
        "normal",
        "double",
        "skip",
        "normal",
    ]
    assert draft["laps"][1]["csv_lap_number"] == 2
    assert "csv_lap_number" not in draft["laps"][2]

    # Customer CSV: contiguous GT (drop double, insert skip); written keeps 3 OCR rows.
    customer = list(reversed(lap_store.list_laps(session_id=sid, limit=10)))
    assert [r["lap_number"] for r in customer] == ["1", "2", "3"]
    assert [r["lap_time"] for r in customer] == [
        "1:07.717",
        "1:07.900",
        "1:08.200",
    ]
    assert customer[1]["recorded_at"] == ""
    assert customer[1]["source"] == "gt_skip"
    assert all(r["note"] == GT_CONFIRMED_NOTE for r in customer)
    frozen = list(reversed(load_laps_written(sdir) or []))
    assert len(frozen) == 3
    assert [r["lap_time"] for r in frozen] == [
        "1:07.717",
        "1:07.727",
        "1:08.200",
    ]

    # Re-load helper: marks + skip row restored from draft vs frozen OCR.
    helper2 = client.get(f"/api/accuracy/sessions/{sid}/helper")
    assert helper2.status_code == 200
    marks = [lap["mark"] for lap in helper2.json()["laps"]]
    assert marks == ["normal", "double", "skip", "normal"]
    assert helper2.json()["laps"][2]["lap_time"] == "1:07.900"


def _mirror_make_skip_lap() -> dict:
    """Mirror accuracy helper JS ``makeSkipLap`` row shape."""
    return {
        "lap_time": "",
        "mark": "skip",
        "csv_lap_number": None,
        "crops": [],
        "note": "skip — on-screen, no CSV",
    }


def _mirror_insert_skip_after(laps: list[dict], idx: int) -> list[dict]:
    """Mirror accuracy helper JS ``insertSkipAfter`` placement (not append-only)."""
    if idx < 0 or idx >= len(laps):
        return list(laps)
    out = list(laps)
    out.insert(idx + 1, _mirror_make_skip_lap())
    return out


def _mirror_confirm_payload(laps: list[dict]) -> list[dict]:
    """Mirror accuracy helper JS ``confirmGt`` body rules (order + skip strips CSV)."""
    payload: list[dict] = []
    for lap in laps:
        mark = lap.get("mark") or "normal"
        if mark not in ("double", "skip"):
            mark = "normal"
        body: dict = {
            "lap_time": (lap.get("lap_time") or "").strip(),
            "mark": mark,
            "note": (
                "gt_double"
                if mark == "double"
                else "skip — on-screen, no CSV"
                if mark == "skip"
                else "gt_confirmed"
            ),
        }
        csv_n = lap.get("csv_lap_number")
        if csv_n is not None and csv_n != "" and mark != "skip":
            body["csv_lap_number"] = csv_n
        payload.append(body)
    return payload


def test_insert_skip_after_places_gt_only_row_between_csv_laps() -> None:
    """Miss between two CSV writes → insert skip after the earlier row, not append."""
    rows = [
        {"lap_time": "1:07.717", "mark": "normal", "csv_lap_number": 1},
        {"lap_time": "1:08.200", "mark": "normal", "csv_lap_number": 2},
    ]
    after = _mirror_insert_skip_after(rows, 0)
    assert len(after) == 3
    assert after[0]["csv_lap_number"] == 1
    assert after[0]["mark"] == "normal"
    assert after[1]["mark"] == "skip"
    assert after[1]["csv_lap_number"] is None
    assert after[1]["lap_time"] == ""
    assert after[2]["csv_lap_number"] == 2
    # End-of-list miss: Insert skip after the last row (replaces append-only Add skip).
    appended = _mirror_insert_skip_after(rows, len(rows) - 1)
    assert appended[-1]["mark"] == "skip"
    assert appended[-1]["csv_lap_number"] is None
    assert len(appended) == 3
    assert appended[1]["csv_lap_number"] == 2


def test_insert_skip_confirm_payload_order_and_blank_time(
    tmp_path: Path,
) -> None:
    """Confirm payload keeps insert order; blank skip time is rejected client-side."""
    rows = [
        {"lap_time": "1:07.717", "mark": "normal", "csv_lap_number": 1},
        {"lap_time": "1:08.200", "mark": "normal", "csv_lap_number": 2},
    ]
    placed = _mirror_insert_skip_after(rows, 0)
    blank_payload = _mirror_confirm_payload(placed)
    assert [p["mark"] for p in blank_payload] == ["normal", "skip", "normal"]
    assert "csv_lap_number" not in blank_payload[1]
    assert blank_payload[0]["csv_lap_number"] == 1
    assert blank_payload[2]["csv_lap_number"] == 2
    # Client Confirm requires a non-empty time on every row (including skips).
    assert any(not p["lap_time"] for p in blank_payload)

    placed[1]["lap_time"] = "1:07.900"
    payload = _mirror_confirm_payload(placed)
    assert all(p["lap_time"] for p in payload)

    client, _store, lap_store, data_dir = _enabled_client(tmp_path)
    created = client.post(
        "/api/sessions", json={"track": "Monza", "car": "Test", "notes": ""}
    )
    assert created.status_code == 201
    sid = created.json()["session"]["session_id"]
    client.post("/api/sessions/current/end")
    for n, t, ms in (
        (1, "1:07.717", 67_717),
        (2, "1:08.200", 68_200),
    ):
        lap_store.append_lap(
            {
                "session_id": sid,
                "lap_number": n,
                "lap_time": t,
                "lap_time_ms": ms,
                "source": "mock",
                "raw_text": t,
            }
        )

    confirmed = client.post(
        f"/api/accuracy/sessions/{sid}/gt/confirm",
        json={"laps": payload, "score": True},
    )
    assert confirmed.status_code == 200, confirmed.text
    body = confirmed.json()
    assert body["gt_skips"] == 1
    assert body["score"]["write_matches"] == 2
    assert body["score"]["write_misses"] == 1
    assert body["score"]["write_pct"] == round(100.0 * 2 / 3, 2)

    sdir = session_dir(data_dir, sid, subdir="accuracy")
    draft = json.loads(gt_draft_path(sdir).read_text(encoding="utf-8"))
    assert [lap["mark"] for lap in draft["laps"]] == ["normal", "skip", "normal"]
    assert "csv_lap_number" not in draft["laps"][1]
    assert draft["laps"][1]["lap_time"] == "1:07.900"
    assert draft["laps"][0]["csv_lap_number"] == 1
    assert draft["laps"][2]["csv_lap_number"] == 2


def test_confirm_freezes_written_once_and_rewrites_customer(tmp_path: Path) -> None:
    """First Confirm freezes OCR; re-Confirm rewrites customer, never re-freezes."""
    client, store, lap_store, data_dir = _enabled_client(tmp_path)
    created = client.post(
        "/api/sessions", json={"track": "Monza", "car": "Test", "notes": ""}
    )
    assert created.status_code == 201
    sid = created.json()["session"]["session_id"]
    client.post("/api/sessions/current/end")

    # Other session must stay untouched.
    other = store.start_session(track="Spa", car="Test", notes="")
    other_sid = other["session_id"]
    store.end_session(other_sid)
    lap_store.append_lap(
        {
            "session_id": other_sid,
            "lap_number": 1,
            "lap_time": "2:00.000",
            "lap_time_ms": 120_000,
            "source": "mock",
            "raw_text": "2:00.000",
            "recorded_at": "2026-01-01T00:00:00+00:00",
        }
    )

    for n, t, ms in (
        (1, "1:07.717", 67_717),
        (2, "1:07.727", 67_727),
        (3, "1:08.200", 68_200),
    ):
        lap_store.append_lap(
            {
                "session_id": sid,
                "lap_number": n,
                "lap_time": t,
                "lap_time_ms": ms,
                "source": "mock",
                "raw_text": t,
                "recorded_at": f"2026-01-01T12:0{n}:00+00:00",
            }
        )

    first = client.post(
        f"/api/accuracy/sessions/{sid}/gt/confirm",
        json={
            "laps": [
                {"lap_time": "1:07.800", "csv_lap_number": 1, "mark": "normal"},
                {"lap_time": "1:07.727", "csv_lap_number": 2, "mark": "double"},
                {"lap_time": "1:07.900", "mark": "skip"},
                {"lap_time": "1:08.200", "csv_lap_number": 3, "mark": "normal"},
            ],
            "score": True,
        },
    )
    assert first.status_code == 200, first.text
    body1 = first.json()
    assert body1["laps_written_frozen"] is True
    assert body1["score"]["csv_source"] == "laps_written.csv"
    # Score against OCR-as-written (includes double + miss for skip).
    assert body1["score"]["write_matches"] == 1  # only lap3 exact; lap1 time corrected in GT
    assert body1["score"]["write_misses"] == 2  # corrected normal miss + skip
    assert body1["score"]["write_doubles"] == 1

    sdir = session_dir(data_dir, sid, subdir="accuracy")
    written_text = laps_written_path(sdir).read_text(encoding="utf-8")
    customer = list(reversed(lap_store.list_laps(session_id=sid, limit=10)))
    assert [r["lap_number"] for r in customer] == ["1", "2", "3"]
    assert customer[0]["lap_time"] == "1:07.800"
    assert customer[1]["lap_time"] == "1:07.900"
    assert customer[1]["recorded_at"] == ""
    assert customer[2]["lap_time"] == "1:08.200"

    other_rows = lap_store.list_laps(session_id=other_sid, limit=5)
    assert len(other_rows) == 1
    assert other_rows[0]["lap_time"] == "2:00.000"
    assert other_rows[0].get("note", "") == ""

    # Re-Confirm with a different GT rewrite; freeze must not change.
    second = client.post(
        f"/api/accuracy/sessions/{sid}/gt/confirm",
        json={
            "laps": [
                {"lap_time": "1:07.717", "csv_lap_number": 1, "mark": "normal"},
                {"lap_time": "1:07.727", "csv_lap_number": 2, "mark": "double"},
                {"lap_time": "1:07.950", "mark": "skip"},
                {"lap_time": "1:08.200", "csv_lap_number": 3, "mark": "normal"},
            ],
            "score": True,
        },
    )
    assert second.status_code == 200, second.text
    body2 = second.json()
    assert body2["laps_written_frozen"] is False
    assert laps_written_path(sdir).read_text(encoding="utf-8") == written_text
    assert body2["score"]["csv_source"] == "laps_written.csv"
    # Against frozen OCR: lap1 + lap3 match; skip miss; double annotated.
    assert body2["score"]["write_matches"] == 2
    assert body2["score"]["write_misses"] == 1
    assert body2["score"]["write_pct"] == round(100.0 * 2 / 3, 2)

    customer2 = list(reversed(lap_store.list_laps(session_id=sid, limit=10)))
    assert [r["lap_time"] for r in customer2] == [
        "1:07.717",
        "1:07.950",
        "1:08.200",
    ]
    # Pace/best follow customer GT CSV (skip counts as a timed lap).
    summary = client.get(f"/api/sessions/{sid}/summary").json()["summary"]
    assert summary["gt_confirmed"] is True
    assert summary["lap_count"] == 3
    assert summary["best_lap_time"] == "1:07.717"


def test_score_never_uses_doctored_customer_csv(tmp_path: Path) -> None:
    """write% stays against laps_written even if customer CSV looks perfect."""
    from ac_telemetry.accuracy.score import score_session
    from ac_telemetry.accuracy.helper import freeze_laps_written_once, build_gt_customer_rows
    from ac_telemetry.accuracy.score import load_gt_list

    data_dir = tmp_path / "sessions"
    lap_store = LapStore(data_dir)
    lap_store.ensure()
    sid = "scorevs1"
    for n, t, ms in (
        (1, "1:00.000", 60_000),
        (2, "1:00.010", 60_010),  # double
        (3, "1:01.000", 61_000),
    ):
        lap_store.append_lap(
            {
                "session_id": sid,
                "lap_number": n,
                "lap_time": t,
                "lap_time_ms": ms,
                "source": "mock",
                "raw_text": t,
                "recorded_at": f"2026-10-11T12:0{n}:00+00:00",
            }
        )
    freeze_laps_written_once(
        data_dir=data_dir, session_id=sid, lap_store=lap_store, subdir="accuracy"
    )
    gt = load_gt_list(
        [
            {"lap_time": "1:00.000", "mark": "normal", "csv_lap_number": 1},
            {"lap_time": "1:00.010", "mark": "double", "csv_lap_number": 2},
            {"lap_time": "1:00.500", "mark": "skip"},
            {"lap_time": "1:01.000", "mark": "normal", "csv_lap_number": 3},
        ]
    )
    # Doctor customer CSV to the perfect GT sequence (would fake 100% if scored).
    ocr = list(reversed(lap_store.list_laps(session_id=sid, limit=10)))
    # After freeze, replace customer with GT rows.
    rows = build_gt_customer_rows(
        session_id=sid, gt_laps=gt, ocr_chrono=ocr, note=GT_CONFIRMED_NOTE
    )
    lap_store.replace_session_laps(sid, rows)
    customer = list(reversed(lap_store.list_laps(session_id=sid, limit=10)))
    assert len(customer) == 3  # double dropped, skip inserted

    report = score_session(
        data_dir=data_dir, session_id=sid, gt_laps=gt, lap_store=lap_store
    )
    assert report["csv_source"] == "laps_written.csv"
    assert report["csv_laps"] == 3  # frozen OCR row count
    assert report["write_matches"] == 2
    assert report["write_misses"] == 1
    assert report["write_doubles"] == 1
    assert report["write_pct"] == round(100.0 * 2 / 3, 2)


def test_helper_crops_stay_in_wall_window_despite_duplicate_gt_time(
    tmp_path: Path,
) -> None:
    """Early hold must not attach to a later lap just because times match.

    Steal fixture: skips at GT 2 and 14, early OCR hold ``0:59.336`` (CSV #3),
    Lap 15 GT timed ``0:59.336`` after the early row was corrected away from
    that text. Windowed pairing keeps the early seqs off Lap 15.
    """
    from datetime import datetime, timedelta, timezone

    from ac_telemetry.accuracy.helper import build_helper_page_data, confirm_helper_gt
    from ac_telemetry.accuracy.paths import session_dir

    data_dir = tmp_path / "sessions"
    lap_store = LapStore(data_dir)
    lap_store.ensure()
    sid = "steal591"

    csv_times = [
        "1:00.100",
        "1:00.200",
        "0:59.336",  # CSV #3 — early hold Gary saw under Lap 15
        "1:00.400",
        "1:00.500",
        "1:00.600",
        "1:00.700",
        "1:00.800",
        "1:00.900",
        "1:01.000",
        "1:01.100",
        "1:01.200",
        "1:01.300",  # CSV #13 → displayed Lap 15 after two skips
        "1:01.400",
        "1:01.500",
    ]
    orphan_skip2 = "0:58.900"
    orphan_skip14 = "0:59.100"

    def _ms(text: str) -> int:
        mins, rest = text.split(":")
        return int(round((int(mins) * 60 + float(rest)) * 1000))

    # Shared timeline: hold wall_s and CSV recorded_at use the same clock so
    # score-style windows line up with tee frames (as on the Pi).
    t0 = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc)
    # Chronological holds: csv1, orphan@2, csv2..csv12, orphan@14, csv13..csv15
    hold_texts = (
        [csv_times[0], orphan_skip2]
        + csv_times[1:12]
        + [orphan_skip14]
        + csv_times[12:]
    )
    # Map CSV lap_number → hold index on that timeline.
    csv_hold_index = {
        1: 0,
        2: 2,
        3: 3,
        4: 4,
        5: 5,
        6: 6,
        7: 7,
        8: 8,
        9: 9,
        10: 10,
        11: 11,
        12: 12,
        13: 14,
        14: 15,
        15: 16,
    }

    for i, text in enumerate(csv_times, start=1):
        # Write slightly after the hold starts (hold wall = t0 + hi*60).
        write_at = t0 + timedelta(seconds=csv_hold_index[i] * 60 + 5)
        lap_store.append_lap(
            {
                "session_id": sid,
                "lap_number": i,
                "lap_time": text,
                "lap_time_ms": _ms(text),
                "source": "mock",
                "raw_text": text,
                "recorded_at": write_at.isoformat(),
            }
        )

    sdir = session_dir(data_dir, sid, subdir="accuracy")
    roi = sdir / "roi"
    roi.mkdir(parents=True)
    manifest_lines: list[str] = []
    seq = 0
    early_seqs: list[int] = []
    for hi, text in enumerate(hold_texts):
        for fi in range(2):
            seq += 1
            mono = seq * 100
            name = f"{seq:06d}_{mono}.jpg"
            (roi / name).write_bytes(b"\xff\xd8\xff\xd9")
            wall = (t0 + timedelta(seconds=hi * 60 + fi)).timestamp()
            manifest_lines.append(
                json.dumps(
                    {
                        "seq": seq,
                        "session_id": sid,
                        "mono_s": mono / 1000.0,
                        "wall_s": wall,
                        "ok": True,
                        "text": text,
                        "lap_time_ms": _ms(text),
                        "path": f"roi/{name}",
                    }
                )
            )
            if text == "0:59.336":
                early_seqs.append(seq)
    (sdir / "roi_manifest.jsonl").write_text(
        "\n".join(manifest_lines) + "\n", encoding="utf-8"
    )
    assert early_seqs == [7, 8]

    gt_laps: list[dict] = [
        {"lap_time": csv_times[0], "csv_lap_number": 1, "mark": "normal"},
        {"lap_time": orphan_skip2, "mark": "skip"},
    ]
    for i in range(1, 12):
        gt_laps.append(
            {
                "lap_time": csv_times[i],
                "csv_lap_number": i + 1,
                "mark": "normal",
            }
        )
    gt_laps.append({"lap_time": orphan_skip14, "mark": "skip"})
    for i in range(12, 15):
        gt_laps.append(
            {
                "lap_time": csv_times[i],
                "csv_lap_number": i + 1,
                "mark": "normal",
            }
        )
    # Steal setup: correct CSV #3 away from OCR text; Lap 15 (csv #13) wrongly
    # carries 0:59.336 — global text match would reuse early seqs 7/8.
    assert gt_laps[3]["csv_lap_number"] == 3
    assert gt_laps[14]["csv_lap_number"] == 13
    gt_laps[3]["lap_time"] = "1:00.350"
    gt_laps[14]["lap_time"] = "0:59.336"

    confirm_helper_gt(
        data_dir=data_dir,
        session_id=sid,
        raw_laps=gt_laps,
        lap_store=lap_store,
        score=False,
    )
    page = build_helper_page_data(
        data_dir=data_dir, session_id=sid, lap_store=lap_store
    )
    by_index = {lap["gt_index"]: lap for lap in page["laps"]}
    assert by_index[4]["csv_lap_number"] in (3, "3")
    assert by_index[4]["lap_time"] == "1:00.350"
    assert by_index[15]["csv_lap_number"] in (13, "13")
    assert by_index[15]["lap_time"] == "0:59.336"

    lap4_seqs = [c["seq"] for c in by_index[4]["crops"]]
    lap15_seqs = [c["seq"] for c in by_index[15]["crops"]]
    assert lap4_seqs == []  # corrected time — no text match in its window
    assert not set(lap15_seqs) & set(early_seqs), (
        f"Lap 15 stole early hold seqs {early_seqs}; got {lap15_seqs}"
    )
    for crop in by_index[15]["crops"]:
        assert crop["seq"] not in early_seqs

