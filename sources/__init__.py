from . import tidal, apple, apple_plus, deezer, qobuz, musicbrainz

# To add a service: create sources/xxx.py (see README) and add it to this list.
# Apple Music uses apple_plus (Apple Music + iTunes); apple.py and itunes.py stay as its building blocks.
SOURCES = [tidal, apple_plus, deezer, qobuz, musicbrainz]


def detect(url):
    for s in SOURCES:
        if s.matches(url):
            return s
    return None
