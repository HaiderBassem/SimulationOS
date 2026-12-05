"""The building blocks of a settings page.

pages.py describes every page with these; app.py turns them into widgets.
A row knows how to read its value (get) and change it (set); everything else
- the widget, search, errors shown as a toast - is done for it.
"""
import os
import sys
from dataclasses import dataclass
from typing import Any, Callable, Optional

from backend import apply_desktop, conf_set

# Simulation Core's schema (../simos/config.py): defaults, ranges, validation.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from simos import config  # noqa: E402


@dataclass
class Row:
    title: str
    subtitle: str = ""
    keywords: str = ""                    # extra words search should match
    visible: Callable[[], bool] = lambda: True


@dataclass
class Switch(Row):
    get: Callable[[], bool] = None
    set: Callable[[bool], None] = None


@dataclass
class Spin(Row):
    get: Callable[[], float] = None
    set: Callable[[float], None] = None
    low: float = 0
    high: float = 100
    step: float = 1
    digits: int = 0


@dataclass
class Choice(Row):
    get: Callable[[], str] = None
    set: Callable[[str], None] = None
    options: Any = ()                     # [(value, label)] or a function returning it


@dataclass
class Button(Row):
    label: str = "Open"
    action: Callable[[], None] = None
    style: str = ""                       # "suggested" | "destructive" | ""


@dataclass
class Info(Row):
    value: Callable[[], str] = lambda: ""


@dataclass
class Custom(Row):
    build: Callable[[Any], Any] = None    # build(window) -> Gtk.Widget


@dataclass
class Group:
    title: str
    rows: list
    description: str = ""


@dataclass
class Page:
    id: str
    title: str
    icon: str
    groups: list
    description: str = ""


# ── bindings: one line per setting in pages.py ──────────────────────────────
# Defaults and ranges come from the schema (simos/config.py); values are read
# as commands see them, so an invalid line in your file shows the default
# that is really in effect.
def value(key):
    """KEY's effective value, typed (bool, int, float or str)."""
    return config.get(key)


def limits(key):
    """low/high for a Spin row, from the schema."""
    k = config.SCHEMA[key]
    return dict(low=k.low, high=k.high)


def conf_bool(key, after: Optional[Callable] = None):
    """A 1/0 KEY in simos.conf as (get, set); `after` runs once it is saved."""
    assert config.SCHEMA[key].kind == "bool", key

    def set_(v):
        conf_set(key, "1" if v else "0")
        if after:
            after()
    return dict(get=lambda: value(key), set=set_)


def conf_num(key, after: Optional[Callable] = None):
    """A number with its range: use as Spin(..., **conf_num(KEY))."""
    k = config.SCHEMA[key]
    assert k.kind in ("int", "float"), key

    def set_(v):
        conf_set(key, int(v) if k.kind == "int" else round(v, 2))
        if after:
            after()
    return dict(get=lambda: value(key), set=set_, **limits(key))


def conf_str(key, after: Optional[Callable] = None):
    assert config.SCHEMA[key].kind in ("choice", "text", "float"), key

    def set_(v):
        conf_set(key, v)
        if after:
            after()
    return dict(get=lambda: config.effective()[0][key], set=set_)


# Desktop options: saved in simos.conf, applied by hyprland.lua at once.
def desktop_bool(key):
    return conf_bool(key, after=apply_desktop)


def desktop_num(key):
    return conf_num(key, after=apply_desktop)
