"""The simos.conf schema: every setting's type, default, range and meaning.

One source for:
- the shipped /etc/xdg/simulationos/simos.conf (checked against it in CI:
  same keys, same defaults);
- Settings (ranges and defaults of its rows, settings/items.py);
- shell commands (simos_get in common.sh validates against the generated
  /usr/lib/simulationos/simos.conf.schema and falls back to the default);
- `simos config check` and the health check, which report invalid values.

The file format does not change: KEY=value lines, the user's file
(~/.config/simulationos/simos.conf) overriding the system one. An empty
value means "the default". Patterns are written so that both Python's re and
bash's [[ =~ ]] (POSIX ERE) read them the same way.
"""
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

SYSTEM_CONF = "/etc/xdg/simulationos/simos.conf"
SCHEMA_TSV = "/usr/lib/simulationos/simos.conf.schema"


def user_conf():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "simulationos", "simos.conf")


@dataclass(frozen=True)
class Key:
    name: str
    kind: str                       # bool | int | float | choice | text
    default: str                    # as written in simos.conf
    description: str
    low: Optional[float] = None     # int, float
    high: Optional[float] = None
    choices: Tuple[str, ...] = ()   # choice
    pattern: str = ""               # text: the whole value must match
    shipped: bool = True            # False: documented, not in the shipped file
    hint: str = ""                  # text: what a valid value looks like, in words

    def check(self, raw: str) -> Optional[str]:
        """None if `raw` is valid, else what was expected (plain words)."""
        if raw == "":
            return None                                  # empty = the default
        if self.kind == "bool":
            return None if raw in ("0", "1") else "1 (on) or 0 (off)"
        if self.kind in ("int", "float"):
            num = r"-?[0-9]+" if self.kind == "int" else r"-?[0-9]+(\.[0-9]+)?"
            what = ("a whole number" if self.kind == "int" else "a number") + self.range_text()
            if not re.fullmatch(num, raw):
                return what
            v = float(raw)
            if (self.low is not None and v < self.low) or (self.high is not None and v > self.high):
                return what
            return None
        if self.kind == "choice":
            return None if raw in self.choices else "one of " + ", ".join(self.choices)
        if self.pattern and not re.fullmatch(self.pattern, raw):
            return self.hint or f"text matching {self.pattern}"
        return None

    def range_text(self):
        if self.low is None and self.high is None:
            return ""
        fmt = (lambda x: str(int(x))) if self.kind == "int" else (lambda x: f"{x:g}")
        return f" from {fmt(self.low)} to {fmt(self.high)}"

    def parse(self, raw: str):
        """The typed value of a valid raw string."""
        if self.kind == "bool":
            return raw == "1"
        if self.kind == "int":
            return int(raw)
        if self.kind == "float":
            return float(raw)
        return raw


def _k(name, kind, default, description, **kw):
    return Key(name, kind, default, description, **kw)


PRAYER_METHODS = ("auto", "MWL", "ISNA", "Egypt", "Makkah", "Karachi", "Tehran", "Jafari",
                  "Kuwait", "Qatar", "Dubai", "Turkey", "Singapore")
HEX = "[0-9a-fA-F]{6}"

