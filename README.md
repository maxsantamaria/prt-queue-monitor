# PRT Huechuraba queue monitor

Every 15 minutes (Mon–Sat, 06:30–16:30 Chile time; it opens 07:30 but people queue earlier) a GitHub Actions job grabs the
[PRT Huechuraba camera](https://www.prt.tuv.com/prt-huechuraba) snapshot, counts the vehicles in
the inspection lanes with YOLOv8s, and commits the result. The goal: find the days and times
with the shortest queue.

## Where things are

- `data/counts.csv` — one row per snapshot: time, weekday, day of month, vehicle count, status.
- `data/thumbs/<date>/<HHMM>.jpg` — annotated crop of the lanes for each snapshot (green = counted,
  grey = ignored, yellow = counting area, red = excluded parked spot). Use these to spot-check counts.
- Full-size images — attached to each workflow run as an artifact, kept 30 days.

## Files

- `counter.py` — counting area, excluded spots, model settings.
- `capture.py` — fetch, count, write CSV and thumbnail. `python capture.py --force` runs it now.
- `.github/workflows/capture.yml` — the schedule.

`status` values: `ok`, `fetch_failed` (camera returned nothing after 5 tries),
`stale_image` (camera image older than 10 minutes).
