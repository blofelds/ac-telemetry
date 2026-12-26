# Features

Honest inventory of what ships now versus what is planned.

## Delivered

### Capture profiles

- Named profiles: **`pi2b`** (default) and **`pi5`** (placeholder).
- `pi2b` hard caps: ≤1280×720, ≤15 fps (default request 10 fps).
- Optional **MJPEG** preference for UVC devices (`prefer_mjpeg`).

### Capture backends

- **`v4l2`** — OpenCV `VideoCapture` on a UVC device (default; system OpenCV on Pi 2B).
- **`mock`** — synthetic frames at the profile FPS (`--backend mock` / `AC_TELEMETRY_BACKEND=mock`).
- **`file`** (alias **`video`**) — OpenCV `VideoCapture` on a clip, image, or image-sequence path (`file_path`, optional `loop`). Sandbox HITL: `config/sandbox_file.yaml` on port **8742** (never opens `/dev/video0`).

### Health and capture metrics

- `GET /health`, `GET /metrics`, `GET /api/status`.
- `/api/status` includes `detect` liveness (`enabled`, `running`, `alive`,
  `last_tick_age_s`, `health`: `ok` / `degraded` / `stopped`) so a dead or
  stalled detect loop is visible even when capture `running` stays true.
  Disabled detect reports `stopped` with `enabled=false` (not a crash alarm).

### Manual sessions (CSV)

- Create/end a session from the LAN UI or REST API with **track**, **car**, **notes**.
- Race sessions may record **Opposition** (Very Easy–Human), **starting grid** (1–16), **grid size** (1–16), and **finishing position** (0 = DNF). When grid size is set, starting grid and finish (other than 0) are capped at that size; otherwise places stay 1–16. Fields are optional on the API; practice and technique store blanks.
- Persist to `sessions.csv` (append-only; last write per id wins). Header migrate adds new columns without dropping rows.
- One open session at a time (409 on double-start).

### Lap times (CSV)

- Configurable `rois.lap_time` rectangle in YAML.
- Low-FPS detect worker (default 2 fps) with debounce and drop-under-pressure.
- Pluggable readers: **`mock`**, **`tesseract`** (YAML default), and **`template`** / `assetto_corsa` (OpenCV digit backup when OCR fails on AC block font).
- Modes: `last_lap` (default) or `current_timer` (record on timer reset).
- Persist rows to `laps.csv`; live state on UI + `GET /api/laps/current`.
- Metrics: detect latency, failures, drops, laps recorded, signal gauge.

### Phone-friendly UI

