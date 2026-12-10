from . import tidal, apple, deezer, qobuz

# To add a service: create sources/xxx.py (see README) and add it to this list.
SOURCES = [tidal, apple, deezer, qobuz]


def detect(url):
    for s in SOURCES:
        if s.matches(url):
            return s
    return None
