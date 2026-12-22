"""HTTP API: health, metrics, sessions, laps, phone UI, ROI debug."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from ac_telemetry import metrics
from ac_telemetry.capture import CaptureService
from ac_telemetry import debug_frames
from ac_telemetry import glyph_save
from ac_telemetry.detect import DetectService
from ac_telemetry.detect.readers import resolve_templates_dir
from ac_telemetry.runtime_info import runtime_snapshot
from ac_telemetry.settings import Settings
from ac_telemetry.store import (
    LapStore,
    RaceResultError,
    SessionConflict,
    SessionNotFound,
    SessionStore,
)
from ac_telemetry.web import DEBUG_HTML, STATUS_HTML
from ac_telemetry.web.review import REVIEW_HTML, build_review_payload


class SessionCreate(BaseModel):
    track: str = Field(default="", max_length=120)
    car: str = Field(default="", max_length=120)
    notes: str = Field(default="", max_length=2000)
    # Preferred: ``p`` / ``r`` / ``t`` (practice / race / technique).
    session_type: str = Field(default="", max_length=32)
    # Legacy phone checkbox: true → ``r``, false/omit → ``p`` when session_type blank.
    race: bool = False
    # Race-only; practice/technique ignore these and store blanks.
    opposition: str | None = Field(default=None, max_length=32)
    grid_position: int | str | None = None
    grid_size: int | str | None = None


class SessionUpdate(BaseModel):
    """Partial mid-session / end-flush metadata (omit a field to leave it)."""

    track: str | None = Field(default=None, max_length=120)
    car: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    opposition: str | None = Field(default=None, max_length=32)
    grid_position: int | str | None = None
    grid_size: int | str | None = None


class SessionEnd(SessionUpdate):
    """End-session body: start/update fields plus finishing position."""

    finish_position: int | str | None = None


class GlyphSaveRequest(BaseModel):
    """Save the current lap_time ROI (or a sub-rect) as a template PNG."""

    symbol: str | None = Field(
        default=None,
        max_length=16,
        description="0-9, ':'/colon, '.'/period; omit to write pending/<timestamp>.png",
    )
    roi_name: str = Field(default="lap_time", max_length=64)
    # Optional sub-rectangle in ROI-local pixels (from /debug drag selection).
    x: int | None = Field(default=None, ge=0)
    y: int | None = Field(default=None, ge=0)
    width: int | None = Field(default=None, ge=1)
    height: int | None = Field(default=None, ge=1)


class RecordStartRequest(BaseModel):
    """Start a bounded card-native tee from frames the capture thread owns."""

    duration_seconds: float | None = Field(
        default=None,
        ge=1,
        description="Wall-clock seconds to record (enforced by record_max_seconds).",
    )
    output_dir: str | None = Field(
        default=None,
        max_length=512,
        description="Override record_dir for this clip only.",
    )


def create_app(
    settings: Settings,
    capture: CaptureService,
    store: SessionStore,
    *,
    lap_store: LapStore | None = None,
    detect: DetectService | None = None,
    accuracy: Any | None = None,
    on_startup: Callable[[], None] | None = None,
    on_shutdown: Callable[[], None] | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # Start capture/detect *after* the server is binding so OpenCV import /
        # VideoCapture open cannot delay the listening port on a low-RAM Pi.
        if on_startup is not None:
            on_startup()
        try:
            yield
        finally:
            if on_shutdown is not None:
                on_shutdown()

    app = FastAPI(
        title="AC Telemetry",
        version="0.3.0",
        description="Live HDMI capture with session metadata and lap-time logging.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.capture = capture
    app.state.store = store
    app.state.lap_store = lap_store
    app.state.detect = detect
    app.state.accuracy = accuracy

    def _lap_payload() -> dict[str, Any] | None:
        if detect is None:
            return None
        return detect.state.as_dict()

    @app.get("/", response_class=HTMLResponse)
    def status_page() -> str:
        return STATUS_HTML

    @app.get("/review", response_class=HTMLResponse)
    def review_page() -> str:
        """Session visualisations review page."""
        return REVIEW_HTML

    @app.get("/api/review")
    def api_review(
        track: str = Query(default="All"),
        car: str = Query(default="All"),
        session_type: str = Query(default="all"),
        q: str = Query(default=""),
        trim_outliers: bool = Query(default=True),
        hide_empty: bool = Query(default=True),
    ) -> dict[str, Any]:
        """Aggregated review payload from existing sessions.csv and laps.csv."""
        return build_review_payload(
            store,
            lap_store,
            data_dir=settings.data_dir,
            accuracy_subdir=settings.accuracy.subdir,
            track=track,
            car=car,
            session_type=session_type,
            notes_query=q,
            trim_outliers=trim_outliers,
            hide_empty=hide_empty,
        )

    @app.get("/debug", response_class=HTMLResponse)
    def debug_page() -> str:
        """ROI calibration page: overlay + crop + last_error."""
        return DEBUG_HTML

    def _jpeg_or_error(
        payload: bytes | None,
        *,
        missing: str,
        filename: str | None = None,
    ) -> Response:
        if payload is None:
            raise HTTPException(status_code=503, detail=missing)
        headers: dict[str, str] = {"Cache-Control": "no-store"}
        if filename:
            # Attachment so browsers save the full-resolution JPEG instead of
            # showing a CSS-scaled preview (needed for measuring ROI pixels).
            headers["Content-Disposition"] = f'attachment; filename="{filename}"'
        return Response(
            content=payload,
            media_type="image/jpeg",
            headers=headers,
        )

    @app.get("/api/debug/info")
    def api_debug_info() -> dict[str, Any]:
        """ROI coords + detect/capture errors for the debug page."""
        roi = settings.rois.get("lap_time")
        lap = _lap_payload() or {}
        stats = capture.stats.as_dict()
        templates_dir = resolve_templates_dir(settings.detect.lap_time.templates_dir)
        runtime = runtime_snapshot()
        return {
            "roi": None
            if roi is None
            else {
                "name": "lap_time",
                "x": roi.x,
                "y": roi.y,
                "width": roi.width,
                "height": roi.height,
            },
            "frame": {
                "width": stats.get("width"),
                "height": stats.get("height"),
                "age_seconds": stats.get("last_frame_age_seconds"),
                "available": capture.get_latest_frame() is not None,
            },
            "capture_last_error": stats.get("last_error"),
            "detect_last_error": lap.get("last_error"),
            "lap": lap,
            "session_id": (store.current_session() or {}).get("session_id"),
            "glyphs_dir": str(settings.glyphs_dir),
            "templates_dir": str(templates_dir),
            "match_threshold": settings.detect.lap_time.match_threshold,
            "detect_debug_dump": settings.detect.debug_dump.model_dump(),
            "git_sha": runtime.get("git_sha"),
            "git_dirty": runtime.get("git_dirty"),
            "opencv_version": runtime.get("opencv_version"),
            "numpy_version": runtime.get("numpy_version"),
            "app_version": runtime.get("app_version"),
            "has_detect_dump": bool(
                detect is not None and detect.last_dump_json() is not None
            ),
        }

    def _png_or_error(payload: bytes | None, *, missing: str) -> Response:
        if payload is None:
            raise HTTPException(status_code=503, detail=missing)
        return Response(
            content=payload,
            media_type="image/png",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/debug/detect/last.json")
    def api_debug_detect_last_json() -> dict[str, Any]:
        """Last detect dump metadata (spans, scores, config, runtime)."""
        if detect is None:
            raise HTTPException(status_code=503, detail="Detect service not configured")
        payload = detect.last_dump_json()
        if payload is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    "No detect dump yet. Wait for a failed read "
                    "(or enable detect.debug_dump.on_success), "
                    "with detect.debug_dump.enabled true."
                ),
            )
        return payload

    @app.get("/api/debug/detect/last_roi.png")
    def api_debug_detect_last_roi() -> Response:
        """Lossless PNG of the exact BGR crop the detect thread used."""
        if detect is None:
            raise HTTPException(status_code=503, detail="Detect service not configured")
        return _png_or_error(
            detect.last_dump_roi_png(),
            missing="No detect ROI dump yet (no failure stored, or empty crop)",
        )

    @app.get("/api/debug/detect/last_mask.png")
    def api_debug_detect_last_mask() -> Response:
        """white_mask PNG for the stored detect ROI crop."""
        if detect is None:
            raise HTTPException(status_code=503, detail="Detect service not configured")
        return _png_or_error(
            detect.last_dump_mask_png(),
            missing="No detect mask dump yet",
        )

    @app.get("/api/debug/detect/last_annotated.png")
    def api_debug_detect_last_annotated() -> Response:
        """Optional annotated ROI (span boxes + chosen labels); encode on GET."""
        if detect is None:
            raise HTTPException(status_code=503, detail="Detect service not configured")
        return _png_or_error(
            detect.last_dump_annotated_png(),
            missing="No detect ROI dump to annotate",
        )

    @app.get("/api/debug/frame.jpg")
    def api_debug_frame() -> Response:
        """Full latest capture frame as JPEG (from handoff copy; no ffmpeg)."""
        try:
            frame = capture.get_latest_frame_copy()
            payload = debug_frames.encode_full_frame_jpeg(frame)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return _jpeg_or_error(
            payload,
            missing="No frame yet (is capture running? mock has no pixels)",
        )

    @app.get("/api/debug/roi/{name}.jpg")
    def api_debug_roi(name: str) -> Response:
        """Crop of a named ROI from the latest frame."""
        roi = settings.rois.get(name)
        if roi is None:
            raise HTTPException(
                status_code=404,
                detail=f"ROI {name!r} not configured in settings.rois",
            )
        try:
            frame = capture.get_latest_frame_copy()
            payload = debug_frames.encode_roi_jpeg(frame, roi)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return _jpeg_or_error(
            payload,
            missing=f"No frame or empty crop for ROI {name!r}",
        )

    @app.get("/api/debug/overlay/{name}.jpg")
    def api_debug_overlay(name: str) -> Response:
        """Full frame with the named ROI rectangle drawn."""
        roi = settings.rois.get(name)
        if roi is None and name != "lap_time":
            raise HTTPException(
                status_code=404,
                detail=f"ROI {name!r} not configured in settings.rois",
            )
        try:
            frame = capture.get_latest_frame_copy()
            payload = debug_frames.encode_overlay_jpeg(frame, roi, name=name)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return _jpeg_or_error(
            payload,
            missing="No frame yet (is capture running? mock has no pixels)",
        )

    @app.get("/api/debug/rois.jpg")
    def api_debug_rois_download() -> Response:
        """Full-resolution JPEG with every configured ROI overlaid (download).

        Pi 2B-friendly: encodes a copy of the latest capture handoff via
        ``cv2.imencode`` (no ffmpeg). ``Content-Disposition: attachment`` so
        phones/desktops save the capture-resolution file for measuring ROIs.
        """
        try:
            frame = capture.get_latest_frame_copy()
            payload = debug_frames.encode_rois_overlay_jpeg(frame, settings.rois)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return _jpeg_or_error(
            payload,
            missing="No frame yet (is capture running? mock has no pixels)",
            filename="ac-telemetry-rois.jpg",
        )

    @app.post("/api/debug/glyphs/save")
    def api_debug_glyphs_save(body: GlyphSaveRequest) -> dict[str, Any]:
        """Write the current ROI crop (optional sub-rect) as a template PNG.

        Used from ``/debug`` to cut real Assetto Corsa digit/colon/period
        glyphs after the bundled set was found to be ACC (wrong game).
        """
        roi = settings.rois.get(body.roi_name)
        if roi is None:
            raise HTTPException(
                status_code=404,
                detail=f"ROI {body.roi_name!r} not configured in settings.rois",
            )
        try:
            frame = capture.get_latest_frame_copy()
            result = glyph_save.save_glyph_png(
                frame,
                roi,
                settings.glyphs_dir,
                symbol=body.symbol,
                sub_x=body.x,
                sub_y=body.y,
                sub_width=body.width,
                sub_height=body.height,
            )
        except ValueError as exc:
            # No frame / empty crop / bad symbol / bad sub-rect.
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {
            "ok": True,
            "glyphs_dir": str(settings.glyphs_dir),
            **result,
        }

    def _recorder():
        rec = capture.recorder
        if rec is None:
            raise HTTPException(status_code=503, detail="Frame recorder not configured")
        return rec

    @app.get("/api/debug/record/status")
    def api_debug_record_status() -> dict[str, Any]:
        """Status of the in-app card-native frame tee."""
        rec = _recorder()
        payload = rec.status()
        payload["record_dir"] = str(settings.record_dir)
        payload["record_default_seconds"] = settings.record_default_seconds
        payload["record_max_seconds"] = settings.record_max_seconds
        return payload

    @app.post("/api/debug/record/start")
    def api_debug_record_start(body: RecordStartRequest | None = None) -> dict[str, Any]:
        """Tee full capture frames to disk for a bounded duration (Pi 2B-safe).

        Uses frames the capture thread already owns — does **not** open
        ``/dev/video0``. Prefer this while the runtime is live; use
        ``scripts/record-card-native.sh`` only when capture is stopped.
        """
        rec = _recorder()
        body = body or RecordStartRequest()
        try:
            status = rec.start(
                duration_seconds=body.duration_seconds,
                output_dir=body.output_dir,
            width=capture.stats.width,
            height=capture.stats.height,
            # Prefer write FPS (≤2), not capture target — Pi 2B encode budget.
            fps=None,
        )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            # Busy / missing OpenCV.
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"ok": True, **status}

    @app.post("/api/debug/record/stop")
    def api_debug_record_stop() -> dict[str, Any]:
        """Stop the in-app tee early and finalize the file."""
        rec = _recorder()
        status = rec.stop()
        return {"ok": True, **status}

    @app.get("/health")
    def health() -> dict:
        stats = capture.stats
        metrics.sync_from_stats(stats)
        healthy = stats.running and (
            stats.last_frame_age_seconds() is None
            or stats.last_frame_age_seconds() < 5.0
        )
        # Startup window: running but no frame yet is still OK briefly.
        if stats.running and stats.frames == 0:
            healthy = True
        current = store.current_session()
        return {
            "status": "ok" if healthy or not stats.running else "degraded",
            "capture": stats.as_dict(),
            "session": current,
            "lap": _lap_payload(),
            "profile": settings.profile,
            "backend": settings.backend,
        }

    @app.get("/metrics")
    def prometheus_metrics() -> Response:
        metrics.sync_from_stats(capture.stats)
        metrics.SESSIONS_OPEN.set(1 if store.current_session() else 0)
        if detect is not None and detect.state.displayed_time_ms is not None:
            metrics.SIGNAL_LAP_TIME_MS.set(detect.state.displayed_time_ms)
        body, content_type = metrics.render_metrics()
        return Response(content=body, media_type=content_type)

    @app.get("/api/status")
    def api_status() -> dict:
        metrics.sync_from_stats(capture.stats)
        payload = capture.stats.as_dict()
        current = store.current_session()
        payload["session"] = current
        payload["session_id"] = current["session_id"] if current else None
        payload["lap"] = _lap_payload()
        # Detect liveness is separate from capture.running so a dead detect
        # thread still surfaces as degraded while Capture stays green.
        if detect is not None:
            payload["detect"] = detect.liveness()
        else:
            payload["detect"] = {
                "enabled": False,
                "running": False,
                "alive": False,
                "last_tick_age_s": None,
                "stale_after_s": None,
                "health": "stopped",
            }
        return payload

    @app.get("/api/laps/current")
    def api_laps_current() -> dict[str, Any]:
        current = store.current_session()
        return {
            "session_id": current["session_id"] if current else None,
            "lap": _lap_payload(),
        }

    @app.get("/api/laps")
    def api_laps(
        session_id: str | None = Query(default=None),
        limit: int = Query(default=50, ge=1, le=500),
    ) -> dict[str, Any]:
        if lap_store is None:
            return {"laps": [], "current": _lap_payload()}
        sid = session_id
        if sid is None:
            cur = store.current_session()
            sid = cur["session_id"] if cur else None
        return {
            "laps": lap_store.list_laps(session_id=sid, limit=limit),
            "current": _lap_payload(),
            "session_id": sid,
        }

    @app.get("/api/sessions")
    def api_sessions(
        limit: int = Query(default=50, ge=1, le=500),
    ) -> dict[str, Any]:
        sessions = store.list_sessions(limit=limit)
        confirmed: set[str] = set()
        if lap_store is not None:
            confirmed = lap_store.session_ids_with_gt_confirmed()
        out = []
        for row in sessions:
            item = dict(row)
            sid = str(item.get("session_id") or "").strip()
            item["gt_confirmed"] = sid in confirmed
            out.append(item)
        return {
            "sessions": out,
            "current": store.current_session(),
        }

    @app.get("/api/sessions/current")
    def api_session_current() -> dict[str, Any]:
        current = store.current_session()
        return {"session": current}

    # Static path before {session_id} so "suggestions" is not treated as an id.
    @app.get("/api/sessions/suggestions")
    def api_session_suggestions(
        limit: int = Query(default=500, ge=1, le=500),
    ) -> dict[str, Any]:
        """Distinct tracks/cars from folded sessions.csv for phone datalists."""
        return store.list_suggestions(limit=limit)

    @app.get("/api/sessions/{session_id}")
    def api_session_get(session_id: str) -> dict[str, Any]:
        row = store.get_session(session_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Session not found")
        return {"session": row}

    @app.get("/api/sessions/{session_id}/summary")
    def api_session_summary(
        session_id: str,
        limit: int = Query(default=500, ge=1, le=500),
    ) -> dict[str, Any]:
        """Session metadata + lap aggregates for the phone dossier drill-in."""
        row = store.get_session(session_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Session not found")
        if lap_store is None:
            summary: dict[str, Any] = {
                "session_id": session_id,
                "lap_count": 0,
                "timed_lap_count": 0,
                "best_ms": None,
                "best_lap_time": None,
                "best_lap_number": None,
                "pace_5_ms": None,
                "pace_5_lap_time": None,
                "pace_10_ms": None,
                "pace_10_lap_time": None,
                "laps": [],
                "gt_confirmed": False,
            }
        else:
            summary = lap_store.summarize_session(session_id, limit=limit)
            summary["gt_confirmed"] = lap_store.session_has_gt_confirmed(session_id)
        return {"session": row, "summary": summary}

    @app.post("/api/sessions", status_code=201)
    def api_session_create(body: SessionCreate) -> dict[str, Any]:
        try:
            row = store.start_session(
                track=body.track,
                car=body.car,
                notes=body.notes,
                race=body.race,
                session_type=body.session_type,
                stats=capture.stats,
                opposition=body.opposition,
                grid_position=body.grid_position,
                grid_size=body.grid_size,
            )
        except SessionConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except RaceResultError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if detect is not None:
            detect.reset_for_session()
        # Optional accuracy tee/log — no-op when accuracy is None / disabled.
        if accuracy is not None:
            try:
                accuracy.on_session_start(row["session_id"])
            except Exception:  # noqa: BLE001
                pass
        metrics.SESSIONS_STARTED.inc()
        metrics.SESSIONS_OPEN.set(1)
        return {"session": row}

    def _accuracy_on_session_end(session_id: str | None) -> None:
        if accuracy is None:
            return
        try:
            accuracy.on_session_end(session_id)
        except Exception:  # noqa: BLE001
            pass

    @app.patch("/api/sessions/{session_id}")
    def api_session_update(session_id: str, body: SessionUpdate) -> dict[str, Any]:
        """Persist track/car/notes and race opposition/grid while a session is running."""
        try:
            row = store.update_session(
                session_id,
                track=body.track,
                car=body.car,
                notes=body.notes,
                opposition=body.opposition,
                grid_position=body.grid_position,
                grid_size=body.grid_size,
            )
        except SessionNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except RaceResultError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"session": row}

    # Static path before {session_id} so "current" is not treated as an id.
    @app.post("/api/sessions/current/end")
    def api_session_end_current(
        body: SessionEnd | None = None,
    ) -> dict[str, Any]:
        meta = body or SessionEnd()
        try:
            row = store.end_current(
                track=meta.track,
                car=meta.car,
                notes=meta.notes,
                stats=capture.stats,
                opposition=meta.opposition,
                grid_position=meta.grid_position,
                finish_position=meta.finish_position,
                grid_size=meta.grid_size,
            )
        except SessionNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except RaceResultError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        _accuracy_on_session_end(row.get("session_id"))
        metrics.SESSIONS_ENDED.inc()
        metrics.SESSIONS_OPEN.set(0)
        return {"session": row}

    @app.post("/api/sessions/{session_id}/end")
    def api_session_end(
        session_id: str,
        body: SessionEnd | None = None,
    ) -> dict[str, Any]:
        meta = body or SessionEnd()
        try:
            row = store.end_session(
                session_id,
                track=meta.track,
                car=meta.car,
                notes=meta.notes,
                stats=capture.stats,
                opposition=meta.opposition,
                grid_position=meta.grid_position,
                finish_position=meta.finish_position,
                grid_size=meta.grid_size,
            )
        except SessionNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except SessionConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except RaceResultError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        _accuracy_on_session_end(session_id)
        metrics.SESSIONS_ENDED.inc()
        metrics.SESSIONS_OPEN.set(0)
        return {"session": row}

    # Accuracy HTTP API only when the feature object was wired (enabled at boot).
    if accuracy is not None:
        from ac_telemetry.accuracy.api import mount_accuracy_routes

        mount_accuracy_routes(
            app,
            settings=settings,
            store=store,
            lap_store=lap_store,
            accuracy=accuracy,
        )

    return app
