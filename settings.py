"""MEP settings.

To add an option, add ONE dict to OPTIONS below. The Settings screen (Ctrl+O) lists
it automatically, and any code can read it with settings.get("key").

Option types:
  bool   -> {"key", "label", "help", "type": "bool", "default": True}
  choice -> {"key", "label", "help", "type": "choice", "choices": ["a", "b"], "default": "a"}

Values are stored in config/config.json under "settings". If a value is missing or
invalid, the default is used, so adding or removing options never breaks an old config.
"""

import common as c

OPTIONS = [
    {
        "key": "apple_itunes",
        "label": "Apple Music: complete with iTunes",
        "help": "Fills empty Apple Music fields from iTunes and adds the max-size cover. "
                "Apple Music values are never overwritten.",
        "type": "bool",
        "default": True,
    },
    # Example of a future option (copy, edit and uncomment):
    # {
    #     "key": "cover_format",
    #     "label": "Cover format",
    #     "help": "File type requested for the cover URL.",
    #     "type": "choice",
    #     "choices": ["png", "jpg"],
    #     "default": "png",
    # },
]

_BY_KEY = {o["key"]: o for o in OPTIONS}


def _valid(opt, value):
    if opt["type"] == "bool":
        return isinstance(value, bool)
    if opt["type"] == "choice":
        return value in opt["choices"]
    return False


def get(key):
    """Current value of an option (default if unset, invalid or the config can't be read)."""
    opt = _BY_KEY[key]
    try:
        value = c.get_section("settings").get(key, opt["default"])
    except (ValueError, OSError):
        return opt["default"]
    return value if _valid(opt, value) else opt["default"]


def save(key, value):
    """Saves an option. Raises ValueError for an invalid value, or the config's own errors."""
    opt = _BY_KEY[key]
    if not _valid(opt, value):
        raise ValueError(f"Invalid value for {key}: {value!r}")
    section = c.get_section("settings")
    section[key] = value
    c.save_section("settings", section)


def next_value(key):
    """The value after the current one: flips a bool, cycles through a choice list."""
    opt = _BY_KEY[key]
    current = get(key)
    if opt["type"] == "bool":
        return not current
    choices = opt["choices"]
    return choices[(choices.index(current) + 1) % len(choices)]
