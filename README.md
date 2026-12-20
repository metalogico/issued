# Issued

A self-hosted comic library server for CBZ, CBR, CB7, and PDF files. Point it at the folders you already have, and read on any device through OPDS apps or the built-in web reader.

[![Latest release](https://img.shields.io/github/v/release/metalogico/issued?style=flat-square&color=7c3aed)](https://github.com/metalogico/issued/releases/latest)
[![Container image](https://img.shields.io/badge/ghcr.io-metalogico%2Fissued-24212d?style=flat-square)](https://github.com/metalogico/issued/pkgs/container/issued)
[![MIT license](https://img.shields.io/github/license/metalogico/issued?style=flat-square&color=625e6b)](LICENSE)

[Website (useissued.com)](https://useissued.com) · [Why Issued](#why-issued) · [Installation](#installation) · [Screenshots](#screenshots) · [OPDS](#opds-features) · [Configuration](#configuration) · [Troubleshooting](#troubleshooting)

![Issued collection view with nested folders in the sidebar, search, and comic covers](https://useissued.com/img/hero-collection.webp)

## Why Issued

- **Keeps your folder structure:** Issued browses your existing directories as they are. Its database, thumbnails, reading progress, and reading lists live in a separate data directory, and the recommended Docker setup mounts your comics folder read-only (`:ro`).
- **Lightweight stack:** Built with Python (FastAPI) and SQLite. Runs as a single Docker container (with `unrar` included) or as a standalone executable on macOS, Linux, and Windows—no JVM or .NET runtime required.
- **Ready on LAN immediately:** There is no multi-user onboarding wizard. Optional password protection for the web reader is a two-line setting in `config.ini`.
- **Focused on comics:** Supports chaptered reading lists (also exposed over OPDS), ongoing series tracking with missing-issue gap detection (including collected editions), a Library Problems view for unreadable archives or mismatched titles, and OPDS-PSE 1.2 page streaming.

If you need multi-user accounts and permissions, EPUB/e-book libraries, or Tachiyomi/Mihon manga sync, Komga or Kavita are better suited. Issued is meant for people who want a smaller, single-purpose comic server that stays out of the way.

## Features

- **Existing folder structure** — Browse your folders with cover previews, grid or table view, and sorting.
- **Automatic library updates** — File system watcher detects new, moved, or removed comics automatically; manual scans are also available from the web UI and CLI.
- **Built-in web reader** — Desktop, tablet, and phone support with single and two-page modes, fit width and fit height, fullscreen, keyboard shortcuts, touch navigation, light and dark themes, and saved reading progress.
- **OPDS catalog & OPDS-PSE 1.2** — Browse, search (OpenSearch), download originals, or stream individual pages in compatible mobile apps without downloading full archives.
- **Reading lists with chapters** — Build custom reading orders across series (for example, crossover events), organize them into chapters, relink missing files, and access them over OPDS.
- **Ongoing series & gap detection** — Track active series with latest issue, issue totals, and possible missing issue numbers, including collected editions (TPBs).
- **Metadata, tags & search** — Extract `ComicInfo.xml` and PDF metadata, edit details and tags in the browser, and search by filename, title, series, creator, or tag.
- **Library problems** — Surface title mismatches, unreadable archives, and missing thumbnails, and fix or regenerate them from the web interface.
- **Safe mount handling** — If your NAS or comics folder is not mounted yet on startup, Issued waits instead of wiping the database.

## Supported Formats

Issued works with all common digital comic formats:

- **CBZ** (Comic Book ZIP) — ZIP archives containing images
- **CBR** (Comic Book RAR) — RAR archives containing images (requires `unrar` outside Docker)
- **CB7** (Comic Book 7-Zip) — 7-Zip archives containing images
- **PDF** — PDF documents with comic pages

Issued detects the real container from the file contents. Misnamed archives, such as a `.cbz` file that is actually compressed with 7-Zip, are handled automatically.

All formats support:

- Automatic page extraction and rendering
- Thumbnail generation from the first page
- Metadata extraction (`ComicInfo.xml` or PDF metadata)
- Full compatibility with OPDS readers and the web reader
- Reading progress tracking

## Installation

### Option 1: Docker (Recommended)

Everything is pre-configured in the Docker image, including `unrar` for CBR files.

**Step 1:** Create a `docker-compose.yml` file anywhere on your server:

```yaml
services:
  issued:
    image: ghcr.io/metalogico/issued:latest
    restart: unless-stopped
    ports:
      - "8181:8181"
    volumes:
      - ./data:/app/data
      - /path/to/your/comics:/comics:ro   # Change this path
```

Example paths:

```yaml
- /home/user/Comics:/comics:ro     # Linux
- /Users/john/Comics:/comics:ro    # macOS
- C:/Comics:/comics:ro             # Windows
```

**Step 2:** Start the server:

```bash
docker compose up -d
```

If the comics folder is not mounted yet (for example, the NAS is still coming up), Issued waits and leaves the database untouched. The web UI and OPDS catalog start only after the library is visible.

Your comics are available at:

- **Mobile apps (OPDS):** `http://YOUR-SERVER-IP:8181/opds/`
- **Web reader:** `http://YOUR-SERVER-IP:8181/reader/`

Replace `YOUR-SERVER-IP` with your machine's IP address (for example, `192.168.1.100`).

**Alternative:** `docker run`

```bash
docker run -d --name issued \
  --restart unless-stopped \
  -p 8181:8181 \
  -v /path/to/your/comics:/comics:ro \
  -v issued_data:/app/data \
  ghcr.io/metalogico/issued:latest
```

**Alternative:** `docker create`

```bash
docker create \
  --name=issued \
  --user 1000:1000 \
  -p 8181:8181 \
  --mount type=bind,source=/path/to/your/comics,target=/comics,readonly \
  --mount type=bind,source=/path/to/data,target=/app/data \
  --restart unless-stopped \
  ghcr.io/metalogico/issued:latest
```

Then start it:

```bash
docker start issued
```

Multi-architecture images (`linux/amd64` and `linux/arm64`) are published to [GitHub Container Registry](https://github.com/metalogico/issued/pkgs/container/issued).

---

### Option 2: Standalone Executable

If you plan to read CBR files (skip if you only have CBZ, CB7, or PDF), install `unrar` first:

- **macOS:** `brew install rar`
- **Linux:** `sudo apt install rar`
- **Windows:** Download from [rarlab.com](https://www.rarlab.com/rar_add.htm)

> **Windows note:** Put the executable in a writable folder, such as your Desktop or another folder inside your user profile. Avoid `C:\Program Files` unless you run it with permissions to write there, because Issued stores `config.ini`, `library.db`, logs, and thumbnails beside the executable by default.

**Step 1:** Download the latest release for your system from [GitHub Releases](https://github.com/metalogico/issued/releases):

- **macOS:** `issued-macos`
- **Linux:** `issued-linux`
- **Windows:** `issued.exe`

**Step 2:** Make it executable (macOS/Linux only):

```bash
chmod +x issued

# macOS only: if blocked by Gatekeeper
xattr -d com.apple.quarantine issued
```

**Step 3:** Initialize your library:

```bash
./issued init --library /path/to/your/comics
```

Examples:

```bash
./issued init --library ~/Comics              # macOS/Linux
./issued init --library C:\Users\You\Comics   # Windows
```

**Step 4:** Scan your comics:

```bash
./issued scan
```

This finds all CBZ, CBR, CB7, and PDF files, creates thumbnails, and builds `library.db`.

**Step 5:** Start the server:

```bash
./issued serve
```

Your comics are available at:

- **Mobile apps (OPDS):** `http://YOUR-COMPUTER-IP:8181/opds/`
- **Web reader:** `http://YOUR-COMPUTER-IP:8181/reader/`

Keep the terminal window open while the server runs. New comics are detected automatically.

## Screenshots

### Reading lists with chapters

Combine comics from different series into a custom reading order grouped by chapters.

![Issued reading list editor with draggable comic issues, chapter headings, and a searchable library panel](https://useissued.com/img/screenshot-reading-lists.webp)

### Web and mobile reader

Read in the browser on desktop, tablet, or phone with single/two-page modes, zoom, and light or dark themes.

![Issued desktop comic reader in dark mode with progress bar, reading controls, and comic page](https://useissued.com/img/screenshot-reader.webp)

### Ongoing series

Track active runs with issue counts, latest addition, and possible missing issue numbers.

![Issued ongoing series page with series covers, issue counts, latest issue numbers, and a missing issue warning](https://useissued.com/img/screenshot-ongoing.webp)

### Continue reading and Recent

Resume comics in progress or open the issues added most recently.

![Issued Continue reading view showing comic covers, reading progress bars, page counts, and percentages](https://useissued.com/img/screenshot-library.webp)

### Edit metadata

Inspect and edit `ComicInfo.xml` details and tags directly in the browser.

![Issued issue details drawer with comic cover, tags, metadata, reading progress, and edit controls](https://useissued.com/img/screenshot-metadata.webp)

### Library problems

Find title mismatches, unreadable archives, and missing thumbnails, and fix or regenerate them from the UI.

![Issued Problems page showing title mismatch, unreadable archive, and missing thumbnail with available actions](https://useissued.com/img/screenshot-problems.webp)

## Using Issued

### OPDS Features

Issued provides an Atom OPDS catalog for browsing folders and series (with cover previews and a recent additions feed), OpenSearch library search, full archive/PDF downloads, and OPDS-PSE 1.2 page streaming.

**Apps known to work with Issued:**

- **[Panels](https://panels.app)** (iOS)
- **[Chunky Reader](https://apps.apple.com/app/chunky-comic-reader/id663567628)** (iOS)
- **[Glimshelf](https://glimshelf.com/opds)** (iPhone and iPad)
- **[KyBook](https://apps.apple.com/app/kybook-3-ebook-reader/id1348198785)** (iOS)
- **[Moon+ Reader](https://play.google.com/store/apps/details?id=com.flyersoft.moonreader)** (Android)
- And many others with OPDS support — let me know what you use and I'll add it here.

**How to connect:**

1. Open your comic reader app.
2. Add a new OPDS catalog.
3. Enter `http://YOUR-IP:8181/opds/`.
4. Browse, search, and download comics.

To find your local IP address, run `ifconfig` or `ip addr` on macOS/Linux, or `ipconfig` on Windows (look for an address like `192.168.1.100`).

#### Page streaming (OPDS-PSE 1.2)

Issued supports **OPDS Page Streaming Extension (OPDS-PSE) 1.2** in folder, recent, and search feeds. This extends the existing Atom OPDS catalog; it does not add OPDS 2. Clients can read or download individual pages without downloading the original comic archive.

- Endpoint: `GET /opds/comic/{comic_uuid}/page/{page_number}`.
- Page numbering is **0-based**, from `0` to `N-1`. The web reader API remains **1-based** at `/reader/api/comic/{comic_uuid}/page/{page_num}`.
- Every successful PSE response is `image/jpeg`. Original JPEG bytes are preserved; other supported page images (including PNG and WebP, and rendered PDF pages) are converted with Pillow at quality 95, without chroma subsampling or resizing. Transparency is composited on white; animated images use their first frame. Conversion can introduce JPEG compression loss.
- The feed uses the scanned database page count. If it is missing or invalid, the entry retains its existing links but omits PSE until a scan records a positive count. Building feeds never opens archives to count pages. A direct page request uses the actual archive contents and does not update the count.
- Streaming, preloading, and downloading pages **never save reading progress**. Existing Issued progress APIs remain responsible for that. No `pse:lastRead`, `pse:lastReadDate`, or `{maxWidth}` capability is advertised.

Example link for a 24-page comic (the feed declares `xmlns:pse="http://vaemendis.net/opds-pse/ns"`):

```xml
<link rel="http://vaemendis.net/opds-pse/stream"
      type="image/jpeg"
      href="https://issued.example.com/opds/comic/abc123/page/{pageNumber}"
      pse:count="24" />
```

**Access:** the page endpoint follows the existing OPDS access model: it is accessible without a reader session cookie, including when reader password protection is enabled. It never redirects to the reader login. Any access control provided by your reverse proxy continues to apply. Public URLs use the same forwarded host/protocol configuration described in [Reverse proxy](#reverse-proxy).

Responses use `Cache-Control: private, max-age=3600`. Missing comics/files and out-of-range pages return `404`; non-integer page parameters return `422`; unreadable archives/images return `500`; unavailable extraction backends return `503`. Errors are JSON and do not include filesystem paths. No persistent page cache is added.

See the [OPDS-PSE 1.2 specification](https://anansi-project.github.io/docs/opds-pse/specs/v1.2).

### Web reader

Open `http://localhost:8181/reader/` in your browser.

From the web reader you can browse folders, search your library, read comics, edit comic details, and keep track of reading progress.

The reader's scripts and styles are served with `Cache-Control: no-cache`: the browser keeps its copy but checks it with the server on each load, so updates take effect without a forced refresh.

- **Recent** lists the comics you added most recently.
- **Continue Reading** shows comics you started but have not finished.
- Mark individual comics as done from the grid or table view.
- Inside a series folder, use **Mark all as completed** to mark the whole series as done.
- Inside a series folder, use **Continue series** to resume the most recently opened unfinished issue or start the first unread one. The reader also links to the previous and next issue and offers the next cover when you reach the end.

Optional password protection can be configured in `config.ini`:

```ini
[reader]
user = yourname
password = yourpassword
```

### Reading lists

Use **Reading Lists** in the sidebar to create a custom reading order across your library:

1. Create a reading list. Issued adds a first chapter automatically.
2. In the editor, search your library and drag comics into position, or use the add buttons.
3. Rearrange comics by dragging or using the move buttons. Add, rename, and assign chapters as needed.
4. Choose **Done** to browse the list and read its comics.

Each comic can appear once per list and can belong to multiple lists. Positions are numbered across the entire list, even when chapters alternate. Reading follows the chosen order, returning to the list at each chapter boundary. Reading progress is shared with the library, and **Continue Reading** remembers the last reading context.

If a comic disappears from the library, its place remains in the list so you can relink it in the editor. The web reader skips missing comics within a chapter.

Reading lists and chapters are also available from the root OPDS catalog. Their comic titles include the list position so clients that sort by title preserve the intended order. Missing entries are omitted while keeping the remaining positions intact.

Reading lists are stored in `library.db`. Back up this database before a full reset, which deletes lists and reading progress along with the catalog.

### Ongoing series

If you follow series that are still coming out:

1. Open the series folder in the web reader.
2. Click the **Ongoing** button.
3. Open **Ongoing** in the top menu to see all tracked series.

The Ongoing page shows the latest added issue, total issue count, and possible missing issue numbers. Collected editions (TPBs) can also declare which issue numbers they cover for gap detection. The button appears on series folders that contain comics directly.

### Library problems

The **Problems** view checks your library for title mismatches, unreadable archives, and missing thumbnails. From the web interface you can update titles, download unreadable archives to inspect them, and regenerate missing covers.

## Common Tasks

### Add new comics

Copy files into your comics folder. If the server is running, the file watcher detects them automatically.

You can also trigger a scan from the web reader using the refresh icon in the top menu (it displays how many comics were added, updated, or deleted, then refreshes the page), or run it from the CLI:

```bash
./issued scan
```

### Rescan everything

```bash
./issued scan --force
```

If you emptied the comics folder and want the database to drop those entries, use `./issued scan --prune`. Without `--prune`, Issued refuses to wipe the library when the folder looks unmounted or empty.

### Check library stats

```bash
./issued stats
```

### Generate missing thumbnails

```bash
./issued thumbnails
```

Only comics without a thumbnail — or whose thumbnail file is missing — are processed.

### Regenerate all thumbnails

```bash
./issued thumbnails --regenerate
```

## Configuration

Edit `config.ini` in the app data directory. For standalone executables this is the same folder as the executable unless you set `DATA_DIR`; for Docker it is `/app/data` inside the container (usually backed by your mounted volume).

```ini
[library]
path = /path/to/comics    # Your comics folder
name = My Comics          # Library name shown in apps

[server]
host = 0.0.0.0           # Listen on all network interfaces
port = 8181              # Change if port is already in use

[thumbnails]
width = 300              # Thumbnail width in pixels
height = 450             # Thumbnail height in pixels
quality = 85             # JPEG quality (1-100)
format = jpeg            # jpeg or webp

[monitoring]
enabled = true           # Auto-detect new comics
debounce_seconds = 2     # Wait time before processing changes

[reader]
user =                   # Leave empty for no password
password =               # Leave empty for no password
```

### Reverse proxy

Issued keeps its two public route prefixes when served through a reverse proxy:

- Web reader: `https://issued.example.com/reader/`
- OPDS catalog: `https://issued.example.com/opds/`

Do not strip or rewrite `/reader` or `/opds`. For example, with nginx:

```nginx
server {
    listen 443 ssl;
    server_name issued.example.com;

    location / {
        proxy_pass http://issued:8181;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

Reader assets and images use origin-relative URLs, so they work with either an IP address or a domain. OPDS clients require absolute URLs; forwarding `Host` and `X-Forwarded-Proto` ensures those URLs contain the public domain and protocol.

When nginx, Caddy, Traefik, or another proxy runs in a separate container, add `FORWARDED_ALLOW_IPS=*` to the Issued container environment, or replace `*` with the proxy network/IP range. This lets Uvicorn trust the forwarded protocol.

## Troubleshooting

### Comics not showing up

1. Check what the scan found:
   ```bash
   ./issued stats
   ```
2. Try a forced rescan:
   ```bash
   ./issued scan --force
   ```

### Can't connect from mobile app

1. Use your computer's local IP address, not `localhost` (for example, `http://192.168.1.100:8181/opds/`).
2. Make sure port `8181` is allowed in your firewall (macOS: System Settings → Network → Firewall; Windows: Windows Defender Firewall → Allow an app).
3. Make sure both devices are on the same network.

### CBR files won't open

Outside Docker, install `unrar` and restart the server:

- **macOS:** `brew install unrar`
- **Linux:** `sudo apt install unrar`
- **Windows:** Download from [rarlab.com](https://www.rarlab.com/rar_add.htm)

### macOS says "cannot be opened"

```bash
xattr -d com.apple.quarantine issued
```

### Port 8181 already in use

Edit `config.ini` and change the port:

```ini
[server]
port = 8080
```

Then connect to `http://YOUR-IP:8080/opds/` and `http://YOUR-IP:8080/reader/`.

### Server stops when I close the terminal

- **Docker:** runs in the background automatically (`docker compose up -d`).
- **Executable:** run it in the background with `nohup` or `screen`/`tmux`:
  ```bash
  # macOS/Linux
  nohup ./issued serve &

  # Or use screen/tmux
  screen -S issued
  ./issued serve
  # Press Ctrl+A then D to detach
  ```

## Why is it violet?

This project uses the violet accent color just because my baby daughter is called Viola <3

## Getting Help

If you run into a problem:

1. Check the [Issues](https://github.com/metalogico/issued/issues) page.
2. Open a new issue with your OS (macOS/Linux/Windows), how you installed (Docker/executable), what you tried, and any error messages.

## License

MIT. See [LICENSE](LICENSE) for details.
