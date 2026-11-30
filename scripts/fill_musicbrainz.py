"""Backup source for release year, runtime and genre: MusicBrainz (free, no keys).

Fills only what Spotify can't:
  - albums with no Spotify album link (e.g. Bandcamp) → year, runtime, genre
  - albums Spotify already handled but left gaps     → just the missing pieces (usually genre)
Albums with a Spotify link that Spotify hasn't reached yet are left for Spotify, which
gives exact data. MusicBrainz throttles shared servers like GitHub's, so this step is
deliberately gentle: a few albums per run, slow pacing, and it gives up quickly.
Each album is tried once (the "MB Checked" column records when), so misses don't
keep costing time. Values you typed yourself are never replaced. When the Spotify
step later handles an album, its exact data replaces anything filled in here.

MusicBrainz asks for at most one request per second and a descriptive User-Agent.
"""
import difflib
import json
import socket
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from csvutil import RateLimited, read_albums, today, wait_for_retry, write_albums  # noqa: E402

API = "https://musicbrainz.org/ws/2"
UA = "AlbumOfTheWeek/1.0 ( https://github.com/frulming/aotw )"
TIME_BUDGET = int(os.environ.get("MB_TIME_BUDGET", "150"))   # seconds per run
MAX_ALBUMS = int(os.environ.get("MB_MAX_ALBUMS", "10"))       # albums per run; the rest wait for the next run
PACE = 2.0                                                     # seconds between requests
SPOTIFY_ALBUM = re.compile(r"^https://open\.spotify\.com/(?:intl-[a-z]+/)?album/[A-Za-z0-9]+")
_last = [0.0]


class Unreachable(Exception):
    """MusicBrainz couldn't be reached or answered with something unexpected."""


def get(path: str, **params) -> dict:
    params["fmt"] = "json"
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    for attempt in range(4):
        wait = PACE - (time.monotonic() - _last[0])         # be gentle with MusicBrainz
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=12) as r:
                raw = r.read()
            try:
                return json.loads(raw)
            except ValueError:
                raise Unreachable(f"MusicBrainz sent back something that isn't data ({raw[:80]!r}…)")
        except urllib.error.HTTPError as e:
            if e.code in (429, 503):
                wait_for_retry(e)
                continue
            if e.code >= 500 and attempt < 3:
                time.sleep(3)
                continue
            raise
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as e:
            if attempt < 1:                                  # one quick retry, then give up on this album
                time.sleep(3)
                continue
            raise Unreachable(f"couldn't reach MusicBrainz ({getattr(e, 'reason', e)})")
    raise RateLimited("MusicBrainz kept saying it was busy. Nothing was lost — it'll try again next run.")


