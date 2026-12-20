# Album of the Week

Every album the band has passed around: the artist, the album, and which band member suggested it. There's also a dashboard showing how many albums each person has picked.

- **Data:** [`albums.csv`](albums.csv), with the columns `Artist, Album Name, Band Member`
- **Dashboard:** `index.html`, served by GitHub Pages
- **Adding albums:** a GitHub issue form. A GitHub Action reads the new issue, adds the album to `albums.csv` and closes the issue.

## One-time setup

1. **Create the repo.** On GitHub, go to **New repository**, name it something like `album-of-the-week` and make it public. Then use **Add file → Upload files** and drag in everything from this folder, including the hidden `.github` folder. On a Mac, press `Cmd + Shift + .` in Finder to show hidden folders.
2. **Let the Action write to the repo.** Go to **Settings → Actions → General → Workflow permissions**, choose **Read and write permissions** and click **Save**.
3. **Turn on the dashboard.** Go to **Settings → Pages**. Under **Source**, choose **Deploy from a branch**, then pick branch `main` and folder `/ (root)`. A minute later the dashboard is live at `https://<your-username>.github.io/album-of-the-week/`.
4. **(Optional) Let bandmates add albums.** Go to **Settings → Collaborators** and invite them. The Action only accepts albums from the repo owner and collaborators, so strangers can't edit your list.

## Adding an album

**One-click (recommended):** on the dashboard, open **Connect GitHub to add albums with one click** and paste a token. The link there walks you through making one:

- make it a fine-grained token
- give it access to this repo only
- set **Contents** to **Read and write**

The token stays in that browser only and is never saved in the repo. Visitors without a token see a read-only page with no add button or ✏️ pencils. To connect a new phone or computer, open the page with `#connect` on the end of the address (`…/aotw/#connect`) and paste the token there. After that, fill in Artist, Album Name and Band Member and click **Add**. The album is saved straight to `albums.csv`: no issue and no title. Each person who wants one-click adding connects once in their own browser.

**Without a token:** clicking **Add** opens a pre-filled GitHub issue. Press **Create** and the Action saves the album within about a minute and closes the issue. You can also start from **Issues → New issue → Add an album**.

Both ways:

- **New band member:** a new name is added to the dashboard automatically.
- **Capitalisation:** names are matched regardless of case, so `ben` is saved as `Ben`.
- **Duplicates:** an artist and album pair that's already on the list is not added.
- **No link?** Leave the Spotify box empty and the next run searches Spotify for the album. It saves the link only when the artist and album name clearly match; the cover and details follow in the same run. Each album is searched once (the `Spotify Searched` column remembers what was tried), so albums that aren't on Spotify aren't searched every day. If no match was found, the run summary under **Actions** shows the closest result. Paste the right link in with ✏️ → Edit, or fix a typo in the artist or album name and it will be searched again.

## Release year, runtime, genre and date added

These are filled in automatically by **Fill album covers**, which also runs whenever albums are added. You can start it by hand from **Actions**.

1. **Spotify (main source):** for every album with a Spotify link, it fills in:
   - the exact release year, runtime and genres
   - the artist's page link
   - the official spelling of names

   Each album is handled once. The **Details From** column then says `spotify`.
2. **MusicBrainz (backup, free, no keys):** fills whatever is still missing, matched by artist and album name:
   - Bandcamp albums
   - albums Spotify hasn't reached yet, for example while it's rate-limiting
   - genres Spotify didn't have

   Each album is tried once (see **MB Checked**). When Spotify later handles an album, its data replaces MusicBrainz's.
3. **Your edits always win:** a year or genre you type in the edit pop-up (✏️) is never overwritten.

**Added** is set to today's date when an album is added. You can change it in the edit pop-up.

## The album wall

The page opens with a **This week** spot for the newest pick: a big cover with a spinning record, the details, and **Play** and **Open in Spotify** buttons. Below it, albums show as a wall of covers with the album name and artist. Click a cover to play it, and use the sort menu to change the order.

