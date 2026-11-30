"""One-time Spotify sign-in for the playlist sync. Run this on your own computer:

    python3 spotify_login.py

It asks for your Spotify app's Client ID and Client Secret, opens Spotify in your
browser so you can approve access, then prints a refresh token. Save that token
as the GitHub secret SPOTIFY_REFRESH_TOKEN. Nothing is saved to disk.

Your Spotify app must have this Redirect URI: http://127.0.0.1:8888/callback
"""
import base64
import getpass
import http.server
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

REDIRECT = "http://127.0.0.1:8888/callback"
SCOPES = "playlist-modify-public playlist-modify-private playlist-read-private"


def main() -> None:
    client_id = input("Spotify Client ID: ").strip()
    client_secret = getpass.getpass("Spotify Client Secret (hidden as you type): ").strip()
    state = secrets.token_urlsafe(16)
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if not self.path.startswith("/callback"):
                self.send_response(404); self.end_headers(); return
            if q.get("state", [""])[0] != state:
                result["error"] = "State mismatch — please run the script again."
            elif "error" in q:
                result["error"] = "Spotify said: " + q["error"][0]
            else:
                result["code"] = q.get("code", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = result.get("error") or "All set — you can close this tab and go back to the Terminal."
            self.wfile.write(f"<h2 style='font-family:sans-serif'>{msg}</h2>".encode())

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 8888), Handler)
    url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode({
        "client_id": client_id, "response_type": "code", "redirect_uri": REDIRECT,
        "scope": SCOPES, "state": state, "show_dialog": "true",
    })
    print("\nOpening Spotify in your browser… (if it doesn't open, paste this link into it)\n" + url + "\n")
    webbrowser.open(url)
    while "code" not in result and "error" not in result:
        server.handle_request()
    server.server_close()
    if "error" in result:
        raise SystemExit(result["error"])

    auth = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    req = urllib.request.Request(
        "https://accounts.spotify.com/api/token",
        data=urllib.parse.urlencode({"grant_type": "authorization_code", "code": result["code"],
                                     "redirect_uri": REDIRECT}).encode(),
        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            tokens = json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Spotify rejected the sign-in ({e.code}): {e.read().decode()[:300]}\n"
                         "Double-check the Client ID / Secret and that the Redirect URI is exactly " + REDIRECT)

    print("✅ Success! Copy the line below and save it as the GitHub secret SPOTIFY_REFRESH_TOKEN:\n")
    print(tokens["refresh_token"])
    print("\nKeep it private — it lets the playlist sync edit playlists on your Spotify account.")


if __name__ == "__main__":
    main()
