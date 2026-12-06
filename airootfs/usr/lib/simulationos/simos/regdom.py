"""The Wi-Fi regulatory country (/etc/conf.d/wireless-regdom).

Without a country the kernel stays on the world domain "00": fewer 5 GHz
channels, lower transmit power, no DFS channels. And every boot logs a
failure, because /usr/bin/set-wireless-regdom exits 1 when nothing is set.

wireless-regdb ships the file with one commented line per country it knows:
that list is the allow-list here. The country is chosen once from the time
zone (the installer), and can be changed in Settings (simos-admin
wifi-country, which runs /usr/lib/simulationos/wifi-country as root).

Pure functions; reading and writing happen in the callers.

    known(conf)                       the countries the file offers
    current(conf)                     the country set, or None
    render(conf, cc)                  the file with cc set (and nothing else)
    country_for_zone(zone, tab, tab1970)  "Europe/Oslo" -> "NO", or None
    zone_of(localtime_target)         "/usr/share/zoneinfo/Asia/Baghdad" -> "Asia/Baghdad"
"""
import re
from typing import Optional, Set

CONF = "/etc/conf.d/wireless-regdom"
ZONE_TAB = "/usr/share/zoneinfo/zone.tab"
ZONE1970_TAB = "/usr/share/zoneinfo/zone1970.tab"
WORLD = "00"

CODE = re.compile(r"^(00|[A-Z]{2})$")
_LINE = re.compile(r'^(?P<hash>#?)\s*WIRELESS_REGDOM="(?P<cc>[^"]*)"\s*$')


def valid(cc) -> bool:
    return isinstance(cc, str) and bool(CODE.match(cc))


def known(conf: str) -> Set[str]:
    out = set()
    for line in conf.splitlines():
        m = _LINE.match(line)
        if m and valid(m.group("cc")):
            out.add(m.group("cc"))
    return out


def current(conf: str) -> Optional[str]:
    """The value set-wireless-regdom would use (the last assignment wins, as in sh)."""
    cc = None
    for line in conf.splitlines():
        m = _LINE.match(line)
        if m and not m.group("hash"):
            cc = m.group("cc") or None
    return cc if cc and valid(cc) else None


def render(conf: str, cc: str) -> str:
    """conf with every assignment commented out and cc's line uncommented.

    The rest of the file (comments, order) is kept, so pacman's .pacnew
    comparison stays readable. Raises ValueError for a country the file does
    not offer.
    """
    if not valid(cc) or cc not in known(conf):
        raise ValueError(f"not a Wi-Fi country this system knows: {cc!r}")
    out, done = [], False
    for line in conf.splitlines():
        m = _LINE.match(line)
        if m:
            if m.group("cc") == cc and not done:
                line, done = f'WIRELESS_REGDOM="{cc}"', True
            elif not m.group("hash"):
                line = "#" + line
        out.append(line)
    return "\n".join(out) + "\n"


def _first_country(tab: str, zone: str) -> Optional[str]:
    for line in tab.splitlines():
        if line.startswith("#"):
            continue
        f = line.split("\t")
        if len(f) >= 3 and f[2] == zone:
            cc = f[0].split(",")[0]
            return cc if valid(cc) else None
    return None


def country_for_zone(zone: str, tab: str, tab1970: str = "") -> Optional[str]:
    """The country of a time zone.

    zone.tab first: one country per zone, and it still lists zones that
    tzdata has turned into links (Europe/Oslo is a link to Europe/Berlin
    since 2022, and zone1970.tab does not list it). zone1970.tab second,
    taking its first country. None when neither knows the zone (UTC, or a
    backward alias such as Asia/Calcutta).
    """
    if not zone:
        return None
    return _first_country(tab, zone) or (_first_country(tab1970, zone) if tab1970 else None)


def zone_of(localtime_target: str) -> Optional[str]:
    """The zone name from where /etc/localtime points."""
    m = re.search(r"zoneinfo/(?:posix/|right/)?(.+)$", localtime_target or "")
    return m.group(1) if m else None
