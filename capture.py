"""Take one snapshot of the PRT Huechuraba camera, count waiting vehicles, append to data/counts.csv.

Usage: python capture.py [--force]   (--force skips the opening-hours and holiday checks)
"""
import csv
import io
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

import holidays
from PIL import Image

import counter

CAMERA_URL = "https://pti-cameras.cl.tuv.com/camaras/10.57.6.222_Cam08/imagen.jpg"
TZ = ZoneInfo("America/Santiago")
OPEN_DAYS = range(0, 6)          # Monday..Saturday
# 16:44 instead of 16:30: GitHub sometimes starts scheduled runs a few minutes late.
# Starts at 06:30 because people queue before the 07:30 opening.
OPEN_FROM, OPEN_TO = (6, 30), (16, 44)
ROOT = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(ROOT, "data", "counts.csv")
THUMB_DIR = os.path.join(ROOT, "data", "thumbs")
FULL_DIR = os.path.join(ROOT, "out")   # full-size images, uploaded as workflow artifacts
FIELDS = ["timestamp", "date", "weekday", "day_of_month", "time", "vehicles",
          "camera_age_s", "status"]
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
# The plant is closed on national holidays. The `holidays` package covers Chile's fixed and
# moved holidays; add here any extra day decreed later (e.g. an election day) as "YYYY-MM-DD".
CL_HOLIDAYS = holidays.Chile()
EXTRA_CLOSED_DAYS = {}   # {"YYYY-MM-DD": "reason"}


def holiday_name(day):
    """Name of the holiday on `day` (a date), or None if the plant should be open."""
    return EXTRA_CLOSED_DAYS.get(day.isoformat()) or CL_HOLIDAYS.get(day)


def is_open(now):
    hm = (now.hour, now.minute)
    return now.weekday() in OPEN_DAYS and OPEN_FROM <= hm <= OPEN_TO


# Seconds after the first attempt at which to try fetching the image. The quick retries cover the
# camera's occasional empty responses; the last one, about 5 minutes in, rescues short outages
# (on 2026-12-07 the camera server reset connections for stretches of 15 minutes to 2 hours).
RETRY_AT = [0, 5, 15, 30, 300]


def fetch_image():
    """Return (jpeg bytes, Last-Modified datetime or None). The camera sometimes returns an empty body."""
    start, last_err = time.monotonic(), None
    for at in RETRY_AT:
        wait = start + at - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            req = urllib.request.Request(f"{CAMERA_URL}?time={int(time.time() * 1000)}",
                                         headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
                lm = resp.headers.get("Last-Modified")
            Image.open(io.BytesIO(data)).verify()   # raises if empty / not a valid image
            return data, (parsedate_to_datetime(lm) if lm else None)
        except Exception as e:  # noqa: BLE001
            last_err = e
            print(f"fetch attempt at +{int(time.monotonic() - start)}s failed: {e}")
    raise RuntimeError(f"could not fetch a valid image: {last_err}")


def append_row(row):
    os.makedirs(os.path.dirname(CSV_PATH), exist_ok=True)
    new = not os.path.exists(CSV_PATH)
    with open(CSV_PATH, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)


def slot_already_recorded(now):
    """True if a successful capture already exists for this date and 15-minute slot.

    Two triggers start this job (cron-job.org on time, GitHub's own schedule as a backup),
    so without this check one slot could get two rows.
    """
    if not os.path.exists(CSV_PATH):
        return False
    date, slot = now.date().isoformat(), (now.hour * 60 + now.minute) // 15
    with open(CSV_PATH, newline="") as f:
        for r in csv.DictReader(f):
            if r["date"] == date and r["status"] == "ok":
                h, m = map(int, r["time"].split(":"))
                if (h * 60 + m) // 15 == slot:
                    return True
    return False


def main():
    now = datetime.now(TZ).replace(microsecond=0)
    force = "--force" in sys.argv
    if not force and not is_open(now):
        print(f"{now.isoformat()}: outside opening hours, skipping")
        return
    holiday = holiday_name(now.date())
    if not force and holiday:
        print(f"{now.isoformat()}: national holiday ({holiday}), plant closed, skipping")
        return
    if not force and slot_already_recorded(now):
        print(f"{now.isoformat()}: this 15-minute slot is already recorded, skipping")
        return
    row = {"timestamp": now.isoformat(), "date": now.date().isoformat(),
           "weekday": WEEKDAYS[now.weekday()], "day_of_month": now.day,
           "time": now.strftime("%H:%M"), "vehicles": "", "camera_age_s": "", "status": "ok"}
    try:
        data, last_mod = fetch_image()
    except RuntimeError as e:
        print(e)
        row["status"] = "fetch_failed"
        append_row(row)
        return
    if last_mod:
        age = int((datetime.now(timezone.utc) - last_mod).total_seconds())
        row["camera_age_s"] = age
        if age > 600:  # camera image older than 10 minutes: feed is frozen
            row["status"] = "stale_image"

    os.makedirs(FULL_DIR, exist_ok=True)
    stamp = now.strftime("%Y-%m-%d_%H%M")
    full_path = os.path.join(FULL_DIR, f"{stamp}.jpg")
    with open(full_path, "wb") as f:
        f.write(data)

    model = counter.load_model()
    n, thumb = counter.count(model, full_path)
    row["vehicles"] = n

    day_dir = os.path.join(THUMB_DIR, now.date().isoformat())
    os.makedirs(day_dir, exist_ok=True)
    thumb.resize((thumb.width // 2, thumb.height // 2)).save(
        os.path.join(day_dir, f"{now.strftime('%H%M')}.jpg"), quality=70)
    append_row(row)
    print(row)


if __name__ == "__main__":
    main()
