# AC Telemetry — Documentation Index

Documentation follows the same **layout philosophy** as [blofelds/acc-telemetry](https://github.com/blofelds/acc-telemetry): explain why, preserve the journey, progressive disclosure.

## Start Here

1. **[../README.md](../README.md)** — Product overview, Pi 2B install, lap times + metrics
2. **[USER_GUIDE.md](USER_GUIDE.md)** — Running the service, sessions, lap CSV
3. **[FEATURES.md](FEATURES.md)** — What exists vs what is planned

## Core documentation

### For users

- **[USER_GUIDE.md](USER_GUIDE.md)** — Install (incl. Pi 2B apt OpenCV), mock/V4L2, laps
- **[FEATURES.md](FEATURES.md)** — Delivered capabilities and roadmap boundaries
- **[TROUBLESHOOTING.md](TROUBLESHOOTING.md)** — uvloop, SIGILL, ROI/OCR, black frames
- **[ROI.md](ROI.md)** — `rois.lap_time` / last-lap mapping + future HUD keys

### For developers

- **[ARCHITECTURE.md](ARCHITECTURE.md)** — Capture + detect threads, CSV model
- **[PROJECT_SUMMARY.md](PROJECT_SUMMARY.md)** — Orientation for new contributors

## Specialized topics

- **[ROI.md](ROI.md)** — Last-lap ROI, `/debug` calibration, acc-telemetry HUD keys
- **[ACCURACY_HISTORY.md](ACCURACY_HISTORY.md)** — Full-video replay history schema + two-layer measurement
- **[STINT_ACCURACY.md](STINT_ACCURACY.md)** — Optional session ROI tee + GT write%/ocr-sample%

Candidates as work lands:

- Capture device notes / known-good SKUs (after hardware validation)
- Per-track ROI packs
- Prometheus / Grafana consumers
- CSV → SQLite migration notes

## Quick reference (“I want to…”)

| Goal | Where |
| --- | --- |
| Run without hardware | [USER_GUIDE.md](USER_GUIDE.md) · mock backend |
| Pi 2B OpenCV without SIGILL | [TROUBLESHOOTING.md](TROUBLESHOOTING.md) · apt + system-site-packages |
| Start a session + see laps | `http://<host>:8741/` · [USER_GUIDE.md](USER_GUIDE.md) |
| Review race grids and finishes | `http://<host>:8741/review` · Race results tab · Pace Progression finish chart · [USER_GUIDE.md](USER_GUIDE.md) |
| List every filtered stint across combos | `http://<host>:8741/review` · All stints tab · [USER_GUIDE.md](USER_GUIDE.md) |
| Search Review notes, including sessions without a word | `http://<host>:8741/review` notes box · `-traffic` · [USER_GUIDE.md](USER_GUIDE.md) |
| Find a Review session by its short hash | `http://<host>:8741/review` notes box · `65e7` or `-65e7` · [USER_GUIDE.md](USER_GUIDE.md) |
| Switch Review dark / Clean Light | `/review` footer crescent after the build SHA · [USER_GUIDE.md](USER_GUIDE.md) |
| Read Pace Progression lap gaps versus session best | `http://<host>:8741/review` · Pace Progression session detail · [USER_GUIDE.md](USER_GUIDE.md) |
| List laps via API | `GET /api/laps` · [FEATURES.md](FEATURES.md) |
| Scrape Prometheus | `GET /metrics` · [FEATURES.md](FEATURES.md) |
| Calibrate lap ROI | `http://<host>:8741/debug` · [ROI.md](ROI.md) |
| Pull last detect dump (failure ROI/mask/scores) | [TROUBLESHOOTING.md](TROUBLESHOOTING.md) · `/api/debug/detect/last.*` |
| Understand detect thread | [ARCHITECTURE.md](ARCHITECTURE.md) |

## Changelog (docs)

| Date | Change |
| --- | --- |
| 2026-12-26 | Review Overview, Pace Progression, and All stints phone share one session card |
| 2026-12-26 | Review All stints rows show the session hash beside the date |
| 2026-12-26 | Review notes search matches a session id prefix of four or more characters (`65e7`, `-65e7`) |
| 2026-12-26 | Review Pace Progression session detail shows each lap gap versus session best |
| 2026-12-26 | Review footer crescent switches dark and Clean Light after the build SHA |
| 2026-12-26 | Review All stints tab lists every filtered session across Track and Car combos |
| 2026-12-26 | Review notes search: leading minus for absence (`-traffic`) |
| 2026-12-23 | Review Pace Progression grid and finish place chart |
| 2026-12-23 | Review Race results tab with local Grid / Size / Finish chips |
| 2026-10-01 | Detect dump endpoints: last.json / last_roi.png / last_mask.png checklist |
| 2026-09-28 | ROI debug helper; `rois.lap_time` / last-lap docs; v4l2 default backend |
| 2026-09-27 | Lap times: ROI, readers, CSV, metrics; Pi 2B apt OpenCV notes |
| 2026-09-26 | Pi 2B install: plain uvicorn / no uvloop hang note |
| 2026-09-24 | Foundation stubs: index + core user/dev docs |