KEYS: List[Key] = [
    _k("WALLPAPER", "text", "cabin", "Wallpaper until you pick one: a shipped name or a file path",
       pattern=r"[^ ].*", hint="a wallpaper name or a file path"),
    _k("OSD_STEP", "int", "5", "Volume and brightness change per key press, %", low=1, high=20),
    _k("VOLUME_LIMIT", "float", "1.0", "Maximum volume (1.0 = 100 %)", low=1.0, high=1.5),
    _k("IDLE_DIM_TO", "int", "15", "Dim the screen to this % before locking", low=0, high=80),
    _k("IDLE_SUSPEND_ON_AC", "bool", "0", "Also suspend when idle on AC power"),
    _k("PAUSE_MEDIA_ON_LOCK", "bool", "1", "Pause music and video when the screen locks"),
    _k("BATTERY_LOW", "int", "20", "Low battery warning, %", low=5, high=50),
    _k("BATTERY_CRITICAL", "int", "10", "Critical battery warning, %", low=3, high=30),
    _k("BATTERY_ACTION", "int", "5", "Suspend or hibernate at this battery %", low=2, high=15),
    _k("AUTO_POWER_PROFILE", "bool", "1", "Power saver on battery, balanced on AC"),
    _k("CHARGE_LIMIT", "int", "80", "Stop charging at this % (100 = off)", low=50, high=100),
    _k("MEMORY_WARN", "int", "10", "Warn when less than this % of memory is left (0 = off)", low=0, high=30),
    _k("LAYOUT_PER_WINDOW", "bool", "1", "Each window remembers its keyboard layout"),
    _k("LAYOUT_NEW_WINDOW", "choice", "first", "Layout of a new window", choices=("first", "keep")),
    _k("PRAYER_TIMES", "choice", "auto", "Prayer times (auto = by time zone)", choices=("auto", "1", "0")),
    _k("PRAYER_METHOD", "choice", "auto", "Prayer time calculation method", choices=PRAYER_METHODS),
    _k("PRAYER_ASR", "choice", "auto", "Asr calculation", choices=("auto", "shafi", "hanafi")),
    _k("PRAYER_REMIND", "int", "10", "Remind this many minutes before (0 = at the time)", low=0, high=60),
    _k("PRAYER_NOTIFY", "bool", "1", "Prayer notifications"),
    _k("PRAYER_LAT", "float", "", "Latitude for prayer times (default: your time zone's city)",
       low=-90, high=90, shipped=False),
    _k("PRAYER_LON", "float", "", "Longitude for prayer times", low=-180, high=180, shipped=False),
    _k("PRAYER_CITY", "text", "", "Place name shown with prayer times", shipped=False),
    _k("THEME_FOLLOW_WALLPAPER", "bool", "0", "Recolour the desktop on every wallpaper change"),
    _k("DEV_KEEP", "text", "", "Containers dev mode never stops, separated by spaces",
       pattern=r"[A-Za-z0-9_. -]*", hint="container names separated by spaces"),
    _k("NIGHT_TEMP", "int", "4000", "Night light colour temperature, kelvin", low=2500, high=6000),
    _k("REMEMBER_MODE", "bool", "1", "Re-apply the desktop mode at login"),
    _k("OCR_LANGS", "text", "eng+ara", "Text recognition languages (tesseract codes joined by +)",
       pattern=r"[a-z_]+(\+[a-z_]+)*", hint="language codes joined by +, like eng+ara"),
    _k("RECORD_AUDIO", "bool", "1", "Screen recordings include sound"),
    _k("GAPS_IN", "int", "4", "Space between windows, px", low=0, high=40),
    _k("GAPS_OUT", "int", "8", "Space around the screen edge, px", low=0, high=80),
    _k("BORDER_SIZE", "int", "2", "Border around the active window, px", low=0, high=10),
    _k("ROUNDING", "int", "18", "Corner radius, px", low=0, high=40),
    _k("BLUR", "bool", "1", "Blur behind translucent windows and panels"),
    _k("DIM_INACTIVE", "bool", "0", "Dim windows you are not using"),
    _k("FOCUS_FOLLOWS_MOUSE", "bool", "1", "Focus follows the mouse (0 = click to focus)"),
    _k("POINTER_SPEED", "float", "0", "Pointer speed, -1 (slow) to 1 (fast)", low=-1, high=1),
    _k("NATURAL_SCROLL", "bool", "1", "Touchpad scrolls like a phone"),
    _k("TAP_TO_CLICK", "bool", "1", "Tap the touchpad to click"),
    _k("REPEAT_RATE", "int", "25", "Key repeat, characters per second", low=5, high=80),
    _k("REPEAT_DELAY", "int", "600", "Delay before a held key repeats, ms", low=150, high=1200),
    _k("THEME_CUSTOM", "text", "", "Your accent colours: RRGGBB or RRGGBB,RRGGBB",
       pattern=f"({HEX}(,{HEX})?)?", hint="one or two colours like 3584e4,f6d32d"),
    _k("APPEARANCE", "choice", "dark", "Dark or light desktop", choices=("dark", "light")),
    _k("FOCUS_MINUTES", "int", "25", "Focus session length, minutes", low=5, high=180),
]
SCHEMA: Dict[str, Key] = {k.name: k for k in KEYS}
assert not any(";" in f for k in KEYS for f in (k.default, k.pattern, *k.choices)), "';' separates the shell schema"