# ---- matching -----------------------------------------------------------------
NOISE = re.compile(r"\b(deluxe|expanded|remaster(ed)?|anniversary|edition|version|bonus|tracks?|reissue|special|\d{4})\b")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("&", " and ")
    s = re.sub(r"[\(\[].*?[\)\]]", " ", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return " ".join(NOISE.sub(" ", s).split())


def similar(a: str, b: str) -> float:
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if (a in b or b in a) and min(len(a), len(b)) >= 4:
        return 0.92
    return difflib.SequenceMatcher(None, a, b).ratio()


def credit(rg: dict) -> str:
    return "".join(c.get("name", "") + c.get("joinphrase", "") for c in rg.get("artist-credit") or [])


def find_release_group(artist: str, album: str):
    q = f'releasegroup:"{album}" AND artist:"{artist}"'
    if norm(artist) in ("various artists", "various"):
        q = f'releasegroup:"{album}"'
    res = get("release-group", query=q, limit=8)
    best, best_score = None, 0.0
    for rg in res.get("release-groups") or []:
        a = 1.0 if norm(artist) in ("various artists", "various") else similar(artist, credit(rg))
        t = similar(album, rg.get("title", ""))
        score = min(a, t) + (0.02 if rg.get("primary-type") == "Album" else 0)
        if score > best_score:
            best, best_score = rg, score
    return (best, best_score) if best_score >= 0.85 else (None, best_score)


def details(rg_id: str):
    rg = get(f"release-group/{rg_id}", inc="genres+releases")
    year = (rg.get("first-release-date") or "")[:4]
    genres = sorted(rg.get("genres") or [], key=lambda g: -g.get("count", 0))
    genre = "; ".join(g["name"] for g in genres[:3] if g.get("name"))
    runtime = ""
    releases = sorted(rg.get("releases") or [],
                      key=lambda r: (r.get("status") != "Official", r.get("date") or "9999"))
    for rel in releases[:2]:                               # the earliest official release usually has track lengths
        r = get(f"release/{rel['id']}", inc="recordings")
        ms = sum((t.get("length") or 0) for m in r.get("media") or [] for t in m.get("tracks") or [])
        if ms:
            runtime = str(round(ms / 60000))
            break
    return (year if re.fullmatch(r"\d{4}", year) else ""), runtime, genre


# ---- main -----------------------------------------------------------------------
def summary(text: str) -> None:
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


def main() -> int:
    fields, rows = read_albums()
    started = time.monotonic()
    todo = []
    for r in rows:
        if r.get("MB Checked") or (r.get("Year") and r.get("Runtime") and r.get("Genre")):
            continue                                      # already tried, or nothing missing
        from_spotify = r.get("Details From") == "spotify"
        has_spotify = bool(SPOTIFY_ALBUM.match(r.get("Spotify", "")))
        if has_spotify and not from_spotify:
            continue                                      # leave it for Spotify, which has exact data
        todo.append((r, from_spotify))
    todo = todo[:MAX_ALBUMS]

    filled, missed, stopped, lines, processed, trouble, errors = 0, [], "", [], 0, 0, []
    for r, genre_only in todo:
        if time.monotonic() - started > TIME_BUDGET:
            stopped = "Ran out of time for this run — the rest will be tried next time."
            break
        label = f"{r['Artist']} – {r['Album Name']}"
        processed += 1
        try:
            rg, score = find_release_group(r["Artist"], r["Album Name"])
            if not rg:
                missed.append(label)
                r["MB Checked"] = today()
                continue
            year, runtime, genre = details(rg["id"])
        except RateLimited as e:
            stopped = str(e)
            break
        except urllib.error.HTTPError as e:
            errors.append(f"{label}: MusicBrainz error {e.code}")
            continue                                      # not marked checked; try again next run
        except Unreachable as e:
            errors.append(f"{label}: {e}")
            trouble += 1
            if trouble >= 2:
                stopped = f"Stopped early: {e}. Nothing was lost — it'll try again next run."
                break
            continue
        except Exception as e:                            # anything unexpected: skip this album, keep going
            errors.append(f"{label}: {type(e).__name__}: {e}")
            continue
        trouble = 0
        got = []
        if True:                                          # only ever fills empty fields
            if not r.get("Year") and year:
                r["Year"] = year; got.append(year)
            if not r.get("Runtime") and runtime:
                r["Runtime"] = runtime; got.append(f"{runtime} min")
        if not r.get("Genre") and genre:
            r["Genre"] = genre; got.append(genre)
        if got and not r.get("Details From"):
            r["Details From"] = "musicbrainz"
        r["MB Checked"] = today()
        if got:
            filled += 1
            lines.append(f"{label}: {' · '.join(got)}")
        else:
            missed.append(f"{label} (found, but no year/runtime/genre listed)")

    if processed:
        for extra in ("Details From", "MB Checked"):
            if extra not in fields:
                fields.append(extra)
        write_albums(fields, rows)

    if not todo:
        summary("### MusicBrainz backup\n\nNothing missing — no lookups needed.")
        return 0
    summary(f"### MusicBrainz backup\n\nFilled details for {filled} album(s) from MusicBrainz."
            + (f" {stopped}" if stopped else ""))
    if lines:
        summary("".join(f"\n- {line}" for line in lines))
    if errors:
        summary(f"\n⚠️ {len(errors)} lookup(s) hit a problem and will be retried next run:"
                + "".join(f"\n- {e}" for e in errors[:15]))
    if missed:
        summary(f"\nNo match for {len(missed)} (they won't be retried; add details with ✏️ if you like): "
                + "; ".join(missed))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:                               # never fail the whole workflow over the backup source
        summary(f"### MusicBrainz backup\n\n⚠️ Skipped this time — {type(e).__name__}: {e}")
        sys.exit(0)
