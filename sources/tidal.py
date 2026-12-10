import base64, re, urllib.parse
import common as c

NAME = "Tidal"
add = c.add


def matches(url):
    return "tidal.com" in url


def _fetch(album_id):
    cfg = c.get_section("tidal")
    if not cfg.get("client_id") or not cfg.get("client_secret"):
        raise ValueError("Missing client_id / client_secret in config/config.json (section tidal).")
    auth = base64.b64encode(f"{cfg['client_id']}:{cfg['client_secret']}".encode()).decode()
    tok = c.http_json(
        "https://auth.tidal.com/v1/oauth2/token",
        headers={"Authorization": f"Basic {auth}"},
        data=urllib.parse.urlencode({"grant_type": "client_credentials"}).encode(),
    )["access_token"]
    url = (f"https://openapi.tidal.com/v2/albums/{album_id}"
           f"?countryCode={cfg.get('country', 'CL')}&include=items,artists")
    return c.http_json(url, headers={"Authorization": f"Bearer {tok}",
                                     "Accept": "application/vnd.api+json"})


def _iso_dur(iso):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return iso or "?"
    h, mi, s = (int(x or 0) for x in m.groups())
    return c.mmss(h * 3600 + mi * 60 + s)


def _cr(v):
    return v.get("text") if isinstance(v, dict) else v


def _format(data, album_id):
    a = data.get("data", {}).get("attributes", {})
    inc = data.get("included", [])
    artists = [i["attributes"].get("name") for i in inc if i.get("type") == "artists"]
    album = []
    add(album, "ALBUM", a.get("title"))
    add(album, "ALBUMARTIST", "; ".join(x for x in artists if x))
    add(album, "BARCODE", a.get("barcodeId"))
    add(album, "YEAR", a.get("releaseDate"))
    add(album, "RELEASETYPE", (a.get("albumType") or a.get("type") or "").lower())
    add(album, "DISCTOTAL", a.get("numberOfVolumes"))
    add(album, "TRACKTOTAL", a.get("numberOfItems"))
    add(album, "COPYRIGHT", _cr(a.get("copyright")))
    add(album, "LABEL", None)
    add(album, "EXPLICIT", "yes" if a.get("explicit") else "no")
    add(album, "DURATION", _iso_dur(a.get("duration")))
    add(album, "QUALITY", ", ".join(a.get("mediaTags", [])))
    add(album, "LINK", f"https://tidal.com/album/{album_id}")

    meta = {i["id"]: i.get("meta", {})
            for i in data.get("data", {}).get("relationships", {}).get("items", {}).get("data", [])}
    items = [i for i in inc if i.get("type") == "tracks"]
    items.sort(key=lambda t: (meta.get(t["id"], {}).get("volumeNumber", 0),
                              meta.get(t["id"], {}).get("trackNumber", 0)))
    tracks = []
    for t in items:
        ta, mt = t.get("attributes", {}), meta.get(t["id"], {})
        rows = []
        add(rows, "TITLE", ta.get("title"))
        add(rows, "DISCNUMBER", mt.get("volumeNumber"))
        add(rows, "TRACK", mt.get("trackNumber"))
        add(rows, "ISRC", ta.get("isrc"))
        add(rows, "COPYRIGHT", _cr(ta.get("copyright")))
        add(rows, "EXPLICIT", "yes" if ta.get("explicit") else "no")
        add(rows, "DURATION", _iso_dur(ta.get("duration")))
        add(rows, "QUALITY", ", ".join(ta.get("mediaTags", [])))
        add(rows, "LINK", f"https://tidal.com/track/{t['id']}")
        tracks.append({"disc": mt.get("volumeNumber", "?"), "track": mt.get("trackNumber", "?"),
                       "mark": None, "rows": rows})
    notes = []
    total = a.get("numberOfItems") or 0
    if not tracks:
        notes.append("No tracks came back in the response.")
    elif len(tracks) < total:
        notes.append(f"WARNING: Tidal says {total} tracks but only {len(tracks)} arrived.")
    return {"service": NAME, "album": album, "tracks": tracks, "notes": notes}


def get_data(url, progress=None):
    m = re.search(r"(\d{5,})", url)
    if not m:
        raise ValueError("Couldn't find an album ID in that link.")
    if progress:
        progress("Fetching from Tidal...")
    return _format(_fetch(m.group(1)), m.group(1))


def get_lines(url, progress=None):
    return c.render_lines(get_data(url, progress))
