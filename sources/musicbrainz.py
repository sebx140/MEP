import json, re, time, urllib.error, urllib.request

import common as c

NAME = "MusicBrainz"
TOKEN_LABEL = "contact email for MusicBrainz (it goes in the User-Agent header, as MusicBrainz asks)"
API = "https://musicbrainz.org/ws/2"
UA_NAME = "MEP/0.2.0"
MIN_INTERVAL = 1.1      # MusicBrainz allows about 1 request per second
MAX_CANDIDATES = 25
INC = "artists+labels+recordings+artist-credits+isrcs+release-groups"
add = c.add

_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
UUID_RE = re.compile(_UUID)
BARCODE_RE = re.compile(r"\d{12,14}")
RELEASE_URL_RE = re.compile(r"musicbrainz\.org/release/(" + _UUID + ")", re.I)

_last_request = 0.0


# ---------------- input ----------------

def matches(url):
    v = url.strip()
    return "musicbrainz.org/" in v.lower() or bool(UUID_RE.fullmatch(v)) or bool(BARCODE_RE.fullmatch(v))


def set_token(tok):
    cfg = c.get_section("musicbrainz")
    cfg["contact"] = tok.strip()
    c.save_section("musicbrainz", cfg)


def _contact():
    contact = c.get_section("musicbrainz").get("contact", "").strip()
    if "@" not in contact:
        raise c.AuthError("MusicBrainz needs a contact email for its User-Agent (it asks every client to identify itself).")
    return contact


def _parse(value):
    v = value.strip()
    if UUID_RE.fullmatch(v):
        return "release", v.lower()
    if BARCODE_RE.fullmatch(v):
        return "barcode", v
    m = RELEASE_URL_RE.search(v)
    if m:
        return "release", m.group(1).lower()
    if "musicbrainz.org/release-group/" in v.lower():
        raise ValueError("That is a release group (all the editions of an album). "
                         "Paste a release link: one specific edition.")
    raise ValueError("Paste a musicbrainz.org/release/... link, a release ID or a barcode (12 to 14 digits).")


# ---------------- http ----------------

def _get(url, contact):
    global _last_request
    wait = MIN_INTERVAL - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": f"{UA_NAME} ( {contact} )",
                                               "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (429, 503):
            raise ValueError("MusicBrainz is rate limiting requests. Wait a few seconds and try again.")
        if e.code == 404:
            raise ValueError("MusicBrainz has no release with that ID.")
        if e.code == 400:
            raise ValueError("MusicBrainz rejected the request (400). Check the ID or barcode.")
        raise
    finally:
        _last_request = time.monotonic()


# ---------------- helpers ----------------

def _uniq(values):
    out = []
    for v in values:
        if not c.is_empty(v) and v not in out:
            out.append(v)
    return out


def _credit(artist_credit):
    """'Marina and the Diamonds' style text, as credited on the release."""
    if not artist_credit:
        return None
    text = "".join((a.get("name") or (a.get("artist") or {}).get("name") or "") + (a.get("joinphrase") or "")
                   for a in artist_credit).strip()
    return text or None


def _labels_and_catnos(rel):
    infos = rel.get("label-info") or []
    labels = _uniq((i.get("label") or {}).get("name") for i in infos)
    catnos = _uniq(i.get("catalog-number") for i in infos)
    return labels, catnos


def _formats(rel):
    return _uniq(m.get("format") for m in rel.get("media") or [])


def _link(release_id):
    return f"https://musicbrainz.org/release/{release_id}"


def _barcode_variants(code):
    """The same barcode can be stored with different zero padding."""
    core = code.lstrip("0")
    out = [code]
    for n in (12, 13):
        if len(core) <= n and core.zfill(n) not in out:
            out.append(core.zfill(n))
    return out


# ---------------- barcode search ----------------

def _search(code, contact, progress):
    for variant in _barcode_variants(code):
        if progress:
            progress(f"Searching MusicBrainz for barcode {variant}...")
        data = _get(f"{API}/release/?query=barcode:{variant}&fmt=json&limit={MAX_CANDIDATES}", contact)
        releases = data.get("releases") or []
        if releases:
            return variant, releases
    return None, []


def _candidates(code, used, releases):
    """Several releases share the barcode: list them, never guess which one is yours."""
    album = []
    add(album, "ALBUM", f"Barcode {code} - candidates")
    add(album, "BARCODE", used)
    add(album, "MATCHES", len(releases))
    tracks = []
    for i, r in enumerate(releases, 1):
        title = r.get("title") or ""
        if r.get("disambiguation"):
            title += f" ({r['disambiguation']})"
        labels, _ = _labels_and_catnos(r)
        rows = []
        add(rows, "TITLE", title)
        add(rows, "ARTIST", _credit(r.get("artist-credit")))
        add(rows, "COUNTRY", r.get("country"))
        add(rows, "FORMAT", ", ".join(_formats(r)))
        add(rows, "TRACKS", r.get("track-count"))
        add(rows, "DATE", r.get("date"))
        add(rows, "LABEL", "; ".join(labels))
        add(rows, "STATUS", r.get("status"))
        add(rows, "RELEASE_ID", r.get("id"))
        add(rows, "LINK", _link(r["id"]) if r.get("id") else None)
        tracks.append({"disc": 1, "track": i, "mark": None, "rows": rows})
    notes = [f"{len(releases)} releases share this barcode. MusicBrainz lists them separately "
             "(different country, format or track list), so MEP won't pick one for you. "
             "Select the one you have, copy its RELEASE_ID with c (or open the row with Enter and "
             "copy the LINK) and paste it in the box above."]
    if len(releases) >= MAX_CANDIDATES:
        notes.append(f"Only the first {MAX_CANDIDATES} matches are shown.")
    return {"service": NAME, "album": album, "tracks": tracks, "notes": notes}