LINE = re.compile(r"^([A-Z_][A-Z0-9_]*)=(.*)$")


def parse(text: str) -> Dict[str, Tuple[str, int]]:
    """KEY -> (value, line number). Same rules as every reader: the last line
    wins, surrounding spaces and double quotes are removed."""
    out = {}
    for n, line in enumerate(text.splitlines(), 1):
        m = LINE.match(line)
        if m:
            out[m.group(1)] = (m.group(2).strip().strip('"'), n)
    return out


def read(path) -> Dict[str, Tuple[str, int]]:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return parse(f.read())
    except OSError:
        return {}


@dataclass
class Problem:
    file: str
    line: int
    key: str
    value: str
    message: str            # plain words
    fallback: str = ""      # the value used instead

    def to_dict(self):
        return dict(self.__dict__)


def check(values: Dict[str, Tuple[str, int]], path: str, fallback: Dict[str, str] = None) -> List[Problem]:
    """Problems in one file: unknown keys and invalid values."""
    out = []
    for key, (raw, line) in sorted(values.items(), key=lambda kv: kv[1][1]):
        spec = SCHEMA.get(key)
        if spec is None:
            close = [k for k in SCHEMA if k.replace("_", "") == key.replace("_", "")]
            hint = f" (did you mean {close[0]}?)" if close else ""
            out.append(Problem(path, line, key, raw, f"{key} is not a SimulationOS setting{hint}; it is ignored"))
            continue
        expected = spec.check(raw)
        if expected:
            fb = (fallback or {}).get(key, spec.default)
            out.append(Problem(path, line, key, raw, f"{key} should be {expected}; the default {fb or '(empty)'} is used",
                               fb))
    return out


def effective(system_path=SYSTEM_CONF, user_path=None):
    """(values, problems): the value of every key as commands see it - yours if
    valid, else the system's if valid, else the schema default - and every
    problem found in the user's file."""
    user_path = user_path or user_conf()
    sys_vals, usr_vals = read(system_path), read(user_path)
    values, fallback = {}, {}
    for k in KEYS:
        v = sys_vals.get(k.name, ("", 0))[0]
        fallback[k.name] = v if v and k.check(v) is None else k.default
    problems = check(usr_vals, user_path, fallback)
    bad = {p.key for p in problems}
    for k in KEYS:
        v = usr_vals.get(k.name, ("", 0))[0]
        values[k.name] = v if v and k.name not in bad else fallback[k.name]
    return values, problems


def get(key, system_path=SYSTEM_CONF, user_path=None):
    """One setting, typed (bool/int/float/str), never invalid."""
    spec = SCHEMA[key]
    raw = effective(system_path, user_path)[0][key]
    return spec.parse(raw) if raw != "" else ("" if spec.kind == "text" else None)


def check_shipped(text: str) -> List[str]:
    """CI: the shipped simos.conf has exactly the schema's keys and defaults."""
    errors, vals = [], parse(text)
    for k in KEYS:
        if k.shipped and k.name not in vals:
            errors.append(f"{k.name} is in the schema but not in the shipped simos.conf")
        elif k.name in vals and vals[k.name][0] != k.default:
            errors.append(f"{k.name}: shipped value {vals[k.name][0]!r} differs from the schema default {k.default!r}")
    for p in check(vals, "simos.conf"):
        errors.append(f"line {p.line}: {p.message}")
    return errors


def tsv() -> str:
    """The schema for shell commands (simos_get in common.sh): one line per key,
    KEY;kind;default;low;high;choices(|);pattern. Semicolons, not tabs: bash's
    read merges adjacent whitespace separators and would lose empty fields."""
    rows = ["# Generated from /usr/lib/simulationos/simos/config.py - do not edit.",
            "# Read by simos_get (common.sh): KEY;kind;default;low;high;choices;pattern"]
    num = lambda x: "" if x is None else f"{x:g}"   # noqa: E731
    for k in KEYS:
        rows.append(";".join([k.name, k.kind, k.default, num(k.low), num(k.high), "|".join(k.choices), k.pattern]))
    return "\n".join(rows) + "\n"
