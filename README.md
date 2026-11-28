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

The token stays in that browser only and is never saved in the repo. After that, fill in Artist, Album Name and Band Member and click **Add**. The album is saved straight to `albums.csv`: no issue and no title. Each person who wants one-click adding connects once in their own browser.

**Without a token:** clicking **Add** opens a pre-filled GitHub issue. Press **Create** and the Action saves the album within about a minute and closes the issue. You can also start from **Issues → New issue → Add an album**.

Both ways:

- **New band member:** a new name is added to the dashboard automatically.
- **Capitalisation:** names are matched regardless of case, so `ben` is saved as `Ben`.
- **Duplicates:** an artist and album pair that's already on the list is not added.

## Editing or removing albums

Edit `albums.csv` directly on GitHub (click the pencil icon). If a name or title contains a comma, keep the quotes around it, e.g. `"Black Country, New Road"`.
