import json, re, sys, urllib.request
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).parent


class AuthError(Exception):
    pass


# ---------------- config ----------------

CONFIG_DIR = HERE / "config"
CONFIG = CONFIG_DIR / "config.json"
OLD_CONFIG = HERE / "config.json"  # location used by earlier versions; moved automatically
DEFAULTS = {
    "tidal": {"client_id": "", "client_secret": "", "country": "CL"},
    "apple": {"token": "", "storefront": "cl"},
    "qobuz": {"app_id": "", "user_auth_token": ""},
    "musicbrainz": {"contact": ""},  # email for the User-Agent header
    "settings": {},  # see settings.py
}


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{path.name} is not valid JSON ({e}). Check quotes and commas.")


def _write(data):
    CONFIG_DIR.mkdir(exist_ok=True)
    CONFIG.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _load_all():
    if not CONFIG.exists() and OLD_CONFIG.exists():
        CONFIG_DIR.mkdir(exist_ok=True)
        OLD_CONFIG.replace(CONFIG)
    existed = CONFIG.exists()
    data = _read(CONFIG) if existed else {}
    changed = not existed
    for name, default in DEFAULTS.items():
        sec = data.setdefault(name, {})
        for k, v in default.items():
            if k not in sec:
                sec[k] = v
                changed = True
    if changed:
        _write(data)
    return data


def ensure_config():
    _load_all()


def get_section(name):
    return _load_all()[name]


def save_section(name, values):
    data = _load_all()
    data[name] = values
    _write(data)


# ---------------- http ----------------

def http_json(url, headers=None, data=None):
    req = urllib.request.Request(url, headers=headers or {}, data=data)
    with urllib.request.urlopen(req) as r:
        return json.load(r)


# ---------------- data model ----------------
# Every source returns:
#   {"service": str,
#    "album":  [(LABEL, value), ...],
#    "tracks": [{"disc": int, "track": int, "mark": str|None, "rows": [(LABEL, value), ...]}, ...],
#    "notes":  [str, ...]}

def add(rows, label, value):
    rows.append((label, value))


def is_empty(v):
    return v in (None, "", [])


def fmt(v):
    return "(n/a)" if is_empty(v) else str(v)


def mmss(seconds):
    if not isinstance(seconds, int):
        return "?"
    return f"{seconds // 60}:{seconds % 60:02d}"


def render_lines(data):
    L = ["=== ALBUM (shared by all tracks) ==="]
    L += [f"{k:<14}: {fmt(v)}" for k, v in data["album"]]
    for t in data["tracks"]:
        L.append("")
        mark = f"  {t['mark']}" if t.get("mark") else ""
        L.append(f"=== TRACK {t['disc']}-{t['track']} ==={mark}")
        L += [f"{k:<14}: {fmt(v)}" for k, v in t["rows"]]
    for n in data.get("notes", []):
        L += ["", n]
    return L


def to_json_obj(data):
    return {
        "service": data.get("service"),
        "album": dict(data["album"]),
        "tracks": [{"disc": t["disc"], "track": t["track"], **dict(t["rows"])} for t in data["tracks"]],
        "notes": data.get("notes", []),
    }


def export(data):
    """Writes .txt and .json into the exports folder. Returns the two paths."""
    album = dict(data["album"])
    name = f"{album.get('ALBUM') or 'album'} - {album.get('ALBUMARTIST') or ''}".strip(" -")
    name = re.sub(r'[\\/:*?"<>|]', "_", name)
    out = HERE / "exports"
    out.mkdir(exist_ok=True)
    txt, js = out / f"{name}.txt", out / f"{name}.json"
    txt.write_text("\n".join(render_lines(data)), encoding="utf-8")
    js.write_text(json.dumps(to_json_obj(data), indent=2, ensure_ascii=False), encoding="utf-8")
    return [txt, js]