- **Liner notes:** the **ⓘ** in a cover's corner flips it over to show the year, length, genre, who picked it and when it was added, with Play, Spotify and Artist links. Tap ✕ or anywhere else on the back to flip it back.
- **Editing:** in a browser connected with your GitHub token, hovering over a cover shows a ✏️ with **Edit** and **Delete**. Delete needs a second click to confirm.
- **📊 Albums per band member** opens the member chart. Click a person's bar to see their stats. With no one selected, it shows stats for the whole list.
- **Former members:** names listed in `FORMER_MEMBERS` near the top of `index.html` (currently Justin and Nick) are greyed out in the chart and aren't suggested when adding an album. Their picks stay on the wall and can still be filtered.
- **🏷️ Categories** opens charts **by Decade, Genre and Length**. Click a bar to filter the covers.
- **Closing a panel** clears its filter.
- **Genres** come from Spotify, up to 3 per album. They're looked up once, alongside the year and runtime. You can type or change them in the edit pop-up.
- **Collapsed wall:** only the 5 newest albums show (6 on phones) until you click **Show all**. Any filter or search shows every match.
- **Sort by cover color:** pick **Cover color** in the sort menu to line the wall up as a rainbow.
- **Adding albums:** click the vinyl record.
- **Install app:** the button at the very bottom of the page adds AOTW to your home screen or Dock. On iPhone it shows the Share → Add to Home Screen steps.

### Look-and-feel switches

Near the top of `index.html` there's a list called `UI`. Change any `true` to `false` to turn that feature off:

| Switch | What it does |
|---|---|
| `hero` | The big "This week" spot for the newest pick |
| `sleeve` | The record slides out of a cover on hover, and while that album is playing |
| `tint` | Each album's caption takes a tint of its own cover's color |
| `shuffle` | Covers glide to their new spots when you filter or sort |
| `skeleton` | Shimmering placeholders while covers load |
| `liner` | The ⓘ that flips covers to their liner notes (with it off, the member, year and length show under each cover again) |
| `badges` | A round badge for each member, made from the decades of their picks, shown in their stats and next to "Picked by" |
| `wiki` | A one-line artist summary in the "This week" spot, ending in a **From Wikipedia ↗** link. It only shows when Wikipedia has a page about that artist as a musician or band, using Japanese Wikipedia if there's no English page |

To preview the page with all of them off, add `?classic` to the address: `…/aotw/?classic`.

## Spotify playlist: Madame du AOTW

The **Sync Spotify playlist** Action keeps a playlist on your Spotify account filled with every track from every album that has an exact Spotify link.

- **Order:** album #1 first and the newest pick last.
- **When it updates:** automatically whenever albums are added, edited or deleted. You can also run it any time from **Actions**.
- **On the dashboard:** a link to the playlist appears in the All albums header after the first sync.

**One-time setup:** this needs the Spotify app you made for the backfill.

1. In the Spotify developer dashboard, open your app's **Settings** and check that **Redirect URIs** includes `http://127.0.0.1:8888/callback`.
2. Download `scripts/spotify_login.py` to your computer.
3. In Terminal, run `python3 ~/Downloads/spotify_login.py`.
4. Paste your **Client ID** and **Client Secret** when asked.
5. Spotify opens in your browser. Click **Agree**.
6. Copy the refresh token that the Terminal prints.
7. In GitHub, go to **Settings → Secrets and variables → Actions → New repository secret**. Name it `SPOTIFY_REFRESH_TOKEN` and paste the token.
8. Go to **Actions → Sync Spotify playlist → Run workflow**.

To stop the sync, delete the `SPOTIFY_REFRESH_TOKEN` secret. The playlist stays on your Spotify account and simply stops updating.

## Editing or removing albums

Edit `albums.csv` directly on GitHub (click the pencil icon). If a name or title contains a comma, keep the quotes around it, e.g. `"Black Country, New Road"`.

## Band Picker (private)

The spin wheel from the old `band-picker` repo now lives in `picker/` at `…/aotw/picker/`. Only browsers with your GitHub token connected see the **🎡 Band Picker** button. Anyone else who opens the address gets a "this page is private" note. It uses the same token as the album page, and its list and picks are saved in `picker/bands.csv` and `picker/picked.json`.

After a spin, tap **Yes** to take it off the wheel, then **Make it the Album of the Week →** to open the add form with the artist and album already filled in.

**Starring for your own pick:** tap **☆ Star for my pick** after a spin, or the ☆ next to any artist in **Browse list**. Starred artists stay on the wheel and also show in a **★ Starred for my pick** list on the picker page. When it's your turn, tap **Make it AOTW →** next to one: it comes off the wheel and the starred list, and the album form opens already filled in. Stars are saved in a third `Starred` column of `picker/bands.csv` (`yes` for starred), so they show on every device.

The repo is public, so `picker/bands.csv` itself can be read on GitHub by anyone who goes looking. The page just doesn't show it.
