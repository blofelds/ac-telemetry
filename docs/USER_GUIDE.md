# User guide

How to run **ac-telemetry**: capture (mock or V4L2), sessions, and lap-time logging.

## Requirements

- Python 3.11+
- For **mock** (laptop/CI): `ac-telemetry --backend mock` — no camera, no OpenCV
- For **V4L2 on Pi 2B** (YAML default): `apt` OpenCV + venv `--system-site-packages` (see below)
- Optional OCR: `tesseract-ocr` + `pip install -e ".[ocr]"`

## Install (laptop / mock)

```bash
git clone https://github.com/blofelds/ac-telemetry.git
cd ac-telemetry
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Install (Raspberry Pi 2B + real capture)

**Production layout** (matches [`deploy/ac-telemetry.service`](../deploy/ac-telemetry.service)): `/opt/ac-telemetry` owned by `pi`.

```bash
sudo apt update
sudo apt install -y python3-opencv python3-venv v4l-utils
# Optional later: tesseract-ocr

sudo mkdir -p /opt/ac-telemetry
sudo chown pi:pi /opt/ac-telemetry
# clone into /opt/ac-telemetry if empty, or:
cd /opt/ac-telemetry   # or ~/git/ac-telemetry for manual runs only
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -e .
sudo usermod -aG video pi   # re-login if newly added
```

**Do not** `pip install -e ".[capture]"` on the 2B — OpenCV/numpy wheels frequently die with **SIGILL**. Use distro OpenCV via `--system-site-packages` instead.

Prefer MJPEG (`prefer_mjpeg: true` in `config/default.yaml`) so USB2 is not flooded with raw YUYV.

## Run with mock capture

```bash
ac-telemetry --backend mock
# or: AC_TELEMETRY_BACKEND=mock ac-telemetry --host 127.0.0.1
```

1. Open `http://127.0.0.1:8741/` — lap strip + session form + capture status.
2. **Start session** (track / car / notes). Choose Practice, Race, or Technique.
3. For a **Race**, set **Opposition**, **Grid position** (1–16), and **Grid size** (1–16 cars). Those three start from the previous session (same history prefill as track and car) and stay editable until End.
4. With `detect.lap_time.reader: mock`, a synthetic lap appears every ~45s.
5. Check `data/sessions/laps.csv` and `GET /api/laps`.
6. **End session** when done. **Driven laps** uses the same minus/plus stepper as the race places; tap the number to pick `0`–`99`. It starts from the recorded stint count. Race end also asks for **Finishing position** (`0` = DNF, the default).
7. Open `http://127.0.0.1:8741/review` for session visualisations. The notes box is a case-insensitive substring search of session notes, lap notes, track, and car (`soft`, `tyre`, `out-lap`, `traffic`). A query of four or more characters also finds the session whose id starts with it, so the short hash shown beside a session (for example `65e7`) or a longer slice of the id finds that session; the middle of an id does not match. A query that starts with `-` and has more text after it keeps sessions that lack that remainder, for example `-traffic`, or `-65e7` to hide one session. A lone `-` still searches for a hyphen. Type `\-traffic` to search for the literal text `-traffic`. The **Race results** tab lists race grids and finishes from the current Review filters. Grid / Size / Finish chips on that tab do not change Overview or the other tabs. **Pace Progression** also charts race grid and finish place under the lap-time chart; DNF is labelled and has no finish point. Click a session row or chart point to open that session's laps. Each lap shows the time and the gap versus that session's best: **BEST** on the fastest lap, otherwise a signed thousandths gap such as `+0.370` with no `s` suffix and no column title. Session rows show Best, Median, IQR, and Laps. Auto-trim still strikes laps above 107% of the session best. The last tab, **All stints**, lists every session that passes the current Review filters, including every Track and Car combo. Laptop shows date, track, car, type, best, median, IQR, and laps; phone uses the same session cards as Overview, with notes cut to one line. Each row shows the four-character session hash beside the date (after the type pill on phone); type it into the notes box to find that session. Click a row to set Track and Car and open that stint on Pace Progression. Pace Progression itself stays a one-combo chart. The Review header has no theme text button. A small bordered crescent at the trailing end of the footer, after the build SHA, switches between the dark palette and Clean Light. The choice stays in this browser.

For faster mock laps while testing, set `detect.lap_time.mock_interval_seconds: 5` in YAML.

## Run with V4L2 on the Pi

```bash
v4l2-ctl --list-devices
# backend defaults to v4l2 in config/default.yaml
ac-telemetry
```

1. Open `http://<pi-ip>:8741/debug` and confirm the green box covers the **last-lap** digits (see [`ROI.md`](ROI.md)). Use **Download full-res ROI screenshot** to save a capture-resolution JPEG for measuring pixels (the page preview is scaled).
2. Adjust `rois.lap_time` in `config/default.yaml` if the scaled ROI is wrong, then restart.
3. Keep `reader: mock` until capture is stable; then try `tesseract`. If OCR fails on AC’s block font, switch to `template` — but **bundled `ac_*` PNGs may be ACC (wrong game)**. Prefer live Pi set `templates/lap_time_digits/ac_720p_pi` (complete 0–9 + `:` / `.`; digit span + separator recovery ship); VLC `ac_720p_capture` can mis-rank lookalikes on soft MJPEG (see [`ROI.md`](ROI.md)).
4. Start a session from the phone UI before you drive.

### systemd (boot + survive logout)

System unit runs as **non-root** `User=pi` (not root). Full steps: [`../deploy/README.md`](../deploy/README.md).

