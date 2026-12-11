# MEP — Metadata Extractor Plus

MEP (Metadata Extractor Plus) retrieves, displays and exports album metadata from multiple music services, helping with quick and accurate music tagging.

Supported: **Tidal**, **Apple Music**, **Deezer**, **Qobuz** and **MusicBrainz**.

## Features

- Look up album metadata by pasting a link. A link from another service jumps to the right tab.
- View the result per service, with a track list and all the fields of each track.
- Copy a single field or the whole result.
- Export to `.txt` and `.json`.
- Complete Apple Music with the public iTunes lookup (see [Usage](#usage)).
- Find the exact edition of an album with MusicBrainz, by release link, release ID or barcode.

MEP only reads and exports metadata. It does **not** write tags to your audio files.

## Install

Requires Python 3.10 or newer. This app was build and tested on Windows 11, it hasn't been tested on other systems (`MEP.bat` is Windows-only). From the project folder run (PowerShell):

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Run

```
.venv\Scripts\python meta_tui.py
```

Or double-click `MEP.bat`. `meta.py` is a plain numbered menu (no Textual needed) if you prefer that.

## Configuration

Credentials live in `config/config.json`, the app creates it on the first run; you can also copy `config/config.example.json`.

```json
{
  "tidal": {"client_id": "", "client_secret": "", "country": "CL"},
  "apple": {"token": "", "storefront": "cl"},
  "qobuz": {"app_id": "", "user_auth_token": ""},
  "musicbrainz": {"contact": ""},
  "settings": {}
}
```

| Service | What to fill in | Where to get it |
|---|---|---|
| Tidal | `client_id`, `client_secret` | Create an app at developer.tidal.com. `country` is the catalog country code. |
| Apple Music | `token` | Open the Apple Music web player, DevTools, Network tab, filter `amp-api`, copy the `authorization` header value without `Bearer `. |
| Qobuz | `app_id`, `user_auth_token` | Log in to play.qobuz.com, DevTools, Network tab, filter `api.json`, copy the `X-App-Id` and `X-User-Auth-Token` headers. |
| Deezer | nothing | Public API, no credentials. |
| MusicBrainz | `contact` | Your email. MusicBrainz asks every client to identify itself in the `User-Agent` header, so it is sent with each request. |

The Apple and Qobuz tokens expire. When that happens the app opens a small dialog to paste a new one.
The same dialog asks for your MusicBrainz contact email the first time it is needed.
`settings` is filled in by the Settings screen (see below); you normally don't edit it by hand.

> **Don't share your `config.json` or HAR files exported from the browser: both contain tokens.**

## Usage

- Paste an album link and press Enter. A link from another service jumps to the right tab.
- `F1`–`F5` or click: switch service. `Enter` (or a second click) on a track: all its fields.
- `c` copy the selected cell, `y` copy the whole result, `Ctrl+S` save `.txt` + `.json` to `exports/`, `Ctrl+O` settings, `Ctrl+Q` quit.

Deezer track links are accepted too (they resolve to the album). Qobuz accepts album links only.

**Apple Music** is completed with the public iTunes lookup: Apple Music values are never overwritten,
iTunes only fills empty fields and adds `COVER`, a link to the largest image Apple stores for the album
(its size depends on the album). If the two sources disagree on something, the difference is listed in the notes.

**MusicBrainz** accepts a `musicbrainz.org/release/...` link, a release ID, or a barcode (12 to 14 digits).
Release-group links are rejected: they stand for all the editions of an album, not one of them.
When a barcode belongs to several releases MEP does not pick one: it lists them (country, format, tracks,
label...) and you paste the `RELEASE_ID` of yours. Data tracks of an enhanced CD are listed after the main
tracks, and `TYPE` (`audio` or `video`) comes from each recording, not from the section it is in.

### Settings

`Ctrl+O` opens the Settings screen. `Enter` or `Space` changes the highlighted option and it is saved right away
in `config/config.json`. Current options:

| Option | Default | What it does |
|---|---|---|
| Apple Music: complete with iTunes | on | Fills empty Apple Music fields from iTunes and adds the cover. |

## Privacy

Everything runs locally on your machine. MEP has no server of its own: requests go directly from your computer to the services you query.

Credentials are stored locally in `config/config.json` and sent only to the respective services when required for authentication. MusicBrainz requests also include your contact email in the `User-Agent` header. Your exports stay in `exports/`, on your computer.

## Limitations

- Tidal uses its official API. **Apple Music and Qobuz are queried with the same endpoints their web players use**, with your own session tokens. That is unofficial, for personal use, and can break without notice.
- The iTunes lookup and MusicBrainz are public APIs.
- MusicBrainz is edited by its community and limits clients to about one request per second (MEP waits between requests). Check that the release it returns is the edition you actually have.
- MEP shows and exports metadata; it does not write tags to files.

## Development

### Adding a service

Create `sources/example.py`:

```python
import common as c

NAME = "Example"


def matches(url):
    return "example.com" in url


def get_data(url, progress=None):
    album, row = [], []
    c.add(album, "ALBUM", "Some album")        # ALBUM, ALBUMARTIST, BARCODE, YEAR, LABEL, ...
    c.add(row, "TITLE", "Some track")          # TITLE, DISCNUMBER, TRACK, ISRC, ...
    tracks = [{"disc": 1, "track": 1, "mark": None, "rows": row}]
    return {"service": NAME, "album": album, "tracks": tracks, "notes": []}


def get_lines(url, progress=None):
    return c.render_lines(get_data(url, progress))
```

Then add `example` to the import and the `SOURCES` list in `sources/__init__.py`. If the service needs a
token, also define `TOKEN_LABEL` and `set_token(token)`, and raise `common.AuthError` when it is
missing or expired (see `sources/qobuz.py`). The interface will then ask for it by itself.

### Adding a setting

Add one entry to `OPTIONS` in `settings.py` (a commented example is there) and read it
anywhere with `settings.get("key")`.

### Layout

```
MEP.bat            double-click launcher
meta_tui.py        the terminal interface
meta.py            plain menu, fallback
common.py          config, HTTP, formatting, export
settings.py        options shown in the Settings screen
sources/           one module per service (apple_plus = apple.py + itunes.py)
config/            config.json (secret, ignored) and config.example.json
exports/           saved results (ignored)
```