- Lap strip (displayed / last recorded / lap # / reader).
- Session start/end + history + capture status.
- Race form: Opposition slider, starting-grid stepper, and grid-size stepper, each starting from the previous session when history has values; end sheet finishing position starts at `0` (DNF). History, dossier, and Review session rows show e.g. `Hard · P4/16 → P2`.
- Review (`/review`) notes search is a case-insensitive substring of session notes, lap notes, track, and car. A query of four or more characters also matches a session_id prefix (`65e7`), never the middle of an id. A leading `-` with more text after it keeps sessions that lack that remainder (`-traffic`, `-65e7`). A lone `-` searches for a hyphen. `\-traffic` searches for the literal text `-traffic`. Track, car, and session-type filters still combine with the notes box.
- Review (`/review`) **Race results** tab, after Practice vs Race: local Grid / Size / Finish chips (Front is P1–P4; Size is 8 or fewer, or 16; Finish is Podium, Finished, or DNF) and a results list with date, grid, size, finish, places gained or lost, and a start-to-finish bar. Phone uses cards. Those chips apply only on that tab; the global filter bar and Overview stay unchanged.
- Review Pace Progression shows **Grid and finish place** under the lap-time chart. Race sessions only, P1 at the top, grid size on the axis, and DNF labelled with no finish point.
- Review Pace Progression session detail lists each lap with its time and the gap versus that session's best. The fastest lap reads **BEST**. Other gaps are signed thousandths with no `s` suffix, for example `+0.370`. The lap list has no column titles. Session rows show Best, Median, IQR, and Laps. Best-lap highlighting and Auto-trim stay as they are.
- Review session cards on Overview, Pace Progression, and All stints (phone) share one layout: a date · track · car title, then type pill, GT badge, short session hash, and a `0 laps` tag, then notes, the race result, and Best / Median / IQR / Laps. Pace Progression titles show the date only, because that view is already one Track and Car. All stints phone cards cut notes to one line; tap through to Pace Progression for the full note. On phone a date · track · car title sits on its own line, so the pill, GT badge and hash stay together.
- Review **All stints** is the last tab. It lists every session that passes the current Review filters, across every Track and Car combo: date, track, car, type, best, median, IQR, and laps on laptop; cards on phone. The short session hash sits beside the date on laptop and after the type pill on phone, as on the other Review lists. Click a row to set Track and Car and open that stint on Pace Progression. The shared filter bar is unchanged. Pace Progression stays a one-combo chart.
- Review theme: a bordered crescent button at the trailing end of the `/review` footer, after the build SHA, switches dark and Clean Light. The header has no **Clean Light** text button. Persistence stays in `localStorage` under `ac_telemetry_review_theme`.
- End sheet **Driven laps** uses that same stepper and tap-to-pick sheet (`0`–`99`), prefilled from the recorded stint count. Confirm still writes `Driven laps: N` into notes.
- **Detect** tile (separate from Capture): green `ok` while the loop ticks,
  amber `degraded` when the thread is dead or last tick is stale (~4× detect
  interval), muted `off` when detect is disabled in config.
- **ROI debug** at `/debug` — overlay + crop JPEGs from the capture handoff; **Download full-res ROI screenshot** (`/api/debug/rois.jpg`) for measuring pixels locally; **Save glyph** (`POST /api/debug/glyphs/save`) to cut real AC digit/colon/period PNGs from the live ROI; shows `last_error`.

### Ops sketch

- `deploy/ac-telemetry.service` + `deploy/install-systemd.sh` — system unit as non-root `User=pi` (`systemctl enable --now`); see [`../deploy/README.md`](../deploy/README.md).

### Card-native debug recording (bounded)

- In-app tee: `POST /api/debug/record/start|stop`, `GET /api/debug/record/status` — writes full capture frames (same numpy frames the detect thread sees) under `record_dir` (default `data/recordings/`, max 120s). Does **not** open a second `/dev/video0`.
- Offline helper: `scripts/record-card-native.sh` (ffmpeg) — **only when runtime capture is stopped** (HITL gate).
- Prefer clips under `~/ac-telemetry-testdata/card/` for ROI-accurate sandbox replays.

### Stint LAST accuracy (optional — default **off**)

- Isolated package `ac_telemetry/accuracy/` + YAML `accuracy.enabled` (env `AC_TELEMETRY_ACCURACY_ENABLED`).
- When enabled with a session: tiny `lap_time` ROI tee (≤3 JPEGs per hold by default) + full-rate OCR sample JSONL under `data/sessions/accuracy/<session_id>/`.
- After stint: confirm GT lap list → **write%** / **ocr-sample%** + every-lap `review.md` (target >99%).
- Confirm freezes OCR to `laps_written.csv` (once), rewrites that session’s customer `laps.csv` as contiguous GT (skips in, doubles out), and scores against the freeze — phone History shows a **GT confirmed** badge.
- Core detect/CSV unchanged when disabled. See [`STINT_ACCURACY.md`](STINT_ACCURACY.md) for enable / disable / rip-out.

## Not yet

| Area | Status |
| --- | --- |
| Sector times | Deferred unless cheap |
| Throttle, brake, speed, gear | Later (Pi 5 path) |
| Grafana starter | Later |
| SQLite | Later |
| Tailscale / auth | Later |
| Continuous / always-on video recording | Non-goal (bounded debug tee only) |

## Why this order

Sessions with human metadata come **before** lap rows so every lap has a parent session. CSV stays first so a 1 GB Pi does not need a database daemon. Mock lap reader proves the store/API/metrics path before spending Pi CPU on OCR.

## Development journey

- Capture proof + health/metrics first; sessions were briefly capture-tied stubs.
- Decoupled sessions from capture hooks; phone owns start/end.
- Lap detect runs on a **separate thread**, samples the latest frame, crops a tiny ROI, and never queues frames (drop old under pressure).
- Chose **mock** for early CSV/UI proof; YAML now defaults to **tesseract** once ROI is in place, with **template** as an optional backup for AC’s block font.
- Prefer **apt OpenCV + system-site-packages** on 2B after pip wheels SIGILL'd.
