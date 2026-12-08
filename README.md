# PRT Huechuraba queue monitor

Every 15 minutes (Mon–Sat, 06:30–16:30 Chile time; it opens 07:30 but people queue earlier) a GitHub Actions job grabs the
[PRT Huechuraba camera](https://www.prt.tuv.com/prt-huechuraba) snapshot, counts the vehicles in
the inspection lanes with YOLO11m, and commits the result. The goal: find the days and times
with the shortest queue. Chilean national holidays are skipped (the plant is closed), using the
[`holidays`](https://pypi.org/project/holidays/) package plus `EXTRA_CLOSED_DAYS` in `capture.py` for days decreed later.

## Where things are

- `data/counts.csv` — one row per snapshot: time, weekday, day of month, vehicle count, status.
- `data/thumbs/<date>/<HHMM>.jpg` — annotated crop of the lanes for each snapshot (green = counted,
  grey = ignored, yellow = counting area, red = excluded parked spot). Use these to spot-check counts.
- Full-size images — attached to each workflow run as an artifact, kept 90 days.

## Files

- `counter.py` — counting area, excluded spots, model settings.
- `capture.py` — fetch, count, write CSV and thumbnail. `python capture.py --force` runs it now.
- `.github/workflows/capture.yml` — the schedule.

`status` values: `ok`, `fetch_failed` (camera returned nothing after 5 tries),
`stale_image` (camera image older than 10 minutes).

## Dashboard

`index.html` is served by GitHub Pages at https://maxsantamaria.github.io/prt-queue-monitor/.
It reads `data/counts.csv` in the browser, so it updates with every capture (Pages redeploys
after each commit, usually within a minute or two). The open page re-reads the CSV every 5 minutes.
