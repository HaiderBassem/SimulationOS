"""Search (Super+D) as a command palette: ranking, actions and SSH hosts.

The parts of simos-search that need no GTK, so they are unit-tested and
timed in CI (tests/test_palette.py). simos-search imports them.
"""
import glob
import os
import re
from dataclasses import dataclass
from typing import List


def match(query, *fields):
    """A score above 0 when every word of the query is in the fields; whole
    names and word starts count most. fields[0] is the name."""
    words = query.lower().split()
    if not words:
        return 0
    text = " ".join(f for f in fields if f).lower()
    text += " " + text.replace("-", "")          # "wifi" finds Wi-Fi
    name = (fields[0] or "").lower()
    if "-" in name and "-" not in query:
        name = name.replace("-", "")
    if not all(w in text for w in words):
        return 0
    score = 1
    q = " ".join(words)
    if name == q:
        score += 100
    elif name.startswith(q):
        score += 60
    elif any(part.startswith(words[0]) for part in name.replace("-", " ").split()):
        score += 35
    elif q in name:
        score += 20
    elif any(part.startswith(words[0]) for part in text.replace("-", " ").split()):
        score += 10                  # a keyword or description word starts with it
    return score


# ── actions (simos-menu --actions) ──────────────────────────────────────────
@dataclass
class Action:
    title: str
    glyph: str
    command: str          # run with bash -c (the list is SimulationOS's own, not user input)
    category: str = ""
    description: str = ""


def parse_actions(text: str) -> List[Action]:
    """Lines of 'GLYPH  Title<TAB>command[<TAB>Category<TAB>Description]'."""
    out = []
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) < 2 or not parts[1].strip():
            continue
        glyph, _, title = parts[0].partition("  ")
        out.append(Action(title.strip() or parts[0].strip(), glyph.strip(), parts[1],
                          parts[2].strip() if len(parts) > 2 else "",
                          parts[3].strip() if len(parts) > 3 else ""))
    return out


# ── SSH hosts ───────────────────────────────────────────────────────────────
KEYWORD = re.compile(r"^([A-Za-z]+)\s*(?:=|\s)\s*(.*)$")
HOST_NAME = re.compile(r"^[A-Za-z0-9_.@:\[\]][A-Za-z0-9_.@:\[\]-]*$")   # never an option, never a pattern


@dataclass
class SshHost:
    alias: str
    hostname: str = ""
    user: str = ""


def ssh_hosts(path=None, _seen=None) -> List[SshHost]:
    """Host entries of ~/.ssh/config (and files it Includes) without wildcards
    or negations, in file order. Each alias is a valid ssh argument."""
    path = path or os.path.expanduser("~/.ssh/config")
    seen = _seen if _seen is not None else set()
    real = os.path.realpath(path)
    if real in seen:
        return []
    seen.add(real)
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    hosts, current = [], []
    for raw in lines:
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        m = KEYWORD.match(line)          # "Key value" or "Key=value" (ssh_config(5))
        if not m:
            continue
        key, value = m.group(1).lower(), m.group(2).strip()
        if key == "include":
            for pattern in value.split():
                pattern = os.path.expanduser(pattern)
                if not os.path.isabs(pattern):
                    pattern = os.path.join(os.path.expanduser("~/.ssh"), pattern)
                for inc in sorted(glob.glob(pattern)):
                    hosts += ssh_hosts(inc, seen)
        elif key == "host":
            current = [SshHost(a) for a in value.split()
                       if not any(c in a for c in "*?!") and HOST_NAME.match(a)]
            hosts += current
        elif key == "match":
            current = []
        elif key == "hostname":
            for h in current:
                h.hostname = h.hostname or value
        elif key == "user":
            for h in current:
                h.user = h.user or value
    unique, names = [], set()
    for h in hosts:
        if h.alias not in names:
            names.add(h.alias)
            unique.append(h)
    return unique


def ssh_command(host: SshHost) -> List[str]:
    """argv that opens the host in a terminal ('--' so it is never an option)."""
    return ["kitty", "--title", f"ssh {host.alias}", "-e", "ssh", "--", host.alias]