# ---------------- release ----------------

def _track_rows(t, disc, number, data_track):
    rec = t.get("recording") or {}
    length = t.get("length") or rec.get("length")
    rows = []
    add(rows, "TITLE", t.get("title") or rec.get("title"))
    add(rows, "DISCNUMBER", disc)
    add(rows, "TRACK", number)
    add(rows, "ARTIST", _credit(t.get("artist-credit") or rec.get("artist-credit")))
    add(rows, "ISRC", ", ".join(rec.get("isrcs") or []))
    add(rows, "DURATION", c.mmss(round(length / 1000)) if isinstance(length, int) else None)
    add(rows, "TYPE", "video" if rec.get("video") else "audio")
    if data_track:
        add(rows, "SECTION", "data track")
    add(rows, "RECORDING_ID", rec.get("id"))
    return rows


def _format(rel, notes):
    media = rel.get("media") or []
    labels, catnos = _labels_and_catnos(rel)
    group = rel.get("release-group") or {}
    rtype = ", ".join(_uniq([(group.get("primary-type") or "").lower()] +
                            [s.lower() for s in group.get("secondary-types") or []]))
    total = sum(m["track-count"] if isinstance(m.get("track-count"), int)
                else len(m.get("tracks") or []) + len(m.get("data-tracks") or [])
                for m in media)

    album = []
    add(album, "ALBUM", rel.get("title"))
    add(album, "DISAMBIGUATION", rel.get("disambiguation"))
    add(album, "ALBUMARTIST", _credit(rel.get("artist-credit")))
    add(album, "BARCODE", rel.get("barcode"))
    add(album, "YEAR", rel.get("date"))
    add(album, "COUNTRY", rel.get("country"))
    add(album, "RELEASETYPE", rtype)
    add(album, "STATUS", rel.get("status"))
    add(album, "FORMAT", ", ".join(_formats(rel)))
    add(album, "PACKAGING", rel.get("packaging"))
    add(album, "DISCTOTAL", len(media))
    add(album, "TRACKTOTAL", total)
    add(album, "LABEL", "; ".join(labels))
    add(album, "CATALOGNUMBER", "; ".join(catnos))
    add(album, "ASIN", rel.get("asin"))
    add(album, "RELEASE_ID", rel.get("id"))
    add(album, "GROUP_ID", group.get("id"))
    add(album, "LINK", _link(rel["id"]) if rel.get("id") else None)

    tracks = []
    has_data = False
    for i, m in enumerate(media, 1):
        disc = m.get("position") or i
        main = m.get("tracks") or []
        for j, t in enumerate(main, 1):
            tracks.append({"disc": disc, "track": t.get("position") or j, "mark": None,
                           "rows": _track_rows(t, disc, t.get("position") or j, False)})
        for j, t in enumerate(m.get("data-tracks") or [], 1):
            has_data = True
            number = len(main) + j
            tracks.append({"disc": disc, "track": number, "mark": None,
                           "rows": _track_rows(t, disc, number, True)})
    if has_data:
        notes.append("Some items are data tracks (extras on an enhanced CD). They are numbered after "
                     "the main tracks and marked SECTION: data track. TYPE comes from each recording's "
                     "video flag, so a data track is not necessarily a video.")
    if not tracks:
        notes.append("MusicBrainz has no tracklist for this release.")
    return {"service": NAME, "album": album, "tracks": tracks, "notes": notes}


def get_data(url, progress=None):
    kind, ident = _parse(url)
    contact = _contact()
    notes = []
    if kind == "barcode":
        used, releases = _search(ident, contact, progress)
        if not releases:
            raise ValueError(f"MusicBrainz has no release with barcode {ident} "
                             f"(tried {', '.join(_barcode_variants(ident))}).")
        if len(releases) > 1:
            return _candidates(ident, used, releases)
        ident = releases[0]["id"]
        notes.append(f"Found by barcode {used}. MusicBrainz is edited by its community: "
                     "check that this is the edition you have.")
    if progress:
        progress("Loading the release from MusicBrainz...")
    rel = _get(f"{API}/release/{ident}?inc={INC}&fmt=json", contact)
    return _format(rel, notes)


def get_lines(url, progress=None):
    return c.render_lines(get_data(url, progress))
