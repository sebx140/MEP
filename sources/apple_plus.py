import re

import common as c
import settings
from . import apple, itunes

# Apple Music (amp-api) is the base. iTunes only fills what Apple Music leaves
# empty, and provides the cover. Nothing from Apple Music is ever overwritten.

NAME = "Apple Music"
TOKEN_LABEL = apple.TOKEN_LABEL
set_token = apple.set_token
matches = apple.matches

# Labels checked for disagreements between the two sources (reported in notes only).
COMPARE = ("ALBUM", "ALBUMARTIST", "BARCODE", "YEAR", "COPYRIGHT")
# Labels that exist only on the iTunes side and are worth adding.
ADD_FROM_ITUNES = ("COVER",)
MAX_COVER = "10000x0w-999.png"


def _max_cover(url):
    """Last path segment of an Apple artwork URL -> max-size PNG request."""
    if not url or "/image/thumb/" not in url:
        return url
    return re.sub(r"/[^/]+$", "/" + MAX_COVER, url)


def _norm(label, value):
    v = str(value).strip()
    if label == "YEAR":
        return v[:10]
    if label == "BARCODE":
        return v.lstrip("0")
    return v.casefold()


def _merge_album(apple_rows, it_rows, notes):
    it = dict(it_rows)
    merged = []
    present = set()
    for label, value in apple_rows:
        present.add(label)
        other = it.get(label)
        if c.is_empty(value) and not c.is_empty(other) and label in it:
            value = other
        elif (label in COMPARE and not c.is_empty(value) and not c.is_empty(other)
              and _norm(label, value) != _norm(label, other)):
            notes.append(f"Apple Music and iTunes differ in {label}: "
                         f"'{value}' vs '{other}' (kept Apple Music).")
        merged.append((label, value))
    for label in ADD_FROM_ITUNES:
        if label not in present and not c.is_empty(it.get(label)):
            value = _max_cover(it[label]) if label == "COVER" else it[label]
            merged.append((label, value))
    return merged


def _merge_tracks(apple_tracks, it_tracks, notes):
    by_pos = {(t["disc"], t["track"]): t for t in it_tracks}
    unmatched = 0
    for t in apple_tracks:
        other = by_pos.get((t["disc"], t["track"]))
        if other is None:
            unmatched += 1
            continue
        a_rows, i_rows = dict(t["rows"]), dict(other["rows"])
        a_title, i_title = a_rows.get("TITLE"), i_rows.get("TITLE")
        if (not c.is_empty(a_title) and not c.is_empty(i_title)
                and str(a_title).strip().casefold() != str(i_title).strip().casefold()):
            notes.append(f"Track {t['disc']}-{t['track']}: title differs "
                         f"('{a_title}' vs '{i_title}'), iTunes not used for it.")
            continue
        t["rows"] = [(k, i_rows[k] if c.is_empty(v) and not c.is_empty(i_rows.get(k)) else v)
                     for k, v in t["rows"]]
        if not t.get("mark") and other.get("mark"):
            t["mark"] = other["mark"]
    if unmatched:
        notes.append(f"{unmatched} Apple Music track(s) had no match in iTunes "
                     f"(the iTunes side only lists audio songs).")


def get_data(url, progress=None):
    data = apple.get_data(url, progress)
    if not settings.get("apple_itunes"):
        return data  # complement turned off in Settings (Ctrl+O)
    if progress:
        progress("Complementing with iTunes...")
    try:
        extra = itunes.get_data(url)
    except Exception as e:  # iTunes is only a complement: never lose the Apple data
        data["notes"].append(f"iTunes complement unavailable: {e}")
        return {**data, "service": NAME}
    notes = data["notes"]
    data["album"] = _merge_album(data["album"], extra["album"], notes)
    _merge_tracks(data["tracks"], extra["tracks"], notes)
    return {"service": NAME, "album": data["album"], "tracks": data["tracks"], "notes": notes}


def get_lines(url, progress=None):
    return c.render_lines(get_data(url, progress))
