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

You can add an album in either of two ways:

- **From the dashboard:** fill in Artist, Album Name and Band Member, then click **Add**. GitHub opens with the issue already filled in. Click **Create**.
- **From GitHub:** go to **Issues → New issue → Add an album**.

About a minute later, the Action adds the row to `albums.csv` and comments on the issue to confirm before closing it. Refresh the dashboard to see the new album.

How the Action handles entries:

- **New band member:** type a name that isn't on the list and that person shows up on the dashboard automatically.
- **Capitalisation:** names are matched regardless of case, so `ben` is saved as `Ben` and the counts don't split.
- **Duplicates:** if an artist and album pair is already on the list, nothing is added and the issue comment says so.

## Editing or removing albums

Edit `albums.csv` directly on GitHub (click the pencil icon). If a name or title contains a comma, keep the quotes around it, e.g. `"Black Country, New Road"`.
