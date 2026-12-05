"""GT eyeballing helper — page data, crop pick, confirm → gt + stint CSV."""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import Any

from ac_telemetry.accuracy.paths import (
    gt_draft_path,
    gt_path,
    laps_written_path,
    roi_manifest_path,
    session_dir,
)
from ac_telemetry.accuracy.score import (
    MARK_DOUBLE,
    MARK_NORMAL,
    MARK_SKIP,
    _sample_windows,
    load_gt_list,
    load_laps_written,
    normalize_lap_text,
    normalize_mark,
    prefills_from_csv,
    save_gt,
    score_session,
    scoring_csv_laps,
)
from ac_telemetry.detect.readers import format_lap_time_ms
from ac_telemetry.store.laps import LAP_FIELDS, LapStore

logger = logging.getLogger(__name__)

# Written onto CSV lap rows when Confirm succeeds (doubles use GT_DOUBLE_NOTE).
GT_CONFIRMED_NOTE = "gt_confirmed"
GT_DOUBLE_NOTE = "gt_double"

# CSV notes that mean the helper (or an equivalent confirm) has stamped the stint.
_GT_CONFIRMED_CSV_NOTES = frozenset({GT_CONFIRMED_NOTE, GT_DOUBLE_NOTE})


def select_display_crops(
    frames: list[dict[str, Any]], *, max_display: int = 2
) -> list[dict[str, Any]]:
    """Pick up to ``max_display`` tee frames for the helper UI.

    With the default hold cap of 3 (first/middle/last), show **first + last**.
    When fewer frames exist, return all of them (e.g. first+middle).
    """
    if max_display <= 0 or not frames:
        return []
    if len(frames) <= max_display:
        return list(frames)
    if max_display == 1:
        return [frames[0]]
    # first + last (skip middle when three exist)
    return [frames[0], frames[-1]]


