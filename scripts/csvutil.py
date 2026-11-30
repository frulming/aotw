"""Shared reading/writing of albums.csv for all the scripts.

- Columns always come out in a fixed order (extra columns are kept at the end).
- If a column name appears twice (it happened once), the first non-empty value
  wins and the duplicate is dropped, so links are never lost.
"""
import csv
from datetime import datetime, timezone

CSV_PATH = "albums.csv"
COLUMNS = ["Artist", "Album Name", "Band Member", "Spotify", "Cover", "Year", "Runtime", "Added"]


def read_albums(path: str = CSV_PATH):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        raw = list(csv.reader(fh))
    if not raw:
        return list(COLUMNS), []
    header = [h.strip() for h in raw[0]]
    rows = []
    for values in raw[1:]:
        if not any(v.strip() for v in values):
            continue
        row = {}
        for name, value in zip(header, values):
            value = value.strip()
            if name and (name not in row or (not row[name] and value)):
                row[name] = value
        rows.append(row)
    extras = [h for h in dict.fromkeys(header) if h and h not in COLUMNS]
    return COLUMNS + extras, rows


def write_albums(fields, rows, path: str = CSV_PATH) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(fields)
        for r in rows:
            w.writerow([(r.get(f) or "") for f in fields])


def today() -> str:
    """Today's date in Chicago (where the band is), as YYYY-MM-DD."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Chicago")).date().isoformat()
    except Exception:
        return datetime.now(timezone.utc).date().isoformat()
