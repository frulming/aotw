"""Fill the Year and Runtime columns from Spotify for albums with a Spotify link,
and tidy up artist/album names to Spotify's official spelling.

- Year    = the album's release year (e.g. 2016)
- Runtime = total length in minutes (e.g. 41)
- Genre   = the main artist's genres from Spotify (up to 3, separated by "; "),
            looked up together with year/runtime. Genres you type yourself are kept.
- Artist Link = the main artist's Spotify page (so the dashboard can link to it).
- Names   = cleaned ONCE per album, the first time Spotify handles it.
            After that, names you edit yourself are kept.

Spotify is the authority: each album with a Spotify link is handled once (the
"Details From" column then says "spotify"). Values the MusicBrainz backup filled in
earlier are replaced with Spotify's; values you typed yourself are kept.
            Set FIX_NAMES=false to turn the name cleanup off.

Only empty cells are filled; anything already there (including values you typed
yourself) is left alone. Needs SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET; if
they're missing the script does nothing. Writes changed=true/false to GITHUB_OUTPUT.
"""
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from csvutil import RateLimited, read_albums, wait_for_retry, write_albums  # noqa: E402

ALBUM_RE = re.compile(r"^https://open\.spotify\.com/(?:intl-[a-z]+/)?album/([A-Za-z0-9]+)")


def output(changed: bool, msg: str, renames=None) -> None:
    print(msg)
    for line in renames or []:
        print("  renamed:", line)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(f"### Release year & runtime\n\n{msg}\n")
            if renames:
                fh.write(f"\n### Names tidied to Spotify's spelling ({len(renames)})\n\n"
                         "Don't like one? Edit it on the dashboard (✏️) — it won't be changed again.\n\n")
                fh.write("".join(f"- {line}\n" for line in renames))
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as fh:
        fh.write(f"changed={'true' if changed else 'false'}\n")


def get_token(cid: str, secret: str) -> str:
    auth = base64.b64encode(f"{cid}:{secret}".encode()).decode()
    req = urllib.request.Request("https://accounts.spotify.com/api/token", data=b"grant_type=client_credentials",
                                 headers={"Authorization": f"Basic {auth}",
                                          "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)["access_token"]


def get(token: str, url: str) -> dict:
    for attempt in range(5):
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait_for_retry(e)
                continue
            if e.code >= 500 and attempt < 4:
                time.sleep(2)
                continue
            raise
    raise RateLimited("Spotify kept rate-limiting. Nothing was lost — run it again later.")


def album_details(token: str, album_id: str):
    album = get(token, f"https://api.spotify.com/v1/albums/{album_id}")
    year = (album.get("release_date") or "")[:4]
    page = album.get("tracks") or {}
    ms = sum((t or {}).get("duration_ms", 0) for t in page.get("items", []))
    nxt = page.get("next")
    while nxt:
        page = get(token, nxt)
        ms += sum((t or {}).get("duration_ms", 0) for t in page.get("items", []))
        nxt = page.get("next")
    runtime = str(round(ms / 60000)) if ms else ""
    name = (album.get("name") or "").strip()
    artists = ", ".join(a.get("name", "").strip() for a in album.get("artists") or [] if a.get("name"))
    first_artist = ((album.get("artists") or [{}])[0] or {}).get("id", "")
    return (year if re.fullmatch(r"\d{4}", year) else ""), runtime, name, artists, first_artist


def artist_genres(token: str, artist_id: str) -> str:
    if not artist_id:
        return ""
    artist = get(token, f"https://api.spotify.com/v1/artists/{artist_id}")
    genres = [g.strip() for g in artist.get("genres") or [] if g and g.strip()]
    return "; ".join(genres[:3])


def main() -> int:
    cid, secret = os.environ.get("SPOTIFY_CLIENT_ID", ""), os.environ.get("SPOTIFY_CLIENT_SECRET", "")
    if not cid or not secret:
        output(False, "Skipped — Spotify keys aren't set up (SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET).")
        return 0
    try:
        token = get_token(cid, secret)
    except urllib.error.HTTPError as e:
        output(False, f"Skipped — Spotify rejected the app keys ({e.code}).")
        return 0

    fix_names = os.environ.get("FIX_NAMES", "true").lower() != "false"
    fields, rows = read_albums()
    filled, failed, stopped, renames, no_genre = 0, [], "", [], 0
    for r in rows:
        m = ALBUM_RE.match(r.get("Spotify", ""))
        if not m or r.get("Details From") == "spotify":
            continue   # already handled by Spotify (once per album, to spare Spotify's rate limit)
        first_time = True
        from_mb = r.get("Details From") == "musicbrainz"   # MusicBrainz guesses get replaced
        try:
            year, runtime, sp_album, sp_artist, artist_id = album_details(token, m.group(1))
            genre = "" if (r.get("Genre") and not from_mb) else artist_genres(token, artist_id)
        except RateLimited as e:
            stopped = str(e)
            break
        except urllib.error.HTTPError as e:
            failed.append(f"{r['Artist']} – {r['Album Name']} ({e.code})")
            continue
        changed = False
        if year and (not r.get("Year") or from_mb) and r.get("Year") != year:
            r["Year"] = year; changed = True
        if runtime and (not r.get("Runtime") or from_mb) and r.get("Runtime") != runtime:
            r["Runtime"] = runtime; changed = True
        if genre and (not r.get("Genre") or from_mb) and r.get("Genre") != genre:
            r["Genre"] = genre; changed = True
        if artist_id and not r.get("Artist Link"):
            r["Artist Link"] = f"https://open.spotify.com/artist/{artist_id}"; changed = True
        elif not r.get("Genre"):
            no_genre += 1
        if fix_names and first_time:
            before = f"{r['Artist']} – {r['Album Name']}"
            if sp_artist and sp_artist != r["Artist"]:
                r["Artist"] = sp_artist; changed = True
            if sp_album and sp_album != r["Album Name"]:
                r["Album Name"] = sp_album; changed = True
            after = f"{r['Artist']} – {r['Album Name']}"
            if after != before:
                renames.append(f"{before} → **{after}**")
        r["Details From"] = "spotify"; changed = True
        if changed:
            filled += 1
            print(f"{r['Artist']} – {r['Album Name']}: {year} · {runtime} min")
        time.sleep(0.35)

    if filled:
        write_albums(fields, rows)
    msg = f"Filled release year / runtime for {filled} album(s)."
    if stopped:
        msg += f" Stopped early: {stopped} The ones already filled were saved."
    if failed:
        msg += f" Couldn't look up {len(failed)}: " + "; ".join(failed)
    if renames:
        msg += f" Tidied {len(renames)} name(s) to Spotify's spelling."
    if no_genre:
        msg += (f" Spotify had no genres for {no_genre} album(s) — you can type one in the edit pop-up (✏️)."
                + (" (Spotify may no longer share genres with new apps.)" if no_genre == filled else ""))
    output(bool(filled), msg, renames)
    return 0


if __name__ == "__main__":
    sys.exit(main())