```bash
# After /opt/ac-telemetry + .venv exist and pi is in group video:
sudo ./deploy/install-systemd.sh
# or:
#   sudo install -m 644 deploy/ac-telemetry.service /etc/systemd/system/
#   sudo systemctl daemon-reload
#   sudo systemctl enable --now ac-telemetry.service

sudo systemctl status ac-telemetry
sudo journalctl -u ac-telemetry -f
```

If the clone is not under `/opt/ac-telemetry`, edit `WorkingDirectory`, `ExecStart`, `ReadWritePaths`, and `ProtectHome` in the unit before enable (see deploy README).

## Lap times

| Piece | Detail |
| --- | --- |
| ROI | `rois.lap_time` — completed last-lap HUD (see [`ROI.md`](ROI.md)) |
| Detect FPS | `detect.fps` (default 2) — separate from capture FPS |
| Readers | `mock` · `tesseract` (default) · `template` / `assetto_corsa` (OpenCV backup) |
| Modes | `last_lap` (record when last-lap text changes) or `current_timer` (record on reset) |
| CSV | `data/sessions/laps.csv` |
| Live | UI lap strip + `GET /api/laps/current` |
| Calibrate | `/debug` (download full-res + **Save glyph**) · `/api/debug/rois.jpg` · `POST /api/debug/glyphs/save` · `/api/debug/frame.jpg` |
| Detect dump | `/api/debug/detect/last.json` + `last_roi.png` + `last_mask.png` — exact failed crop (see [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md)) |
| Card-native video | Bounded in-app tee `/api/debug/record/*` (live) or `scripts/record-card-native.sh` (runtime **stopped**) |

**Reader choice:** prove the path with `mock`, calibrate ROI, try `tesseract`.
Use `template` only as a backup when OCR misreads the AC block font. Bundled
templates under `templates/lap_time_digits/ac_*` may be ACC — capture real AC
glyphs with **/debug → Save glyph** (see [`ROI.md`](ROI.md)). PNGs do not help
Tesseract.

Laps are written only while a session is open. If the UI shows `—`, check
`last_error` on `/debug` (OCR/template miss, wrong ROI, no session, or reader error).
If the error is `no glyphs matched in ROI`, pull the **detect dump** checklist in
[`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) before changing matcher settings.

## Card-native session recording (duplicate LAST / lap glitches)

When LAST is re-read as new laps (same time repeating, skipped lap, extra lap
count), capture **card-native video + detect dumps** in the same window — do not
debug from PS5 downscales alone.

### While runtime is live (preferred — no second `/dev/video0`)

```bash
PI="${PI:-http://127.0.0.1:8741}"
# Optional: write straight into testdata (else data/recordings/ under the cwd)
# export AC_TELEMETRY_RECORD_DIR=$HOME/ac-telemetry-testdata/card   # before start

# Start a bounded tee (default 60s, max 120s) — full 1280×720 frames
curl -sS -X POST "$PI/api/debug/record/start" \
  -H 'Content-Type: application/json' \
  -d '{"duration_seconds":90}'

# …drive through the glitch…

# When LAST misbehaves, also pull dumps immediately:
BUNDLE=$HOME/ac-detect-dump-$(date +%Y%m%d-%H%M%S)
mkdir -p "$BUNDLE" && cd "$BUNDLE"
curl -sS "$PI/api/debug/detect/last.json" -o last.json
curl -sS "$PI/api/debug/detect/last_roi.png" -o last_roi.png
curl -sS "$PI/api/debug/detect/last_mask.png" -o last_mask.png
curl -sS "$PI/api/status" -o status.json

# Stop early if needed (otherwise auto-stops at duration)
curl -sS -X POST "$PI/api/debug/record/stop"
curl -sS "$PI/api/debug/record/status"
```

Move/copy the `.mjpeg` (or `.avi` fallback) from `data/recordings/` (or configured `record_dir`) into
`~/ac-telemetry-testdata/card/` and note ground-truth LAST times.

### When runtime capture is stopped (HITL)

```bash
# Ask before stopping live capture — fights /dev/video0 otherwise
./scripts/record-card-native.sh 60 ~/ac-telemetry-testdata/card
```

## Sessions API

```bash
curl -s -X POST http://127.0.0.1:8741/api/sessions \
  -H 'Content-Type: application/json' \
  -d '{"track":"Monza","car":"Ferrari 488 GT3","notes":"","session_type":"r","opposition":"h","grid_position":4,"grid_size":16}'

curl -s http://127.0.0.1:8741/api/laps/current
curl -s http://127.0.0.1:8741/api/laps
curl -s -X POST http://127.0.0.1:8741/api/sessions/current/end
```

## Metrics

Scrape `GET /metrics`. Lap-related names:

- `ac_telemetry_detect_latency_seconds`
- `ac_telemetry_detect_failures_total`
- `ac_telemetry_detect_drops_total`
- `ac_telemetry_laps_recorded_total`
- `ac_telemetry_signal_lap_time_ms`

## Stint accuracy review (optional)

Default **off** — no ROI tee or OCR logging cost. Enable only for accuracy stints
aimed at **>99%** LAST (review every lap). See [`STINT_ACCURACY.md`](STINT_ACCURACY.md)
for enable/disable/remove, file layout, and GT → write% / ocr-sample% workflow.

## Next reading

- [FEATURES.md](FEATURES.md) — delivered vs planned
- [STINT_ACCURACY.md](STINT_ACCURACY.md) — optional every-lap ROI tee + scores
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md) — Pi install, black frames, OCR misses
- [ARCHITECTURE.md](ARCHITECTURE.md) — detect thread + CSV shape
