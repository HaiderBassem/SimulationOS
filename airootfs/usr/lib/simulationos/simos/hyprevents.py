"""Hyprland's event socket (socket2): connect, split lines, pick events.

Hyprland writes one line per event, "EVENT>>DATA", to every client of
$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket2.sock. A window
that only has to update while visible waits for these instead of asking
Hyprland on a timer (the command center does).
"""
import os
import socket
from typing import List, Optional, Tuple

# After one of these, a window may have been shown or hidden: a workspace or
# special workspace switch, a monitor focus change, a window or workspace
# moving, a monitor added or removed.
VISIBILITY = frozenset({
    "workspace", "workspacev2", "focusedmon", "focusedmonv2", "activespecial", "activespecialv2",
    "movewindow", "movewindowv2", "moveworkspace", "moveworkspacev2",
    "monitoradded", "monitoraddedv2", "monitorremoved", "monitorremovedv2",
})


def path(env=None) -> Optional[str]:
    env = os.environ if env is None else env
    sig = env.get("HYPRLAND_INSTANCE_SIGNATURE")
    if not sig:
        return None
    return os.path.join(env.get("XDG_RUNTIME_DIR") or "/tmp", "hypr", sig, ".socket2.sock")


def connect(env=None) -> Optional[socket.socket]:
    """A connected, non-blocking socket, or None when Hyprland is not there."""
    where = path(env)
    if where is None:
        return None
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.connect(where)
    except OSError:
        sock.close()
        return None
    sock.setblocking(False)
    return sock


def feed(buffer: bytes, chunk: bytes) -> Tuple[List[str], bytes]:
    """Add what recv() returned; returns the complete lines and the rest."""
    *lines, rest = (buffer + chunk).split(b"\n")
    return [line.decode(errors="replace") for line in lines], rest


def name(line: str) -> str:
    return line.partition(">>")[0]


def affects_visibility(lines) -> bool:
    return any(name(line) in VISIBILITY for line in lines)
