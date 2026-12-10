import re, time
import common as c

NAME = "Deezer"
API = "https://api.deezer.com"
add = c.add


def matches(url):
    return "deezer.com" in url or "deezer.page.link" in url


def _get(path):
    d = c.http_json(API + path, headers={"User-Agent": "Mozilla/5.0"})
    if isinstance(d, dict) and "error" in d:
        e = d["error"] if isinstance(d["error"], dict) else {}
        raise ValueError(f"Deezer: {e.get('type', 'error')} {e.get('message', '')}".strip())
    return d


def get_data(url, progress=None):
    m = re.search(r"deezer\.com/(?:[a-z]{2}(?:-[a-z]{2})?/)?(album|track)/(\d+)", url)
    if not m:
        raise ValueError("That doesn't look like a Deezer album or track link. "
                         "Short links (link.deezer.com): open them in the browser and paste the long one.")
    kind, ident = m.group(1), m.group(2)
    linked = None
    if progress:
        progress("Fetching from Deezer...")
    if kind == "track":
        linked = ident
        ident = str(_get(f"/track/{ident}")["album"]["id"])
    alb = _get(f"/album/{ident}")
    items = list(alb.get("tracks", {}).get("data", []))
    total = alb.get("nb_tracks") or 0
    if len(items) < total:
        items = _get(f"/album/{ident}/tracks?limit=500").get("data", items)

    full = []
    for i, t in enumerate(items, 1):
        if progress:
            progress(f"Fetching track {i}/{len(items)} from Deezer...")
        try:
            full.append(_get(f"/track/{t['id']}"))
        except ValueError:
            full.append(t)
        time.sleep(0.1)
    full.sort(key=lambda t: (t.get("disk_number") or 0, t.get("track_position") or 0))
    discs = [t.get("disk_number") for t in full if t.get("disk_number")]

    genres = [g.get("name") for g in alb.get("genres", {}).get("data", [])]
    artists = [x.get("name") for x in alb.get("contributors", [])] or [alb.get("artist", {}).get("name")]
    album = []
    add(album, "ALBUM", alb.get("title"))
    add(album, "ALBUMARTIST", "; ".join(x for x in artists if x))
    add(album, "BARCODE", alb.get("upc"))
    add(album, "YEAR", alb.get("release_date"))
    add(album, "RELEASETYPE", alb.get("record_type"))
    add(album, "DISCTOTAL", max(discs) if discs else None)
    add(album, "TRACKTOTAL", alb.get("nb_tracks"))
    add(album, "COPYRIGHT", None)
    add(album, "LABEL", alb.get("label"))
    add(album, "GENRE", "; ".join(x for x in genres if x))
    add(album, "EXPLICIT", "yes" if alb.get("explicit_lyrics") else "no")
    add(album, "DURATION", c.mmss(alb.get("duration")))
    add(album, "COVER", alb.get("cover_xl"))
    add(album, "LINK", alb.get("link"))

    tracks = []
    for t in full:
        title = t.get("title")
        if t.get("title_version"):
            title = f'{title} {t["title_version"]}'
        names = [x.get("name") for x in t.get("contributors", [])]
        rows = []
        add(rows, "TITLE", title)
        add(rows, "DISCNUMBER", t.get("disk_number"))
        add(rows, "TRACK", t.get("track_position"))
        add(rows, "ISRC", t.get("isrc"))
        add(rows, "ARTIST", "; ".join(x for x in names if x))
        add(rows, "EXPLICIT", "yes" if t.get("explicit_lyrics") else "no")
        add(rows, "DURATION", c.mmss(t.get("duration")))
        add(rows, "BPM", t.get("bpm") or None)
        add(rows, "LINK", t.get("link"))
        mark = "<-- linked track" if linked and str(t.get("id")) == linked else None
        tracks.append({"disc": t.get("disk_number", "?"), "track": t.get("track_position", "?"),
                       "mark": mark, "rows": rows})
    notes = []
    if len(full) < total:
        notes.append(f"WARNING: Deezer says {total} tracks but only {len(full)} arrived.")
    return {"service": NAME, "album": album, "tracks": tracks, "notes": notes}


def get_lines(url, progress=None):
    return c.render_lines(get_data(url, progress))
