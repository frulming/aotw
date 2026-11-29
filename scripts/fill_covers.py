"""Fill the Cover column in albums.csv for albums that have an exact Spotify link.

Uses Spotify's public oEmbed endpoint (no API keys needed) to get each album's
cover image URL. Rows that already have a cover, or that have no exact Spotify
album link, are left alone. Writes changed=true/false to GITHUB_OUTPUT.
"""
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

CSV_PATH = "albums.csv"
ALBUM_RE = re.compile(r"^https://open\.spotify\.com/(intl-[a-z]+/)?album/[A-Za-z0-9]+")


def cover_for(link: str) -> str:
    url = "https://open.spotify.com/oembed?" + urllib.parse.urlencode({"url": link})
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "album-of-the-week/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r).get("thumbnail_url", "") or ""
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(int(e.headers.get("Retry-After", "2")) + 1)
                continue
            return ""
        except urllib.error.URLError:
            time.sleep(2)
    return ""


def main() -> int:
    with open(CSV_PATH, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    for col in ("Spotify", "Cover"):
        if col not in fields:
            fields.append(col)

    filled, failed = 0, []
    for r in rows:
        link = (r.get("Spotify") or "").strip()
        if (r.get("Cover") or "").strip() or not ALBUM_RE.match(link):
            continue
        cover = cover_for(link)
        time.sleep(0.2)
        if cover:
            r["Cover"] = cover
            filled += 1
            print(f"cover: {r['Artist']} – {r['Album Name']}")
        else:
            failed.append(f"{r['Artist']} – {r['Album Name']}")

    if filled:
        with open(CSV_PATH, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n", restval="")
            w.writeheader()
            w.writerows({k: (v or "") for k, v in r.items() if k in fields} for r in rows)

    msg = f"Covers added: {filled}" + (f" · couldn't get a cover for {len(failed)}: " + "; ".join(failed) if failed else "")
    print(msg)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(f"### Album covers\n\n{msg}\n")
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as fh:
        fh.write(f"changed={'true' if filled else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
