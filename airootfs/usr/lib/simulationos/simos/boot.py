"""How long the last boots took, phase by phase (simos boot).

From systemd's own record of each boot (the journal's "Startup finished"
message, MESSAGE_ID b07a249c...): firmware, boot loader, kernel, initrd,
userspace. Read-only.

What "loader" means: with GRUB (which does not report its own timings)
systemd takes it from the firmware's ACPI performance table: from the
moment the firmware starts the boot loader until the kernel takes over.
It includes the menu countdown (GRUB_TIMEOUT), any time the menu waited
for you (a key press stops the countdown), and reading the kernel and the
initramfs through the firmware.
"""
import os
import re
import subprocess
from dataclasses import asdict, dataclass, field
from typing import Callable, List, Optional

STARTUP_FINISHED = "b07a249cd024414a82dd00cd181378ff"   # SD_MESSAGE_STARTUP_FINISHED
PHASES = ("firmware", "loader", "kernel", "initrd", "userspace")
GRUB_DEFAULT = "/etc/default/grub"


@dataclass
class Boot:
    boot_id: str
    time: float                                    # Unix time of the record
    seconds: dict = field(default_factory=dict)    # phase -> seconds (only the phases reported)

    @property
    def total(self):
        return sum(self.seconds.values())

    def to_dict(self):
        return dict(asdict(self), total=round(self.total, 3))


_UNIT = {"min": 60.0, "s": 1.0, "ms": 0.001, "us": 0.000001, "µs": 0.000001, "h": 3600.0}
_PART = re.compile(r"(\d+(?:\.\d+)?)(min|ms|us|µs|s|h)\b")


def duration(text: str) -> Optional[float]:
    """'1min 2.5s' -> 62.5; '755ms' -> 0.755."""
    parts = _PART.findall(text)
    if not parts:
        return None
    return sum(float(n) * _UNIT[u] for n, u in parts)


def parse_message(message: str) -> dict:
    """'Startup finished in 6.396s (firmware) + 28.059s (loader) + ...'"""
    out = {}
    body = message.split(" in ", 1)[-1].split(" = ")[0]
    for chunk in body.split(" + "):
        m = re.match(r"\s*(.+?)\s*\((\w+)\)", chunk)
        if m and m.group(2) in PHASES:
            d = duration(m.group(1))
            if d is not None:
                out[m.group(2)] = round(d, 3)
    return out


def boots(run: Callable = subprocess.run, limit: int = 10) -> List[Boot]:
    """The last boots that finished starting, oldest first."""
    import json
    try:
        r = run(["journalctl", "--no-pager", "-q", "-o", "json", f"MESSAGE_ID={STARTUP_FINISHED}", "_PID=1"],
                capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = []
    for line in (r.stdout or "").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        msg = e.get("MESSAGE")
        if not isinstance(msg, str):
            continue
        try:
            t = int(e.get("__REALTIME_TIMESTAMP", 0)) / 1e6
        except ValueError:
            t = 0.0
        out.append(Boot(e.get("_BOOT_ID", ""), t, parse_message(msg)))
    return out[-limit:]


def grub_timeout(path=GRUB_DEFAULT) -> Optional[float]:
    try:
        with open(path) as f:
            for line in f:
                m = re.match(r'^\s*GRUB_TIMEOUT\s*=\s*"?(\d+(?:\.\d+)?)"?\s*$', line)
                if m:
                    return float(m.group(1))
    except OSError:
        pass
    return None


def boot_images(boot_dir="/boot") -> List[dict]:
    """Kernels and initramfs images the boot loader reads, with their sizes
    (stat works even when the file itself is readable only by root)."""
    out = []
    try:
        names = sorted(os.listdir(boot_dir))
    except OSError:
        return out
    for n in names:
        if n.startswith(("vmlinuz", "initramfs", "intel-ucode", "amd-ucode")):
            try:
                out.append({"file": os.path.join(boot_dir, n), "mib": round(os.stat(os.path.join(boot_dir, n)).st_size / 1048576, 1)})
            except OSError:
                pass
    return out


def explain(last: Boot, menu: Optional[float], images: List[dict]) -> List[str]:
    """Plain sentences about the boot loader phase (likely causes, not verdicts)."""
    loader = last.seconds.get("loader")
    if loader is None:
        return []
    notes = []
    extra = loader - (menu or 0)
    if menu is not None:
        notes.append(f"The boot loader phase took {loader:.1f} s, of which {menu:g} s is the menu countdown.")
    if extra > 5:
        biggest = max((i for i in images if "initramfs" in i["file"]), key=lambda i: i["mib"], default=None)
        notes.append(f"{extra:.1f} s more than the countdown. Either the menu waited for a key press "
                     "(any key stops the countdown), or reading the kernel and initramfs was slow"
                     + (f" ({os.path.basename(biggest['file'])} is {biggest['mib']:g} MiB)" if biggest else "")
                     + ". Compare with other boots where nothing was pressed.")
    return notes
