"""Keep the "Madame du AOTW" Spotify playlist in sync with albums.csv.

Every album with an exact Spotify album link contributes all of its tracks, in
list order (album #1 first, newest pick last). The playlist is created on the
first run and its link is saved to playlist.json so the dashboard can show it.
Runs are safe to repeat: if the playlist already matches, nothing changes.

Needs secrets SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET, SPOTIFY_REFRESH_TOKEN.
"""
import base64
import csv
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from csvutil import RateLimited, wait_for_retry  # noqa: E402

CSV_PATH = "albums.csv"
PLAYLIST_FILE = "playlist.json"
NAME = os.environ.get("PLAYLIST_NAME", "Madame du AOTW")
DESCRIPTION = "Every Album of the Week pick, in order. Updated automatically."
ALBUM_RE = re.compile(r"^https://open\.spotify\.com/(?:intl-[a-z]+/)?album/([A-Za-z0-9]+)")
API = "https://api.spotify.com/v1"


def summary(text: str) -> None:
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


def access_token() -> str:
    cid, secret = os.environ["SPOTIFY_CLIENT_ID"], os.environ["SPOTIFY_CLIENT_SECRET"]
    auth = base64.b64encode(f"{cid}:{secret}".encode()).decode()
    req = urllib.request.Request(
        "https://accounts.spotify.com/api/token",
        data=urllib.parse.urlencode({"grant_type": "refresh_token",
                                     "refresh_token": os.environ["SPOTIFY_REFRESH_TOKEN"]}).encode(),
        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)["access_token"]


