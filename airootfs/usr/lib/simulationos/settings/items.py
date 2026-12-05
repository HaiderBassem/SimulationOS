"""The building blocks of a settings page.

pages.py describes every page with these; app.py turns them into widgets.
A row knows how to read its value (get) and change it (set); everything else
- the widget, search, errors shown as a toast - is done for it.
"""
from dataclasses import dataclass
from typing import Any, Callable, Optional

from backend import apply_desktop, conf_get, conf_set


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
def conf_bool(key, default=True, after: Optional[Callable] = None):
    """A 1/0 KEY in simos.conf as (get, set); `after` runs once it is saved."""
    def get():
        return conf_get(key, "1" if default else "0") in ("1", "true", "yes", "on")

    def set_(v):
        conf_set(key, "1" if v else "0")
        if after:
            after()
    return dict(get=get, set=set_)


def conf_num(key, default=0, after: Optional[Callable] = None, cast=int):
    def get():
        try:
            return cast(float(conf_get(key, str(default))))
        except ValueError:
            return default

    def set_(v):
        conf_set(key, cast(v) if cast is int else round(v, 2))
        if after:
            after()
    return dict(get=get, set=set_)


def conf_str(key, default="", after: Optional[Callable] = None):
    def set_(v):
        conf_set(key, v)
        if after:
            after()
    return dict(get=lambda: conf_get(key, default), set=set_)


# Desktop options: saved in simos.conf, applied by hyprland.lua at once.
def desktop_bool(key, default=True):
    return conf_bool(key, default, after=apply_desktop)


def desktop_num(key, default=0, cast=int):
    return conf_num(key, default, after=apply_desktop, cast=cast)
