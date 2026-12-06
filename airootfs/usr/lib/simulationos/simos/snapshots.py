"""System snapshots (Snapper on the Btrfs layout of docs/adr/0023).

Reads Snapper's list and turns it into what a person asks: "what can I go
back to?". A pacman transaction's pre and post snapshots become one entry,
"before" and "after" an update. Nothing here changes the system: creating,
deleting and restoring are commands (simos snapshots ...), the last one
through simos-admin.

    available(run)          does this system have snapshots? (reason if not)
    entries(run)            the snapshots, newest first, pairs joined
    running_snapshot()      the snapshot this boot started from, or None
"""
import datetime
import json
import os
import re
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from typing import Callable, List, Optional, Tuple

SNAPPER = "snapper"
CONFIG = "root"
RUN_MARK = "/run/simos-snapshot/subvolume"       # written by the initrd overlay
DESCRIPTION = re.compile(r"^[^\x00-\x1f\x7f]{1,100}$")


@dataclass
class Entry:
    number: int                 # the snapshot to go back to
    date: str                   # "2026-12-06 03:09:49" (Snapper's, local time)
    kind: str                   # "install", "update" or "manual"
    description: str
    after: Optional[int] = None  # an update's "after" snapshot
    important: bool = False      # kept by cleanup (Snapper's important=yes)
    cleanup: str = ""            # "" = kept until you delete it

    def to_dict(self):
        return asdict(self)


@dataclass
class Status:
    ok: bool
    reason: str = ""
    entries: List[Entry] = field(default_factory=list)


def _snapper(run, *args) -> Tuple[int, str]:
    try:
        r = run([SNAPPER, "--jsonout", "-c", CONFIG, *args], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""
    return r.returncode, (r.stdout if r.returncode == 0 else r.stderr)


def parse(text) -> List[Entry]:
    """Snapper's --jsonout list -> entries, newest first."""
    return parse_rows(json.loads(text).get(CONFIG, []))


def read_info(snapshots_dir="/.snapshots") -> Optional[list]:
    """The snapshots from Snapper's own records, <dir>/N/info.xml, as rows
    shaped like `snapper --jsonout list`. None if the directory is unreadable.

    Used when Snapper cannot answer: booted into a snapshot from the GRUB
    menu, / is an overlay and Snapper refuses ("subvolume is not a btrfs
    subvolume"), which is exactly when a person needs the list to go back.
    info.xml dates are UTC; Snapper's list shows local time, so they are
    converted."""
    try:
        names = os.listdir(snapshots_dir)
    except OSError:
        return None
    rows = []
    for name in names:
        if not name.isdigit():
            continue
        try:
            root = ET.parse(os.path.join(snapshots_dir, name, "info.xml")).getroot()
        except (OSError, ET.ParseError):
            continue
        num = root.findtext("num", "")
        if num != name:                 # a record that does not describe its own directory
            continue
        date = root.findtext("date", "")
        try:
            date = (datetime.datetime.strptime(date, "%Y-%m-%d %H:%M:%S")
                    .replace(tzinfo=datetime.timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S"))
        except ValueError:
            pass
        pre = root.findtext("pre_num")
        userdata = {}
        for ud in root.findall("userdata"):
            if ud.findtext("key"):
                userdata[ud.findtext("key")] = ud.findtext("value", "")
        rows.append({"number": int(num), "type": root.findtext("type", "single"),
                     "pre-number": int(pre) if pre and pre.isdigit() else None,
                     "date": date, "description": root.findtext("description", ""),
                     "cleanup": root.findtext("cleanup", ""), "userdata": userdata or None})
    return rows


def parse_rows(rows) -> List[Entry]:
    """Snapper's list rows -> entries, newest first."""
    by_pre = {r["pre-number"]: r for r in rows if r.get("type") == "post"}
    out = []
    for r in rows:
        n, kind = r.get("number", 0), r.get("type")
        if n == 0 or kind == "post":           # 0 is the running system
            continue
        desc = (r.get("description") or "").strip()
        userdata = r.get("userdata") or {}
        e = Entry(n, r.get("date", ""), "manual", desc, important=userdata.get("important") == "yes",
                  cleanup=r.get("cleanup") or "")
        if kind == "pre":
            e.kind = "update"
            post = by_pre.get(n)
            e.after = post["number"] if post else None
            e.description = desc or "package update"
        elif desc == "Fresh install":
            e.kind = "install"
        out.append(e)
    return sorted(out, key=lambda e: e.number, reverse=True)


EXT4 = ("this system was installed on ext4, so it has no system snapshots; "
        "simos-update undo puts back the packages from before an update")


def is_btrfs(path="/.snapshots") -> bool:
    try:
        with open("/proc/self/mounts") as f:
            fs = {line.split()[1]: line.split()[2] for line in f if len(line.split()) > 2}
    except OSError:
        return False
    return fs.get(path) == "btrfs"


def available(run: Callable = subprocess.run, snapshots_dir="/.snapshots") -> Tuple[bool, str]:
    if not is_btrfs(snapshots_dir):
        return False, EXT4
    rc, out = _snapper(run, "list-configs")
    if rc == 127:
        return False, "Snapper is not installed"
    if rc != 0:
        return False, out.strip() or "Snapper does not answer"
    return True, ""


def entries(run: Callable = subprocess.run, snapshots_dir="/.snapshots", btrfs: Callable = is_btrfs) -> Status:
    if not btrfs(snapshots_dir):
        return Status(False, EXT4)
    rc, out = _snapper(run, "list")
    if rc == 0:
        try:
            return Status(True, entries=parse(out))
        except (ValueError, KeyError, AttributeError) as e:
            return Status(False, f"cannot read Snapper's list: {e}")
    # Snapper cannot answer (booted into a snapshot: / is an overlay):
    # its own records still can.
    rows = read_info(snapshots_dir)
    if rows is not None:
        return Status(True, entries=parse_rows(rows))
    if rc == 127:
        return Status(False, "Snapper is not installed")
    return Status(False, out.strip() or "snapper list failed")


def running_snapshot(mark=RUN_MARK) -> Optional[int]:
    """The snapshot this boot started from (chosen in GRUB's menu), or None."""
    try:
        with open(mark) as f:
            m = re.search(r"@snapshots/(\d+)/snapshot", f.read())
    except OSError:
        return None
    return int(m.group(1)) if m else None


def create_argv(description):
    if not DESCRIPTION.match(description or ""):
        raise ValueError("a description is 1 to 100 printable characters")
    return [SNAPPER, "-c", CONFIG, "create", "--description", description, "--userdata", "important=yes"]


def delete_argv(number):
    if not re.fullmatch(r"[1-9][0-9]{0,5}", str(number)):
        raise ValueError("not a snapshot number")
    return [SNAPPER, "-c", CONFIG, "delete", str(number)]


def free_space(path="/.snapshots") -> Optional[Tuple[int, int]]:
    """(free, total) bytes of the filesystem the snapshots share with /."""
    try:
        st = os.statvfs(path)
    except OSError:
        return None
    return st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize
