# MEP — Metadata Extractor Plus

A terminal app (Python + [Textual](https://textual.textualize.io/)) that shows the metadata of an album
when you paste a link from a streaming service: barcode (UPC), ISRC per track, label, copyright,
release date, composer, quality and more. Meant for tagging a personal music library.

Supported: **Tidal**, **Apple Music**, **Deezer**, **Qobuz**.

## Install

Requires Python 3.10 or newer. From the project folder (Windows / PowerShell):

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

Credentials live in `config/config.json`, which is **git-ignored**. Never commit it: it holds
secrets. The app creates it on the first run; you can also copy `config/config.example.json`.

```json
{
  "tidal": {"client_id": "", "client_secret": "", "country": "CL"},
  "apple": {"token": "", "storefront": "cl"},
  "qobuz": {"app_id": "", "user_auth_token": ""}
}
```

| Service | What to fill in | Where to get it |
|---|---|---|
| Tidal | `client_id`, `client_secret` | Create an app at developer.tidal.com. `country` is the catalog country code. |
| Apple Music | `token` | Open the Apple Music web player, DevTools, Network tab, filter `amp-api`, copy the `authorization` header value without `Bearer `. |
| Qobuz | `app_id`, `user_auth_token` | Log in to play.qobuz.com, DevTools, Network tab, filter `api.json`, copy the `X-App-Id` and `X-User-Auth-Token` headers. |
| Deezer | nothing | Public API, no credentials. |

The Apple and Qobuz tokens expire. When that happens the app opens a small dialog to paste a new one.

## Usage

- Paste an album link and press Enter. A link from another service jumps to the right tab.
- `F1`–`F4` or click: switch service. `Enter` (or a second click) on a track: all its fields.
- `c` copy the selected cell, `y` copy the whole result, `Ctrl+S` save `.txt` + `.json` to `exports/`, `Ctrl+Q` quit.

Deezer track links are accepted too (they resolve to the album). Qobuz accepts album links only.

## Adding a service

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

## Layout

```
MEP.bat            double-click launcher
meta_tui.py        the terminal interface
meta.py            plain menu, fallback
common.py          config, HTTP, formatting, export
sources/           one module per service
config/            config.json (secret, ignored) and config.example.json
exports/           saved results (ignored)
```

## Notes

Tidal uses its official API. Apple Music and Qobuz are queried with the same endpoints the web
players use, with your own session tokens. That is unofficial, for personal use, and can break
without notice. Don't share your `config.json` or HAR files exported from the browser: both contain tokens.
