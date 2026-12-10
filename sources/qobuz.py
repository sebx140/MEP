import re, urllib.error, urllib.parse
import common as c

NAME = "Qobuz"
TOKEN_LABEL = "X-User-Auth-Token (from the Qobuz web player)"
API = "https://www.qobuz.com/api.json/0.2"
PAGE = 50
add = c.add

COMPOSER_ROLES = {"Writer", "Composer", "ComposerLyricist", "Lyricist"}
PRODUCER_ROLES = {"Producer"}


def matches(url):
    return "qobuz.com" in url


def set_token(tok):
    cfg = c.get_section("qobuz")
    cfg["user_auth_token"] = tok.strip()
    c.save_section("qobuz", cfg)


def _headers(cfg):
    return {
        "X-App-Id": cfg["app_id"],
        "X-User-Auth-Token": cfg.get("user_auth_token", ""),
        "User-Agent": "Mozilla/5.0",
        "Origin": "https://play.qobuz.com",
        "Referer": "https://play.qobuz.com/",
    }


def _fetch(cfg, album_id):
    if not cfg.get("app_id"):
        raise ValueError("Missing app_id in config/config.json (section qobuz, the X-App-Id header).")
    if not cfg.get("user_auth_token"):
        raise c.AuthError("Qobuz token is missing.")

    def page(offset):
        q = urllib.parse.urlencode({"album_id": album_id, "offset": offset, "limit": PAGE,
                                    "extra": "track_ids,albumsFromSameArtist"})
        try:
            return c.http_json(f"{API}/album/get?{q}", headers=_headers(cfg))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise c.AuthError("The Qobuz token expired or was copied wrong.")
            if e.code == 404:
                raise ValueError("Qobuz couldn't find that album.")
            raise

    data = page(0)
    items = data.get("tracks", {}).get("items", [])
    total = data.get("tracks", {}).get("total", len(items))
    while len(items) < total:
        more = page(len(items)).get("tracks", {}).get("items", [])
        if not more:
            break
        items.extend(more)
    data.setdefault("tracks", {})["items"] = items
    return data


def _credits(performers, roles):
    """performers looks like 'Name, Role, Role - Name, Role - ...'."""
    names = []
    for entry in (performers or "").split(" - "):
        parts = [p.strip() for p in entry.split(",") if p.strip()]
        if len(parts) >= 2 and roles & set(parts[1:]) and parts[0] not in names:
            names.append(parts[0])
    return "; ".join(names)


def _with_version(title, version):
    title = (title or "").strip()
    return f"{title} ({version.strip()})" if version and version.strip() else title


def _format(d):
    items = d.get("tracks", {}).get("items", [])
    artists = [a.get("name") for a in d.get("artists", []) if "main-artist" in a.get("roles", [])]
    if not artists and d.get("artist"):
        artists = [d["artist"].get("name")]
    quality = (d.get("maximum_technical_specifications") or "").strip()
    if d.get("hires") and quality:
        quality += " (hi-res)"

    album = []
    add(album, "ALBUM", _with_version(d.get("title"), d.get("version")))
    add(album, "ALBUMARTIST", "; ".join(x for x in artists if x))
    add(album, "BARCODE", d.get("upc"))
    add(album, "YEAR", d.get("release_date_original"))
    add(album, "RELEASETYPE", d.get("release_type") or d.get("product_type"))
    add(album, "DISCTOTAL", d.get("media_count"))
    add(album, "TRACKTOTAL", d.get("tracks_count"))
    add(album, "COPYRIGHT", d.get("copyright"))
    add(album, "LABEL", (d.get("label") or {}).get("name"))
    add(album, "GENRE", (d.get("genre") or {}).get("name"))
    add(album, "EXPLICIT", "yes" if d.get("parental_warning") else "no")
    add(album, "DURATION", c.mmss(d.get("duration")))
    add(album, "QUALITY", quality)
    add(album, "COVER", (d.get("image") or {}).get("large"))
    add(album, "LINK", d.get("url"))

    items.sort(key=lambda t: (t.get("media_number") or 0, t.get("track_number") or 0))
    tracks = []
    for t in items:
        rows = []
        add(rows, "TITLE", _with_version(t.get("title"), t.get("version")))
        add(rows, "DISCNUMBER", t.get("media_number"))
        add(rows, "TRACK", t.get("track_number"))
        add(rows, "ARTIST", (t.get("performer") or {}).get("name"))
        add(rows, "ISRC", t.get("isrc"))
        add(rows, "COMPOSER", _credits(t.get("performers"), COMPOSER_ROLES))
        add(rows, "PRODUCER", _credits(t.get("performers"), PRODUCER_ROLES))
        add(rows, "EXPLICIT", "yes" if t.get("parental_warning") else "no")
        add(rows, "DURATION", c.mmss(t.get("duration")))
        add(rows, "QUALITY", (t.get("maximum_technical_specifications") or "").strip())
        tracks.append({"disc": t.get("media_number", "?"), "track": t.get("track_number", "?"),
                       "mark": None, "rows": rows})
    notes = []
    total = d.get("tracks_count") or 0
    if not tracks:
        notes.append("No tracks came back in the response.")
    elif len(tracks) < total:
        notes.append(f"WARNING: Qobuz says {total} tracks but only {len(tracks)} arrived.")
    return {"service": NAME, "album": album, "tracks": tracks, "notes": notes}


def get_data(url, progress=None):
    m = re.search(r"qobuz\.com/(?:[a-z]{2}-[a-z]{2}/)?album/(?:[^/?#]+/)?([A-Za-z0-9]+)", url)
    if not m:
        raise ValueError("Couldn't find a Qobuz album link (album links only for now).")
    if progress:
        progress("Fetching from Qobuz...")
    return _format(_fetch(c.get_section("qobuz"), m.group(1)))


def get_lines(url, progress=None):
    return c.render_lines(get_data(url, progress))
