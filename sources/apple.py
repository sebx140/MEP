import re, urllib.error
import common as c

NAME = "Apple Music"
TOKEN_LABEL = "Apple Music token (the value after 'Bearer ')"
API = "https://amp-api.music.apple.com"
add = c.add


def matches(url):
    return "music.apple.com" in url


def set_token(tok):
    tok = tok.strip()
    if tok.lower().startswith("bearer "):
        tok = tok[7:].strip()
    cfg = c.get_section("apple")
    cfg["token"] = tok
    c.save_section("apple", cfg)


def _fetch(cfg, store, album_id):
    if not cfg.get("token"):
        raise c.AuthError("Apple Music token is missing.")
    hdr = {"Authorization": f"Bearer {cfg['token']}", "Origin": "https://music.apple.com",
           "Referer": "https://music.apple.com/", "User-Agent": "Mozilla/5.0"}
    try:
        data = c.http_json(f"{API}/v1/catalog/{store}/albums/{album_id}?include=tracks,artists&l=en-US", hdr)
        tr = data["data"][0].get("relationships", {}).get("tracks", {})
        nxt = tr.get("next")
        while nxt:
            more = c.http_json(API + nxt, hdr)
            tr["data"].extend(more.get("data", []))
            nxt = more.get("next")
        return data
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise c.AuthError("The Apple Music token expired or was copied wrong.")
        raise


def _advisory(rating):
    return {"explicit": "1 (explicit)", "clean": "2 (clean)"}.get(rating, "0 (none)")


def _format(data):
    alb = data["data"][0]
    a = alb.get("attributes", {})
    items = alb.get("relationships", {}).get("tracks", {}).get("data", [])
    discs = [t.get("attributes", {}).get("discNumber", 1) for t in items]
    genres = [g for g in a.get("genreNames", []) if g not in ("Music", "Música")]
    rtype = "single" if a.get("isSingle") else ("compilation" if a.get("isCompilation") else "album")
    album = []
    add(album, "ALBUM", a.get("name"))
    add(album, "ALBUMARTIST", a.get("artistName"))
    add(album, "BARCODE", a.get("upc"))
    add(album, "YEAR", a.get("releaseDate"))
    add(album, "RELEASETYPE", rtype)
    add(album, "DISCTOTAL", max(discs) if discs else None)
    add(album, "TRACKTOTAL", a.get("trackCount"))
    add(album, "COPYRIGHT", a.get("copyright"))
    add(album, "LABEL", a.get("recordLabel"))
    add(album, "GENRE", "; ".join(genres))
    add(album, "ADVISORY", _advisory(a.get("contentRating")))
    add(album, "AUDIO", ", ".join(a.get("audioTraits", [])))
    add(album, "LINK", a.get("url"))
    items.sort(key=lambda t: (t.get("attributes", {}).get("discNumber", 0),
                              t.get("attributes", {}).get("trackNumber", 0)))
    tracks = []
    for t in items:
        ta = t.get("attributes", {})
        rows = []
        add(rows, "TITLE", ta.get("name"))
        add(rows, "DISCNUMBER", ta.get("discNumber"))
        add(rows, "TRACK", ta.get("trackNumber"))
        add(rows, "ARTIST", ta.get("artistName"))
        add(rows, "ISRC", ta.get("isrc"))
        add(rows, "COMPOSER", ta.get("composerName"))
        add(rows, "ADVISORY", _advisory(ta.get("contentRating")))
        ms = ta.get("durationInMillis")
        add(rows, "DURATION", c.mmss(round(ms / 1000)) if isinstance(ms, int) else "?")
        add(rows, "AUDIO", ", ".join(ta.get("audioTraits", [])))
        add(rows, "LINK", ta.get("url"))
        tracks.append({"disc": ta.get("discNumber", "?"), "track": ta.get("trackNumber", "?"),
                       "mark": None, "rows": rows})
    notes = []
    total = a.get("trackCount") or 0
    if not tracks:
        notes.append("No tracks came back in the response.")
    elif len(tracks) < total:
        notes.append(f"WARNING: Apple says {total} tracks but only {len(tracks)} arrived.")
    return {"service": NAME, "album": album, "tracks": tracks, "notes": notes}


def get_data(url, progress=None):
    cfg = c.get_section("apple")
    m = re.search(r"music\.apple\.com/([a-z]{2})/album/(?:[^/?]+/)?(\d+)", url)
    if m:
        store, album_id = m.group(1), m.group(2)
    else:
        n = re.search(r"(\d{5,})", url)
        if not n:
            raise ValueError("Couldn't find an album ID in that link.")
        store, album_id = cfg.get("storefront", "cl"), n.group(1)
    if progress:
        progress("Fetching from Apple Music...")
    return _format(_fetch(cfg, store, album_id))


def get_lines(url, progress=None):
    return c.render_lines(get_data(url, progress))