class Spotify:
    def __init__(self, token: str):
        self.token = token

    def call(self, method: str, url: str, body=None):
        if not url.startswith("http"):
            url = API + url
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(5):
            req = urllib.request.Request(url, data=data, method=method, headers={
                "Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    raw = r.read()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    wait_for_retry(e)
                    continue
                if e.code >= 500 and attempt < 4:
                    time.sleep(2)
                    continue
                e.body = e.read().decode(errors="replace")[:400]
                raise
        raise RateLimited("Spotify kept rate-limiting. Nothing was lost — run it again later.")


def album_track_uris(sp: Spotify, album_id: str) -> list:
    album = sp.call("GET", f"/albums/{album_id}")
    page = album.get("tracks", {}) or {}
    uris = [t["uri"] for t in page.get("items", []) if t and t.get("uri")]
    nxt = page.get("next")
    while nxt:
        page = sp.call("GET", nxt)
        uris += [t["uri"] for t in page.get("items", []) if t and t.get("uri")]
        nxt = page.get("next")
    return uris


def find_or_create_playlist(sp: Spotify) -> dict:
    saved = {}
    if os.path.exists(PLAYLIST_FILE):
        with open(PLAYLIST_FILE, encoding="utf-8") as fh:
            saved = json.load(fh)
    if saved.get("id"):
        try:
            pl = sp.call("GET", f"/playlists/{saved['id']}?fields=id,name,external_urls")
            return {"id": pl["id"], "url": pl["external_urls"]["spotify"], "name": pl.get("name", NAME)}
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            print("Saved playlist no longer exists; making a new one.")

    me = sp.call("GET", "/me")
    url = "/me/playlists?limit=50"
    while url:
        page = sp.call("GET", url)
        for pl in page.get("items", []):
            if pl and pl.get("name") == NAME and (pl.get("owner") or {}).get("id") == me.get("id"):
                return {"id": pl["id"], "url": pl["external_urls"]["spotify"], "name": NAME}
        url = page.get("next")

    pl = sp.call("POST", "/me/playlists", {"name": NAME, "description": DESCRIPTION, "public": True})
    print(f"Created playlist {NAME}")
    return {"id": pl["id"], "url": pl["external_urls"]["spotify"], "name": NAME}


def current_uris(sp: Spotify, playlist_id: str) -> list:
    uris, url = [], f"/playlists/{playlist_id}/items?limit=50"
    while url:
        page = sp.call("GET", url)
        for entry in page.get("items", []):
            item = (entry or {}).get("item") or (entry or {}).get("track") or {}
            if item.get("uri"):
                uris.append(item["uri"])
        url = page.get("next")
    return uris


def main() -> int:
    missing = [k for k in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REFRESH_TOKEN") if not os.environ.get(k)]
    if missing:
        summary("⏸️ **Playlist sync skipped** — missing secret(s): " + ", ".join(missing) +
                ". See the README section *Spotify playlist* for the one-time setup.")
        return 0
    # Skip all Spotify calls when the album list hasn't changed since the last sync
    # (this runs after every covers/details job, so most runs have nothing to do).
    with open(CSV_PATH, encoding="utf-8", newline="") as fh:
        ids = []
        for r in csv.DictReader(fh):
            m = ALBUM_RE.match((r.get("Spotify") or "").strip())
            if m and m.group(1) not in ids:
                ids.append(m.group(1))
    fingerprint = hashlib.sha1(",".join(ids).encode()).hexdigest()[:16]
    saved = {}
    if os.path.exists(PLAYLIST_FILE):
        with open(PLAYLIST_FILE, encoding="utf-8") as fh:
            saved = json.load(fh)
    if saved.get("id") and saved.get("albums") == fingerprint and os.environ.get("FORCE_SYNC") != "true":
        summary(f"✅ **{NAME}** — no album changes since the last sync, so nothing to do.")
        return 0

    try:
        sp = Spotify(access_token())
    except urllib.error.HTTPError as e:
        summary(f"❌ **Spotify sign-in failed** ({e.code}). The refresh token may have been revoked — "
                "run scripts/spotify_login.py again and update the SPOTIFY_REFRESH_TOKEN secret.")
        return 1

    with open(CSV_PATH, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    try:
        playlist = find_or_create_playlist(sp)
        wanted, seen, skipped = [], set(), []
        for r in rows:
            m = ALBUM_RE.match((r.get("Spotify") or "").strip())
            if not m:
                skipped.append(f"{r['Artist']} – {r['Album Name']}")
                continue
            if m.group(1) in seen:
                continue
            seen.add(m.group(1))
            try:
                wanted += album_track_uris(sp, m.group(1))
            except urllib.error.HTTPError as e:
                if e.code in (400, 404):
                    skipped.append(f"{r['Artist']} – {r['Album Name']} (album not found on Spotify)")
                    continue
                raise
            time.sleep(0.1)

        have = current_uris(sp, playlist["id"])
        if have == wanted:
            summary(f"✅ **{NAME}** is already up to date — {len(wanted)} tracks from {len(seen)} albums.")
        else:
            chunks = [wanted[i:i + 100] for i in range(0, len(wanted), 100)] or [[]]
            sp.call("PUT", f"/playlists/{playlist['id']}/items", {"uris": chunks[0]})
            for chunk in chunks[1:]:
                sp.call("POST", f"/playlists/{playlist['id']}/items", {"uris": chunk})
            summary(f"✅ **{NAME}** synced — {len(wanted)} tracks from {len(seen)} albums "
                    f"(was {len(have)} tracks).")
    except RateLimited as e:
        summary(f"⏸️ **Playlist not synced this time.** {e}")
        return 0
    except urllib.error.HTTPError as e:
        summary(f"❌ **Spotify refused a request** ({e.code} on {e.url.split('?')[0]}): {getattr(e, 'body', '')}")
        return 1

    playlist["albums"] = fingerprint                    # remember what was synced
    summary(f"\n[Open the playlist on Spotify]({playlist['url']})")
    if skipped:
        summary(f"\n{len(skipped)} album(s) aren't in the playlist because they have no exact Spotify link: "
                + "; ".join(skipped))

    old = None
    if os.path.exists(PLAYLIST_FILE):
        with open(PLAYLIST_FILE, encoding="utf-8") as fh:
            old = json.load(fh)
    if old != playlist:
        with open(PLAYLIST_FILE, "w", encoding="utf-8") as fh:
            json.dump(playlist, fh, indent=2)
            fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
