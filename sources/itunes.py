
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlencode, urlparse, parse_qs

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import common as c

NAME = "iTunes"
API = "https://itunes.apple.com"
add = c.add


def matches(url):
    value = url.strip()
    return (
        "music.apple.com/" in value
        or "itunes.apple.com/" in value
        or bool(re.fullmatch(r"\d{12,14}", value))
    )


def _get(params):
    url = API + "/lookup?" + urlencode(params)
    data = c.http_json(url, headers={"User-Agent": "Mozilla/5.0"})

    if not isinstance(data, dict):
        raise ValueError("iTunes: Invalid API response.")

    if data.get("errorMessage"):
        raise ValueError(f"iTunes: {data['errorMessage']}")

    return data.get("results", [])


def _country(url):
    match = re.search(
        r"(?:music|itunes)\.apple\.com/([a-z]{2})/",
        url,
        re.I
    )
    return match.group(1).lower() if match else "cl"


def _album_id(url):
    match = re.search(
        r"/album/(?:[^/?#]+/)?(\d+)",
        url,
        re.I
    )
    return match.group(1) if match else None


def _track_id(url):
    parsed = urlparse(url)
    query = parse_qs(parsed.query)

    if query.get("i"):
        return query["i"][0]

    match = re.search(
        r"/song/(?:[^/?#]+/)?(\d+)",
        parsed.path,
        re.I
    )
    return match.group(1) if match else None


def _explicit(value):
    if value in ("explicit", "Explicit"):
        return "yes"
    if value in ("notExplicit", "cleaned", "Cleaned"):
        return "no"
    return None


def _artwork(url):
    if not url:
        return None
    return re.sub(r"\d+x\d+bb", "1000x1000bb", url)


def get_data(url, progress=None):
    url = url.strip()
    country = _country(url)

    if progress:
        progress("Fetching from iTunes...")

    album_id = _album_id(url)
    track_id = _track_id(url)

    if re.fullmatch(r"\d{12,14}", url):
        results = _get({
            "upc": url,
            "entity": "song",
            "country": country
        })

    elif track_id:
        songs = _get({
            "id": track_id,
            "country": country
        })

        song = next(
            (x for x in songs if x.get("wrapperType") == "track"),
            None
        )

        if not song:
            raise ValueError("iTunes: Track not found.")

        album_id = song.get("collectionId")

        if not album_id:
            raise ValueError("iTunes: Track has no associated album.")

        results = _get({
            "id": album_id,
            "entity": "song",
            "country": country
        })

    elif album_id:
        results = _get({
            "id": album_id,
            "entity": "song",
            "country": country
        })

    else:
        raise ValueError(
            "Expected an Apple Music album/song URL or a 12-14 digit UPC."
        )

    alb = next(
        (x for x in results if x.get("wrapperType") == "collection"),
        None
    )

    if not alb:
        raise ValueError("iTunes: Album not found in the selected storefront.")

    items = [
        x for x in results
        if x.get("wrapperType") == "track"
        and x.get("kind") == "song"
    ]

    items.sort(
        key=lambda t: (
            t.get("discNumber") or 1,
            t.get("trackNumber") or 0
        )
    )

    genres = alb.get("genres") or []
    if not genres and alb.get("primaryGenreName"):
        genres = [alb["primaryGenreName"]]

    album = []

    add(album, "ALBUM", alb.get("collectionName"))
    add(album, "ALBUMARTIST", alb.get("artistName"))
    add(album, "BARCODE", alb.get("upc"))
    add(album, "YEAR", alb.get("releaseDate"))
    add(album, "RELEASETYPE", alb.get("collectionType"))
    add(album, "DISCTOTAL", max(
        (t.get("discNumber") or 1 for t in items),
        default=None
    ))
    add(album, "TRACKTOTAL", alb.get("trackCount"))
    add(album, "COPYRIGHT", alb.get("copyright"))
    add(album, "LABEL", None)
    add(album, "GENRE", "; ".join(genres))
    add(album, "EXPLICIT", _explicit(alb.get("collectionExplicitness")))
    add(album, "DURATION", None)
    add(album, "COVER", _artwork(alb.get("artworkUrl100")))
    add(album, "LINK", alb.get("collectionViewUrl"))

    tracks = []

    for i, t in enumerate(items, 1):
        if progress:
            progress(f"Processing track {i}/{len(items)}...")

        rows = []

        add(rows, "TITLE", t.get("trackName"))
        add(rows, "DISCNUMBER", t.get("discNumber") or 1)
        add(rows, "TRACK", t.get("trackNumber"))
        add(rows, "ISRC", None)
        add(rows, "ARTIST", t.get("artistName"))
        add(rows, "COMPOSER", t.get("composerName"))
        add(rows, "EXPLICIT", _explicit(t.get("trackExplicitness")))

        duration = t.get("trackTimeMillis")
        add(
            rows,
            "DURATION",
            c.mmss(round(duration / 1000)) if duration else None
        )

        add(rows, "LINK", t.get("trackViewUrl"))

        mark = (
            "<-- linked track"
            if track_id and str(t.get("trackId")) == str(track_id)
            else None
        )

        tracks.append({
            "disc": t.get("discNumber") or 1,
            "track": t.get("trackNumber", "?"),
            "mark": mark,
            "rows": rows
        })

    notes = []

    if not items:
        notes.append("WARNING: iTunes returned no album tracks.")

    if alb.get("trackCount") and len(items) < alb["trackCount"]:
        notes.append(
            f"WARNING: iTunes says {alb['trackCount']} tracks "
            f"but only {len(items)} arrived."
        )

    notes.append(
        "The public iTunes API does not consistently provide "
        "ISRC or record label information."
    )

    return {
        "service": NAME,
        "album": album,
        "tracks": tracks,
        "notes": notes
    }


def get_lines(url, progress=None):
    return c.render_lines(get_data(url, progress))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(
            'Usage: python sources/itunes.py "APPLE_MUSIC_URL"',
            file=sys.stderr
        )
        sys.exit(2)

    try:
        result = get_data(sys.argv[1])
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(f"iTunes error: {exc}", file=sys.stderr)
        sys.exit(1)
