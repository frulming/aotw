"""Fill in missing Spotify album links in albums.csv using the Spotify Web API.

- Only rows with an empty Spotify cell are touched; links already there are kept.
- A link is only filled in when the match is confident (artist + album name agree).
  Anything uncertain is left blank and listed in the run summary for you to check.
- Needs SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET (repo secrets).
- Set DRY_RUN=true to preview matches without changing the file.
"""
import base64
import csv
import difflib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

CSV_PATH = "albums.csv"
COLUMNS = ["Artist", "Album Name", "Band Member", "Spotify"]
SUMMARY = os.environ.get("GITHUB_STEP_SUMMARY")


def get_token(client_id: str, client_secret: str) -> str:
    auth = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    req = urllib.request.Request(
        "https://accounts.spotify.com/api/token",
        data=b"grant_type=client_credentials",
        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)["access_token"]


class SpotifyRefused(Exception):
    pass


def search_albums(token: str, query: str) -> list:
    url = "https://api.spotify.com/v1/search?" + urllib.parse.urlencode({"q": query, "type": "album", "limit": 10})
    for attempt in range(5):
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r).get("albums", {}).get("items", [])
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(int(e.headers.get("Retry-After", "3")) + 1)
                continue
            if e.code in (401, 403):
                body = e.read().decode(errors="replace")[:300]
                raise SpotifyRefused(f"Spotify refused the search ({e.code}): {body}")
            if e.code >= 500 and attempt < 4:
                time.sleep(2)
                continue
            raise
    return []


# ---- matching ---------------------------------------------------------------
NOISE = re.compile(
    r"\b(deluxe|expanded|remaster(ed)?|anniversary|edition|version|bonus|tracks?|original|soundtrack|ost|"
    r"\d{4}|reissue|special|collector'?s)\b")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("&", " and ")
    s = re.sub(r"[\(\[].*?[\)\]]", " ", s)          # drop "(Deluxe Edition)" etc.
    s = re.sub(r"[^\w\s]", " ", s)
    return " ".join(s.split())


def loose(s: str) -> str:
    return " ".join(NOISE.sub(" ", norm(s)).split()) or norm(s)


def similar(a: str, b: str) -> float:
    a, b = loose(a), loose(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if (a in b or b in a) and min(len(a), len(b)) >= 4:
        return 0.92
    return difflib.SequenceMatcher(None, a, b).ratio()


def artist_score(wanted: str, item: dict) -> float:
    names = [a.get("name", "") for a in item.get("artists", [])]
    if norm(wanted) in ("various artists", "various"):
        return 1.0 if any(norm(n) == "various artists" for n in names) or not names else 0.7
    return max((similar(wanted, n) for n in names), default=0.0)


def best_match(artist: str, album: str, items: list):
    best, best_score = None, 0.0
    for it in items:
        a = artist_score(artist, it)
        b = similar(album, it.get("name", ""))
        score = min(a, b)
        # Prefer full albums over singles/compilations when scores tie.
        if it.get("album_type") == "album":
            score += 0.01
        if score > best_score:
            best, best_score = it, score
    return best, best_score


def find(token: str, artist: str, album: str):
    """Return (url, spotify_label, confidence, note)."""
    tried = []
    queries = [
        (artist, album, f'album:"{album}" artist:"{artist}"', ""),
        (artist, album, f"{artist} {album}", ""),
        # Columns are sometimes swapped in the sheet (e.g. "II, Follakzoid").
        (album, artist, f'album:"{artist}" artist:"{album}"', "artist/album look swapped in the sheet"),
    ]
    for want_artist, want_album, q, note in queries:
        items = search_albums(token, q)
        time.sleep(0.15)
        it, score = best_match(want_artist, want_album, items)
        if it:
            tried.append((score, it, note))
        if score >= 0.85:
            break
    if not tried:
        return None, "", 0.0, "no results"
    score, it, note = max(tried, key=lambda t: t[0])
    label = f'{", ".join(a["name"] for a in it.get("artists", []))} — {it.get("name", "")}'
    return it.get("external_urls", {}).get("spotify"), label, score, note


# ---- main -------------------------------------------------------------------
def summary(text: str) -> None:
    print(text)
    if SUMMARY:
        with open(SUMMARY, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


def md(s: str) -> str:
    return (s or "").replace("|", "\\|")


def main() -> int:
    cid, secret = os.environ.get("SPOTIFY_CLIENT_ID", ""), os.environ.get("SPOTIFY_CLIENT_SECRET", "")
    dry = os.environ.get("DRY_RUN", "false").lower() == "true"
    if not cid or not secret:
        summary("❌ **Missing Spotify keys.** Add `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET` under "
                "Settings → Secrets and variables → Actions.")
        return 1
    try:
        token = get_token(cid, secret)
    except urllib.error.HTTPError as e:
        summary(f"❌ **Spotify rejected the keys** ({e.code}). Double-check the Client ID and Client Secret secrets.")
        return 1

    with open(CSV_PATH, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    if "Spotify" not in fields:
        fields.append("Spotify")
    for r in rows:
        r.setdefault("Spotify", "")
        r["Spotify"] = (r.get("Spotify") or "").strip()

    todo = [r for r in rows if not r["Spotify"]]
    filled, unsure = [], []
    try:
        for i, r in enumerate(todo, 1):
            url, label, score, note = find(token, r["Artist"], r["Album Name"])
            print(f"[{i}/{len(todo)}] {r['Artist']} – {r['Album Name']}: {score:.2f} {label}")
            if url and score >= 0.85:
                r["Spotify"] = url
                filled.append((r, label, note))
            else:
                unsure.append((r, label, url, score))
    except SpotifyRefused as e:
        summary(f"❌ **{e}**\n\nSpotify's developer rules changed in 2026: the account that owns the app needs "
                "Spotify Premium, and Spotify may block searching with app-only keys. If this keeps happening, "
                "add links by hand instead (see the README).")
        return 1

    if not dry and filled:
        with open(CSV_PATH, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore", lineterminator="\n", restval="")
            w.writeheader()
            w.writerows({k: (v or "") for k, v in r.items() if k in fields} for r in rows)

    mode = "Preview only — nothing was saved." if dry else "Saved to albums.csv."
    summary(f"## Spotify backfill\n\n{mode}\n\n"
            f"- ✅ Linked: **{len(filled)}**\n- ⚠️ Left blank (check these): **{len(unsure)}**\n"
            f"- Already had a link: **{len(rows) - len(todo)}**\n")
    if unsure:
        summary("### ⚠️ Not linked — closest Spotify result, for you to check\n\n"
                "| Artist | Album | Closest match on Spotify | Confidence |\n|---|---|---|---|")
        for r, label, url, score in unsure:
            close = url and score >= 0.5
            closest = f"[{md(label)}]({url})" if close else "_nothing close found_"
            summary(f"| {md(r['Artist'])} | {md(r['Album Name'])} | {closest} | {f'{score:.0%}' if close else '–'} |")
        summary("\nIf a closest match is right, copy its link into the Spotify column of albums.csv.\n")
    if filled:
        summary("### ✅ Linked\n\n| Artist | Album | Matched on Spotify | Note |\n|---|---|---|---|")
        for r, label, note in filled:
            summary(f"| {md(r['Artist'])} | {md(r['Album Name'])} | [{md(label)}]({r['Spotify']}) | {md(note)} |")
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as fh:
        fh.write(f"changed={'true' if (filled and not dry) else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