def _load_manifest(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def group_hold_frames(manifest: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Group consecutive manifest rows that share the same OCR text hold."""
    holds: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    current_key: str | None = None
    for row in manifest:
        text = (row.get("text") or "").strip()
        key = f"t:{text}" if text else f"empty:{row.get('seq')}"
        if current_key is None:
            current_key = key
            current = [row]
            continue
        if key == current_key and text:
            current.append(row)
        else:
            if current:
                holds.append(current)
            current_key = key
            current = [row]
    if current:
        holds.append(current)
    return holds


def _crop_url(session_id: str, rel_path: str | None) -> str | None:
    if not rel_path:
        return None
    name = Path(str(rel_path)).name
    if not name or name in (".", ".."):
        return None
    return f"/api/accuracy/sessions/{session_id}/roi/{name}"


def _hold_wall_s(hold: list[dict[str, Any]]) -> float | None:
    """Representative wall time for a hold (first frame with ``wall_s``)."""
    for frame in hold:
        if "wall_s" not in frame:
            continue
        try:
            return float(frame["wall_s"])
        except (TypeError, ValueError):
            continue
    return None


def _helper_window_matches(
    laps: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build score-style match anchors from helper rows with ``csv_recorded_at``."""
    matches: list[dict[str, Any]] = []
    for lap in laps:
        recorded = lap.get("csv_recorded_at")
        if not recorded:
            continue
        matches.append(
            {
                "gt_index": lap["gt_index"],
                "gt": lap,
                "csv": {
                    "recorded_at": recorded,
                    "lap_number": lap.get("csv_lap_number"),
                },
            }
        )
    return matches


def _match_holds_to_laps(
    laps: list[dict[str, Any]],
    holds: list[list[dict[str, Any]]],
    *,
    windows: dict[int, tuple[float, float]] | None = None,
) -> list[list[dict[str, Any]]]:
    """Pair each lap with an unused hold whose OCR text matches.

    When ``windows`` is provided (same wall-clock windows as scoring), text
    matching is restricted to holds whose representative ``wall_s`` falls
    inside that lap's window — so an early crop cannot attach to a later lap
    just because the GT times collide.
    """
    used = [False] * len(holds)
    out: list[list[dict[str, Any]]] = []
    for lap in laps:
        gt_text = normalize_lap_text(lap.get("lap_time"))
        chosen: list[dict[str, Any]] = []
        if gt_text is not None:
            win: tuple[float, float] | None = None
            if windows is not None:
                gi = lap.get("gt_index")
                if gi is not None:
                    win = windows.get(int(gi))
            for i, hold in enumerate(holds):
                if used[i]:
                    continue
                if win is not None:
                    wall = _hold_wall_s(hold)
                    if wall is None or not (win[0] <= wall <= win[1]):
                        continue
                hold_text = normalize_lap_text(
                    (hold[0].get("text") if hold else None)
                )
                if hold_text == gt_text:
                    chosen = hold
                    used[i] = True
                    break
        out.append(chosen)
    return out


def _load_saved_gt_laps(sdir: Path) -> list[dict[str, Any]]:
    """Prefer gt_draft.json, else gt.json — empty if neither exists."""
    for path in (gt_draft_path(sdir), gt_path(sdir)):
        if not path.is_file():
            continue
        try:
            return load_gt_list(json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, json.JSONDecodeError):
            logger.warning("Ignoring invalid GT file at %s", path)
    return []


def _csv_has_gt_confirmed_note(
    lap_store: LapStore | None, session_id: str
) -> bool:
    """True when any laps.csv row for the session carries a confirm note."""
    if lap_store is None:
        return False
    for row in lap_store.list_laps(session_id=session_id, limit=500):
        note = str(row.get("note") or "").strip()
        if note in _GT_CONFIRMED_CSV_NOTES:
            return True
    return False


def detect_gt_confirmed(
    *,
    data_dir: Path,
    session_id: str,
    lap_store: LapStore | None = None,
    subdir: str = "accuracy",
) -> dict[str, Any]:
    """Whether this session already has confirmed GT (Confirm / gt artefacts).

    Confirmed when any of:
    - ``gt.json`` exists under the accuracy session dir
    - ``gt_draft.json`` exists (helper Confirm draft)
    - any ``laps.csv`` row has ``note=gt_confirmed`` (or ``gt_double``)

    Returns ``gt_confirmed`` plus the matching ``via`` reasons so the helper
    UI can show a clear badge without re-deriving the rules in JS.
    """
    sdir = session_dir(data_dir, session_id, subdir=subdir)
    via: list[str] = []
    if gt_path(sdir).is_file():
        via.append("gt.json")
    if gt_draft_path(sdir).is_file():
        via.append("gt_draft.json")
    if _csv_has_gt_confirmed_note(lap_store, session_id):
        via.append("laps.csv")
    return {
        "session_id": session_id,
        "gt_confirmed": bool(via),
        "via": via,
    }


def list_gt_confirmed_status(
    *,
    data_dir: Path,
    session_ids: list[str],
    lap_store: LapStore | None = None,
    subdir: str = "accuracy",
) -> dict[str, dict[str, Any]]:
    """Map session_id → detect_gt_confirmed result (for the helper session list)."""
    out: dict[str, dict[str, Any]] = {}
    for sid in session_ids:
        sid_s = str(sid or "").strip()
        if not sid_s:
            continue
        out[sid_s] = detect_gt_confirmed(
            data_dir=data_dir,
            session_id=sid_s,
            lap_store=lap_store,
            subdir=subdir,
        )
    return out


def _merge_saved_marks(
    draft_laps: list[dict[str, Any]],
    saved: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Rebuild page laps in saved GT order, attaching CSV prefill metadata.

    Preserves skip positions between CSV-backed rows. Any new CSV rows not
    referenced in the saved GT are appended at the end as normal.
    """
    if not saved:
        return draft_laps

    by_csv: dict[str, dict[str, Any]] = {}
    for lap in draft_laps:
        key = lap.get("csv_lap_number")
        key_s = str(key).strip() if key is not None else ""
        if key_s and key_s not in by_csv:
            by_csv[key_s] = lap

    used_csv: set[str] = set()
    merged: list[dict[str, Any]] = []
    for row in saved:
        mark = normalize_mark(row.get("mark"))
        key = row.get("csv_lap_number")
        key_s = str(key).strip() if key is not None else ""
        if key_s and key_s in by_csv:
            out = dict(by_csv[key_s])
            out["mark"] = mark
            out["lap_time"] = row.get("lap_time") or out.get("lap_time")
            out["lap_time_ms"] = row.get("lap_time_ms") or out.get("lap_time_ms")
            if row.get("note"):
                out["note"] = row["note"]
            used_csv.add(key_s)
            merged.append(out)
            continue
        # Skip (or other GT-only) row — keep in saved order.
        merged.append(
            {
                "gt_index": 0,
                "lap_time": row["lap_time"],
                "lap_time_ms": row["lap_time_ms"],
                "note": row.get("note")
                or (
                    "skip — on-screen, no CSV"
                    if mark == MARK_SKIP
                    else row.get("note") or ""
                ),
                "mark": mark,
            }
        )

    for lap in draft_laps:
        key = lap.get("csv_lap_number")
        key_s = str(key).strip() if key is not None else ""
        if key_s and key_s not in used_csv:
            out = dict(lap)
            out["mark"] = normalize_mark(out.get("mark"))
            merged.append(out)

    for i, lap in enumerate(merged, start=1):
        lap["gt_index"] = i
    return merged


def build_helper_page_data(
    *,
    data_dir: Path,
    session_id: str,
    lap_store: LapStore | None,
    subdir: str = "accuracy",
    session_notes: str = "",
) -> dict[str, Any]:
    """Laps + up to two crop URLs each for the eyeballing helper page.

    ``session_notes`` is the operator note from ``sessions.csv`` (not per-lap
    CSV notes). Empty string when the session has none.
    """
    sdir = session_dir(data_dir, session_id, subdir=subdir)
    manifest = _load_manifest(roi_manifest_path(sdir))
    holds = [
        h
        for h in group_hold_frames(manifest)
        if h and normalize_lap_text((h[0].get("text") or "")) is not None
    ]

    # Prefer frozen OCR-as-written so re-Confirm still sees doubles/skips
    # against the detect log, not the GT-doctored customer CSV.
    if lap_store is None:
        draft_laps: list[dict[str, Any]] = []
    else:
        written = load_laps_written(sdir)
        if written is not None:
            draft_laps = prefills_from_csv(written)
        else:
            csv_laps = lap_store.list_laps(session_id=session_id, limit=500)
            draft_laps = prefills_from_csv(csv_laps)

    saved = _load_saved_gt_laps(sdir)
    draft_laps = _merge_saved_marks(draft_laps, saved)

    # Wall-clock windows (same construction as score_session / review.md) so
    # OCR text match cannot pull an early hold onto a later GT row.
    wall_samples = [
        {
            "wall_s": float(row["wall_s"]),
            "text": row.get("text"),
            "ok": row.get("ok", True),
        }
        for row in manifest
        if "wall_s" in row
    ]
    windows = _sample_windows(
        draft_laps, _helper_window_matches(draft_laps), wall_samples
    )
    paired = _match_holds_to_laps(draft_laps, holds, windows=windows)
    page_laps: list[dict[str, Any]] = []
    for lap, hold in zip(draft_laps, paired, strict=True):
        display = select_display_crops(hold, max_display=2)
        crops = []
        for frame in display:
            url = _crop_url(session_id, frame.get("path"))
            if url is None:
                continue
            crops.append(
                {
                    "url": url,
                    "path": frame.get("path"),
                    "seq": frame.get("seq"),
                    "text": frame.get("text"),
                    "mono_s": frame.get("mono_s"),
                    "wall_s": frame.get("wall_s"),
                }
            )
        page_laps.append(
            {
                "gt_index": lap.get("gt_index"),
                "lap_time": lap.get("lap_time"),
                "lap_time_ms": lap.get("lap_time_ms"),
                "csv_lap_number": lap.get("csv_lap_number"),
                "csv_recorded_at": lap.get("csv_recorded_at"),
                "note": lap.get("note") or "",
                "mark": normalize_mark(lap.get("mark")),
                "crops": crops,
            }
        )

    confirmed = detect_gt_confirmed(
        data_dir=data_dir,
        session_id=session_id,
        lap_store=lap_store,
        subdir=subdir,
    )
    return {
        "session_id": session_id,
        "laps": page_laps,
        "roi_frame_count": len(manifest),
        "hold_count": len(holds),
        "artefact_dir": str(sdir),
        "gt_confirmed": confirmed["gt_confirmed"],
        "gt_confirmed_via": confirmed["via"],
        "session_notes": (session_notes or "").strip(),
        "marks": [MARK_NORMAL, MARK_DOUBLE, MARK_SKIP],
        "note": (
            "Edit times and mark double/skip, then Confirm — writes "
            "gt_draft.json + gt.json, freezes OCR to laps_written.csv "
            "(once), and rewrites this session's customer laps.csv as "
            "contiguous GT (skips inserted, doubles dropped)."
        ),
    }


def save_gt_draft(
    *,
    data_dir: Path,
    session_id: str,
    gt_laps: list[dict[str, Any]],
    subdir: str = "accuracy",
) -> Path:
    """Persist operator-confirmed draft under the accuracy session dir."""
    sdir = session_dir(data_dir, session_id, subdir=subdir)
    sdir.mkdir(parents=True, exist_ok=True)
    path = gt_draft_path(sdir)
    path.write_text(
        json.dumps({"session_id": session_id, "laps": gt_laps}, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def _ocr_rows_chrono(
    *,
    data_dir: Path,
    session_id: str,
    lap_store: LapStore | None,
    subdir: str,
) -> list[dict[str, Any]]:
    """OCR-as-written rows oldest-first (frozen written file, else customer CSV)."""
    newest_first, _source = scoring_csv_laps(
        data_dir=data_dir,
        session_id=session_id,
        subdir=subdir,
        lap_store=lap_store,
    )
    return list(reversed(newest_first))


def freeze_laps_written_once(
    *,
    data_dir: Path,
    session_id: str,
    lap_store: LapStore,
    subdir: str = "accuracy",
) -> tuple[Path, bool]:
    """Copy current customer OCR rows to ``laps_written.csv`` if absent.

    Returns ``(path, newly_frozen)``. Never overwrites an existing freeze.
    """
    sdir = session_dir(data_dir, session_id, subdir=subdir)
    sdir.mkdir(parents=True, exist_ok=True)
    path = laps_written_path(sdir)
    if path.is_file():
        return path, False

    # Customer CSV is still OCR-as-written on first Confirm.
    chrono = list(reversed(lap_store.list_laps(session_id=session_id, limit=500)))
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=LAP_FIELDS)
        writer.writeheader()
        for row in chrono:
            writer.writerow({k: row.get(k, "") for k in LAP_FIELDS})
    logger.info(
        "Froze OCR-as-written laps → %s (%d rows)", path, len(chrono)
    )
    return path, True


def build_gt_customer_rows(
    *,
    session_id: str,
    gt_laps: list[dict[str, Any]],
    ocr_chrono: list[dict[str, Any]],
    note: str = GT_CONFIRMED_NOTE,
) -> list[dict[str, Any]]:
    """Contiguous GT sequence 1…N for customer ``laps.csv``.

    * **normal** — keep OCR metadata (``recorded_at`` / ``source`` / ``raw_text``)
      when ``csv_lap_number`` maps; times always from GT (corrected).
    * **skip** — insert with blank ``recorded_at``; times from GT.
    * **double** — dropped (false extra write).
    """
    by_number: dict[str, dict[str, Any]] = {}
    for row in ocr_chrono:
        key = str(row.get("lap_number") or "").strip()
        if key and key not in by_number:
            by_number[key] = row

    out: list[dict[str, Any]] = []
    n = 0
    for gt in gt_laps:
        mark = normalize_mark(gt.get("mark"))
        if mark == MARK_DOUBLE:
            continue
        n += 1
        text = str(gt.get("lap_time") or "")
        ms = gt.get("lap_time_ms")
        if ms is None or str(ms).strip() == "":
            ms_s = ""
        else:
            ms_s = str(int(ms))
            if not text:
                text = format_lap_time_ms(int(ms))

        if mark == MARK_SKIP:
            out.append(
                {
                    "session_id": session_id,
                    "lap_number": str(n),
                    "lap_time": text,
                    "lap_time_ms": ms_s,
                    "recorded_at": "",
                    "source": "gt_skip",
                    "raw_text": "",
                    "note": note,
                }
            )
            continue

        ocr: dict[str, Any] | None = None
        csv_n = gt.get("csv_lap_number")
        key = str(csv_n).strip() if csv_n is not None else ""
        if key:
            ocr = by_number.get(key)
        out.append(
            {
                "session_id": session_id,
                "lap_number": str(n),
                "lap_time": text,
                "lap_time_ms": ms_s,
                "recorded_at": (ocr or {}).get("recorded_at") or "",
                "source": (ocr or {}).get("source") or "gt",
                "raw_text": (ocr or {}).get("raw_text") or "",
                "note": note,
            }
        )
    return out


def _gt_row_for_files(g: dict[str, Any], *, default_note: str) -> dict[str, Any]:
    """Shape a GT row for gt_draft.json / gt.json (keeps mark + csv ref)."""
    mark = normalize_mark(g.get("mark"))
    if mark == MARK_DOUBLE:
        note = g.get("note") or GT_DOUBLE_NOTE
    elif mark == MARK_SKIP:
        note = g.get("note") or "skip — on-screen, no CSV"
    else:
        note = g.get("note") or default_note
    row: dict[str, Any] = {
        "gt_index": g["gt_index"],
        "lap_time": g["lap_time"],
        "lap_time_ms": g["lap_time_ms"],
        "mark": mark,
        "note": note,
    }
    csv_n = g.get("csv_lap_number")
    if csv_n is not None and str(csv_n).strip() != "":
        row["csv_lap_number"] = csv_n
    return row


def enrich_gt_with_csv_refs(
    raw_laps: Any,
    *,
    lap_store: LapStore | None,
    session_id: str,
    data_dir: Path | None = None,
    subdir: str = "accuracy",
) -> list[dict[str, Any]]:
    """Normalize GT and carry csv_lap_number from confirm body or CSV order."""
    # Preserve csv_lap_number / mark from dict items before load_gt_list.
    csv_refs: list[Any] = []
    marks: list[Any] = []
    items: Any = raw_laps
    if isinstance(raw_laps, dict) and "laps" in raw_laps:
        items = raw_laps["laps"]
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                csv_refs.append(item.get("csv_lap_number"))
                marks.append(item.get("mark") or item.get("status"))
            else:
                csv_refs.append(None)
                marks.append(None)

    gt_laps = load_gt_list(raw_laps)

    # Fill missing csv_lap_number from OCR-as-written order (frozen written
    # file when present) — never invent a CSV ref for explicit skips.
    chrono_nums: list[Any] = []
    if lap_store is not None:
        if data_dir is not None:
            written_or_customer, _src = scoring_csv_laps(
                data_dir=data_dir,
                session_id=session_id,
                subdir=subdir,
                lap_store=lap_store,
            )
            prefill_src = written_or_customer
        else:
            prefill_src = lap_store.list_laps(session_id=session_id, limit=500)
        for row in prefills_from_csv(prefill_src):
            chrono_nums.append(row.get("csv_lap_number"))

    # Positional fill only among non-skip rows that lack an explicit csv ref,
    # walking CSV numbers in order so inserted skips do not shift refs.
    chrono_i = 0
    for i, gt in enumerate(gt_laps):
        if i < len(marks) and marks[i] is not None:
            gt["mark"] = normalize_mark(marks[i])
        mark = normalize_mark(gt.get("mark"))
        ref = csv_refs[i] if i < len(csv_refs) else None
        if mark == MARK_SKIP:
            # Keep explicit csv_lap_number if the client sent one; otherwise none.
            if ref is not None and str(ref).strip() != "":
                gt["csv_lap_number"] = ref
            else:
                gt.pop("csv_lap_number", None)
            continue
        if ref is None or str(ref).strip() == "":
            while chrono_i < len(chrono_nums):
                candidate = chrono_nums[chrono_i]
                chrono_i += 1
                if candidate is not None and str(candidate).strip() != "":
                    ref = candidate
                    break
        else:
            # Advance chrono past this number when present so later fills stay aligned.
            key = str(ref).strip()
            for j in range(chrono_i, len(chrono_nums)):
                if str(chrono_nums[j] or "").strip() == key:
                    chrono_i = j + 1
                    break
        if ref is not None and str(ref).strip() != "":
            gt["csv_lap_number"] = ref
    return gt_laps


def confirm_helper_gt(
    *,
    data_dir: Path,
    session_id: str,
    raw_laps: list[Any],
    lap_store: LapStore | None,
    subdir: str = "accuracy",
    score: bool = True,
    note: str = GT_CONFIRMED_NOTE,
) -> dict[str, Any]:
    """Confirm GT: artefacts + freeze OCR once + rewrite customer laps.csv.

    1. Write ``gt_draft.json`` / ``gt.json`` (with per-row ``mark``).
    2. On first Confirm, copy OCR customer rows → ``laps_written.csv`` (never
       overwrite on re-Confirm).
    3. Replace this session's customer ``laps.csv`` block with contiguous GT
       sequence 1…N (insert skips with blank ``recorded_at``, drop doubles,
       times from GT). Other sessions untouched.
    4. Score write% / ocr-sample% against frozen ``laps_written.csv``, never
       the doctored customer CSV.
    """
    gt_laps = enrich_gt_with_csv_refs(
        raw_laps,
        lap_store=lap_store,
        session_id=session_id,
        data_dir=data_dir,
        subdir=subdir,
    )
    gt_for_files = [
        _gt_row_for_files(g, default_note=note) for g in gt_laps
    ]

    draft_path = save_gt_draft(
        data_dir=data_dir,
        session_id=session_id,
        gt_laps=gt_for_files,
        subdir=subdir,
    )
    gt_file = save_gt(
        data_dir=data_dir,
        session_id=session_id,
        gt_laps=gt_for_files,
        subdir=subdir,
    )

    csv_updated = 0
    written_path: Path | None = None
    newly_frozen = False
    if lap_store is not None:
        # Freeze OCR-as-written before rewriting customer CSV.
        written_path, newly_frozen = freeze_laps_written_once(
            data_dir=data_dir,
            session_id=session_id,
            lap_store=lap_store,
            subdir=subdir,
        )
        ocr_chrono = _ocr_rows_chrono(
            data_dir=data_dir,
            session_id=session_id,
            lap_store=lap_store,
            subdir=subdir,
        )
        customer_rows = build_gt_customer_rows(
            session_id=session_id,
            gt_laps=gt_laps,
            ocr_chrono=ocr_chrono,
            note=note,
        )
        result = lap_store.replace_session_laps(session_id, customer_rows)
        csv_updated = int(result.get("replaced", 0))

    payload: dict[str, Any] = {
        "ok": True,
        "session_id": session_id,
        "gt_draft_path": str(draft_path),
        "gt_path": str(gt_file),
        "gt_laps": len(gt_for_files),
        "gt_doubles": sum(
            1 for g in gt_for_files if g.get("mark") == MARK_DOUBLE
        ),
        "gt_skips": sum(1 for g in gt_for_files if g.get("mark") == MARK_SKIP),
        "csv_laps_updated": csv_updated,
        "csv_note": note,
        "laps_written_path": None if written_path is None else str(written_path),
        "laps_written_frozen": newly_frozen,
    }
    if score:
        if lap_store is None:
            raise ValueError("Lap store not configured")
        report = score_session(
            data_dir=data_dir,
            session_id=session_id,
            gt_laps=gt_for_files,
            subdir=subdir,
            lap_store=lap_store,
        )
        payload["score"] = {
            "write_pct": report["write_pct"],
            "ocr_sample_pct": report["ocr_sample_pct"],
            "write_matches": report["write_matches"],
            "write_misses": report["write_misses"],
            "write_extras": report["write_extras"],
            "write_doubles": report.get("write_doubles", 0),
            "gt_skips": report.get("gt_skips", 0),
            "csv_source": report.get("csv_source"),
            "artefact_dir": report["artefact_dir"],
            "score_json": f"{report['artefact_dir']}/score.json",
            "score_md": f"{report['artefact_dir']}/score.md",
            "review_md": f"{report['artefact_dir']}/review.md",
        }
    return payload


def resolve_roi_file(
    *,
    data_dir: Path,
    session_id: str,
    filename: str,
    subdir: str = "accuracy",
) -> Path:
    """Resolve a tee JPEG under the session roi/ dir (path-traversal safe)."""
    name = Path(filename).name
    if name != filename or name in ("", ".", ".."):
        raise ValueError("Invalid ROI filename")
    if not name.lower().endswith((".jpg", ".jpeg")):
        raise ValueError("ROI file must be a JPEG")
    sdir = session_dir(data_dir, session_id, subdir=subdir)
    roi_root = (sdir / "roi").resolve()
    path = (roi_root / name).resolve()
    try:
        path.relative_to(roi_root)
    except ValueError as exc:
        raise ValueError("ROI path escapes session directory") from exc
    return path
