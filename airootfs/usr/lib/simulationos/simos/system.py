"""What the machine is doing: CPU, memory, pressure, disks, power,
temperature, GPUs, network traffic and processes.

Reads the kernel's own interfaces (/proc, /sys, /proc/pressure). Never
changes anything, and never wakes hardware to measure it: a GPU that is
runtime-suspended is reported as asleep, not queried.

Every reader takes `root` (default "/") so tests can point it at a recorded
tree. Rates (CPU %, traffic) need two readings: use a Sampler.
"""
import os
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional


def _read(root, path, default=""):
    try:
        with open(os.path.join(root, path.lstrip("/"))) as f:
            return f.read()
    except OSError:
        return default


def _int(text, default=0):
    try:
        return int(str(text).strip())
    except ValueError:
        return default


# ── pressure (PSI) ──────────────────────────────────────────────────────────
@dataclass
class Pressure:
    """Share of the last 10/60/300 s in which at least one task ("some") or
    every task ("full") waited for this resource, in percent."""
    resource: str
    some10: float = 0.0
    some60: float = 0.0
    some300: float = 0.0
    full10: float = 0.0
    full60: float = 0.0
    full300: float = 0.0
    available: bool = True


def pressure(resource, root="/") -> Pressure:
    text = _read(root, f"/proc/pressure/{resource}")
    p = Pressure(resource, available=bool(text))
    for line in text.splitlines():
        kind, *pairs = line.split()
        values = dict(pair.split("=", 1) for pair in pairs)
        for window in ("10", "60", "300"):
            setattr(p, f"{kind}{window}", float(values.get(f"avg{window}", 0)))
    return p


# ── memory ──────────────────────────────────────────────────────────────────
@dataclass
class Memory:
    total: int            # bytes
    available: int        # what can be given to apps without swapping
    used: int             # total - available: what apps really hold
    cached: int           # file cache, given back when needed
    swap_total: int
    swap_used: int
    zram: bool            # swap is compressed memory, not disk
    pressure: Pressure

    @property
    def used_percent(self):
        return 100.0 * self.used / self.total if self.total else 0.0


def memory(root="/") -> Memory:
    info = {}
    for line in _read(root, "/proc/meminfo").splitlines():
        key, _, rest = line.partition(":")
        info[key] = _int(rest.split()[0]) * 1024 if rest.split() else 0
    total = info.get("MemTotal", 0)
    avail = info.get("MemAvailable", info.get("MemFree", 0))
    swaps = _read(root, "/proc/swaps").splitlines()[1:]
    return Memory(
        total=total, available=avail, used=max(0, total - avail),
        cached=info.get("Cached", 0) + info.get("SReclaimable", 0),
        swap_total=info.get("SwapTotal", 0),
        swap_used=max(0, info.get("SwapTotal", 0) - info.get("SwapFree", 0)),
        zram=bool(swaps) and all(s.split()[0].startswith("/dev/zram") for s in swaps),
        pressure=pressure("memory", root))


# ── CPU ─────────────────────────────────────────────────────────────────────
@dataclass
class Cpu:
    model: str
    cores: int
    percent: float                  # all cores, 0-100
    per_core: List[float]
    frequency_mhz: float            # average current frequency
    load: List[float]               # 1, 5, 15 min load average
    pressure: Pressure


def cpu_model(root="/"):
    for line in _read(root, "/proc/cpuinfo").splitlines():
        if line.startswith("model name"):
            return " ".join(line.split(":", 1)[1].split())
    return os.uname().machine


def _cpu_times(root):
    """{"cpu": (busy, total), "cpu0": ...} jiffies since boot."""
    out = {}
    for line in _read(root, "/proc/stat").splitlines():
        if not line.startswith("cpu"):
            break
        name, *vals = line.split()
        v = [int(x) for x in vals[:8]]
        idle = v[3] + (v[4] if len(v) > 4 else 0)          # idle + iowait
        out[name] = (sum(v) - idle, sum(v))
    return out


def _frequency(root):
    freqs = []
    base = os.path.join(root, "sys/devices/system/cpu")
    try:
        names = os.listdir(base)
    except OSError:
        names = []
    for name in names:
        if name.startswith("cpu") and name[3:].isdigit():
            f = _int(_read(root, f"/sys/devices/system/cpu/{name}/cpufreq/scaling_cur_freq"), 0)
            if f:
                freqs.append(f / 1000.0)
    return sum(freqs) / len(freqs) if freqs else 0.0


# ── temperature ─────────────────────────────────────────────────────────────
@dataclass
class Temperature:
    label: str
    celsius: float
    high: Optional[float] = None       # the chip's own "high" threshold
    critical: Optional[float] = None


def temperatures(root="/") -> List[Temperature]:
    """The CPU package first (coretemp / k10temp / zenpower), then others."""
    out = []
    base = os.path.join(root, "sys/class/hwmon")
    try:
        mons = sorted(os.listdir(base))
    except OSError:
        return out
    for mon in mons:
        rel = f"/sys/class/hwmon/{mon}"
        chip = _read(root, f"{rel}/name").strip()
        try:
            files = os.listdir(os.path.join(root, rel.lstrip("/")))
        except OSError:
            continue
        for f in sorted(files):
            if not (f.startswith("temp") and f.endswith("_input")):
                continue
            n = f[:-len("_input")]
            milli = _int(_read(root, f"{rel}/{f}"), None)
            if milli is None:
                continue
            label = _read(root, f"{rel}/{n}_label").strip() or chip
            high = _int(_read(root, f"{rel}/{n}_max"), 0) / 1000 or None
            crit = _int(_read(root, f"{rel}/{n}_crit"), 0) / 1000 or None
            t = Temperature(f"{chip}: {label}" if label != chip else chip, milli / 1000.0, high, crit)
            is_cpu = chip in ("coretemp", "k10temp", "zenpower") and (
                label.startswith("Package") or label in ("Tctl", "Tdie") or chip == "zenpower")
            out.insert(0, t) if is_cpu else out.append(t)
    return out


# ── disks ───────────────────────────────────────────────────────────────────
REAL_FS = {"ext4", "ext3", "btrfs", "xfs", "f2fs", "vfat", "exfat", "ntfs3", "ntfs", "bcachefs", "zfs"}


@dataclass
class Disk:
    mount: str
    device: str
    fstype: str
    total: int
    free: int                 # available to you (excludes root's reserve)

    @property
    def used_percent(self):
        return 100.0 * (self.total - self.free) / self.total if self.total else 0.0


def disks(root="/", stat=os.statvfs) -> List[Disk]:
    """Real filesystems, one entry per device (Btrfs subvolumes and bind
    mounts are the same space)."""
    out, seen = [], set()
    for line in _read(root, "/proc/self/mounts").splitlines():
        parts = line.split()
        if len(parts) < 3 or parts[2] not in REAL_FS or parts[0] in seen:
            continue
        mount = parts[1].replace("\\040", " ")
        if mount.startswith(("/boot", "/efi")) and parts[2] == "vfat":
            continue                       # the EFI partition: not your space
        try:
            st = stat(mount)
        except OSError:
            continue
        seen.add(parts[0])
        out.append(Disk(mount, parts[0], parts[2], st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize))
    return out


# ── power ───────────────────────────────────────────────────────────────────
@dataclass
class Battery:
    name: str
    percent: int
    status: str                       # Charging, Discharging, Full, Not charging
    health: Optional[int]             # full charge now vs. design, percent
    watts: Optional[float]            # draw (or charge rate) now
    hours_left: Optional[float]       # to empty or to full, at the current rate


@dataclass
class Power:
    on_ac: Optional[bool]
    batteries: List[Battery]
    profile: Optional[str]            # power-profiles-daemon: power-saver, balanced, performance


def power(root="/", profile=True) -> Power:
    base = os.path.join(root, "sys/class/power_supply")
    try:
        names = sorted(os.listdir(base))
    except OSError:
        names = []
    on_ac, bats = None, []
    for n in names:
        rel = f"/sys/class/power_supply/{n}"
        kind = _read(root, f"{rel}/type").strip()
        if kind == "Mains":
            on_ac = bool(on_ac) or _read(root, f"{rel}/online").strip() == "1"
        elif kind == "Battery" and _read(root, f"{rel}/present", "1").strip() != "0":
            g = lambda k: _int(_read(root, f"{rel}/{k}"), 0)            # noqa: E731
            # energy_* (µWh, power_now µW) or charge_* (µAh, current_now µA)
            if g("energy_full"):
                now, full, design, rate = g("energy_now"), g("energy_full"), g("energy_full_design"), g("power_now")
                watts = rate / 1e6 if rate else None
            else:
                now, full, design, rate = g("charge_now"), g("charge_full"), g("charge_full_design"), g("current_now")
                volts = g("voltage_now") / 1e6
                watts = rate * volts / 1e6 if rate and volts else None
            status = _read(root, f"{rel}/status").strip() or "Unknown"
            left = None
            if rate:
                if status == "Discharging":
                    left = now / rate
                elif status == "Charging" and full > now:
                    left = (full - now) / rate
            bats.append(Battery(n, g("capacity") or (round(100 * now / full) if full else 0), status,
                                round(100 * full / design) if design and full else None,
                                round(watts, 1) if watts else None,
                                round(left, 2) if left is not None else None))
    prof = None
    if profile and root == "/" and shutil.which("powerprofilesctl"):
        try:
            prof = subprocess.run(["powerprofilesctl", "get"], capture_output=True, text=True,
                                  timeout=2).stdout.strip() or None
        except (OSError, subprocess.TimeoutExpired):
            prof = None
    return Power(on_ac, bats, prof)


# ── GPUs ────────────────────────────────────────────────────────────────────
VENDORS = {"0x8086": "Intel", "0x10de": "NVIDIA", "0x1002": "AMD"}


@dataclass
class Gpu:
    card: str
    vendor: str
    driver: str
    awake: bool                         # PCI runtime status "active"
    percent: Optional[float] = None     # busy, only when it can be read without waking it
    memory_used: Optional[int] = None
    memory_total: Optional[int] = None
    celsius: Optional[float] = None


def gpus(root="/", query_nvidia=True) -> List[Gpu]:
    out = []
    base = os.path.join(root, "sys/class/drm")
    try:
        cards = sorted(c for c in os.listdir(base) if c.startswith("card") and c[4:].isdigit())
    except OSError:
        cards = []
    for c in cards:
        dev = f"/sys/class/drm/{c}/device"
        vendor = VENDORS.get(_read(root, f"{dev}/vendor").strip(), _read(root, f"{dev}/vendor").strip())
        try:
            driver = os.path.basename(os.readlink(os.path.join(root, dev.lstrip("/"), "driver")))
        except OSError:
            driver = ""
        status = _read(root, f"{dev}/power/runtime_status").strip()
        g = Gpu(c, vendor, driver, awake=status in ("active", ""))
        busy = _read(root, f"{dev}/gpu_busy_percent").strip()          # amdgpu
        if busy:
            g.percent = float(_int(busy))
        if driver == "amdgpu":
            g.memory_used = _int(_read(root, f"{dev}/mem_info_vram_used"), 0) or None
            g.memory_total = _int(_read(root, f"{dev}/mem_info_vram_total"), 0) or None
        out.append(g)
    nv = [g for g in out if g.driver == "nvidia" and g.awake]
    if nv and query_nvidia and root == "/" and shutil.which("nvidia-smi"):
        # Only asked when already awake: nvidia-smi wakes a sleeping GPU.
        try:
            line = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
                                   "--format=csv,noheader,nounits"], capture_output=True, text=True,
                                  timeout=3).stdout.splitlines()[0]
            u, mu, mt, t = (float(x) for x in line.split(","))
            nv[0].percent, nv[0].memory_used, nv[0].memory_total, nv[0].celsius = \
                u, int(mu * 1048576), int(mt * 1048576), t
        except (OSError, subprocess.TimeoutExpired, IndexError, ValueError):
            pass
    return out


# ── network traffic ─────────────────────────────────────────────────────────
def _net_bytes(root):
    out = {}
    for line in _read(root, "/proc/net/dev").splitlines()[2:]:
        name, _, rest = line.partition(":")
        name = name.strip()
        v = rest.split()
        if name and name != "lo" and len(v) >= 9:
            out[name] = (int(v[0]), int(v[8]))
    return out


# ── processes ───────────────────────────────────────────────────────────────
@dataclass
class Proc:
    pid: int
    ppid: int
    name: str
    uid: int
    ticks: int              # CPU time used, in clock ticks
    memory: int             # private memory (RssAnon + RssShmem), bytes
    cmdline: List[str]


def _procs(root, only_uid=None):
    """Processes; with only_uid, other users' (and the kernel's) are skipped
    before any of their files is opened - most of the cost on a busy system."""
    out = {}
    base = os.path.join(root, "proc")
    for d in os.listdir(base):
        if not d.isdigit():
            continue
        if only_uid is not None and root == "/":
            try:
                if os.stat(os.path.join(base, d)).st_uid != only_uid:
                    continue
            except OSError:
                continue
        stat = _read(root, f"/proc/{d}/stat")
        if not stat:
            continue
        name = stat[stat.find("(") + 1:stat.rfind(")")]
        f = stat[stat.rfind(")") + 2:].split()
        status = _read(root, f"/proc/{d}/status")
        mem, uid = 0, -1
        for line in status.splitlines():
            if line.startswith(("RssAnon:", "RssShmem:")):
                mem += _int(line.split()[1]) * 1024
            elif line.startswith("Uid:"):
                uid = _int(line.split()[1])
        cmd = [a for a in _read(root, f"/proc/{d}/cmdline").split("\0") if a]
        out[int(d)] = Proc(int(d), int(f[1]), name, uid, int(f[11]) + int(f[12]), mem, cmd)
    return out


@dataclass
class App:
    """A program as the user thinks of it: the process they started and
    everything it started (a browser's tabs, a terminal's shell)."""
    name: str
    pid: int                      # the leader: end this to end the app
    pids: List[int]
    memory: int
    percent: float = 0.0          # of all cores
    command: str = ""
    kind: str = "app"             # "app" (yours to end), "desktop" or "service" (never offered for ending)


# The processes apps hang from: everything under one of these is grouped by
# its child directly below it.
SESSION_ROOTS = {"Hyprland", "systemd", "sddm-helper", "uwsm", "simos-session", "init", "sh"}
# Leaders that are the desktop itself, not an app you opened: the compositor
# chain and the parts simos-session starts. Grouped as one entry.
DESKTOP = {"start-hyprland", "Hyprland", "sddm-helper", "uwsm", "waybar", "swaybg", "swaync", "hypridle",
           "hyprsunset", "hyprlock", "copyq", "blueman-applet", "hyprpolkitagent", "simos-session", "Xwayland"}
DESKTOP_NAME = "SimulationOS desktop"
SERVICES_NAME = "Background services"     # your systemd units: sound, portals, D-Bus...


def apps(procs: Dict[int, Proc], uid=None, cpu_delta: Dict[int, float] = None) -> List[App]:
    uid = os.getuid() if uid is None else uid
    mine = {p.pid: p for p in procs.values() if p.uid == uid}

    def leader(p):
        seen = set()
        while p.ppid in mine and mine[p.ppid].name not in SESSION_ROOTS and p.ppid not in seen:
            seen.add(p.pid)
            p = mine[p.ppid]
        return p

    def classify(lead):
        """(group key, name, kind) for a leader process."""
        name = os.path.basename(lead.cmdline[0]) if lead.cmdline else lead.name
        if name in ("python3", "python", "bash", "sh") and len(lead.cmdline) > 1:
            name = os.path.basename(lead.cmdline[1])
        if lead.name in DESKTOP or name in DESKTOP or name.startswith("simos-"):
            return "desktop", DESKTOP_NAME, "desktop"
        parent = procs.get(lead.ppid)
        if lead.name == "systemd" or (parent is not None and parent.name == "systemd"):
            return "service", SERVICES_NAME, "service"      # the user manager and its units
        return lead.pid, name or lead.name, "app"

    groups: Dict[object, App] = {}
    for p in mine.values():
        lead = leader(p)
        key, name, kind = classify(lead)
        a = groups.get(key)
        if a is None:
            a = groups[key] = App(name, lead.pid, [], 0, command=" ".join(lead.cmdline)[:300], kind=kind)
        a.pids.append(p.pid)
        a.memory += p.memory
        if cpu_delta:
            a.percent += cpu_delta.get(p.pid, 0.0)
    return sorted(groups.values(), key=lambda a: (-a.percent, -a.memory))


# ── sampling (rates need two readings) ──────────────────────────────────────
@dataclass
class Snapshot:
    time: float
    cpu: Cpu
    memory: Memory
    io_pressure: Pressure
    temperatures: List[Temperature]
    disks: List[Disk]
    power: Power
    gpus: List[Gpu]
    network: Dict[str, Dict[str, float]]     # iface -> {"rx": B/s, "tx": B/s}
    apps: List[App] = field(default_factory=list)
    uptime: float = 0.0

    def to_dict(self):
        d = asdict(self)
        d["memory"]["used_percent"] = round(self.memory.used_percent, 1)
        for i, disk in enumerate(self.disks):
            d["disks"][i]["used_percent"] = round(disk.used_percent, 1)
        return d


class Sampler:
    """Keeps the previous counters, so each sample() gives rates since the
    last one. The first sample() waits `warmup` seconds to have a baseline."""

    def __init__(self, root="/", with_apps=True, query_nvidia=True):
        self.root, self.with_apps, self.query_nvidia = root, with_apps, query_nvidia
        self.prev = None
        self.ticks_per_s = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
        self.cores = os.cpu_count() or 1
        self.model = cpu_model(root)

    def _counters(self):
        return (time.monotonic(), _cpu_times(self.root), _net_bytes(self.root),
                _procs(self.root, only_uid=os.getuid()) if self.with_apps else {})

    def sample(self, warmup=0.25, slow=True) -> Snapshot:
        """`slow=False` skips what changes rarely or costs a subprocess
        (disks, power profile, GPU query) - for frequent refreshes."""
        if self.prev is None:
            self.prev = self._counters()
            time.sleep(warmup)
        now = self._counters()
        t0, cpu0, net0, procs0 = self.prev
        t1, cpu1, net1, procs1 = now
        dt = max(1e-3, t1 - t0)
        self.prev = now

        def pct(name):
            if name not in cpu0 or name not in cpu1:
                return 0.0
            busy = cpu1[name][0] - cpu0[name][0]
            total = cpu1[name][1] - cpu0[name][1]
            return round(100.0 * busy / total, 1) if total > 0 else 0.0

        per_core = [pct(n) for n in sorted((n for n in cpu1 if n != "cpu"), key=lambda n: int(n[3:]))]
        load = [float(x) for x in _read(self.root, "/proc/loadavg", "0 0 0").split()[:3]]
        cpu = Cpu(self.model, len(per_core) or self.cores, pct("cpu"), per_core, round(_frequency(self.root)),
                  load, pressure("cpu", self.root))
        net = {}
        for iface, (rx, tx) in net1.items():
            if iface in net0:
                net[iface] = {"rx": max(0, rx - net0[iface][0]) / dt, "tx": max(0, tx - net0[iface][1]) / dt}
        app_list = []
        if self.with_apps:
            scale = 100.0 / (dt * self.ticks_per_s * self.cores)
            delta = {pid: max(0, p.ticks - procs0[pid].ticks) * scale
                     for pid, p in procs1.items() if pid in procs0}
            app_list = apps(procs1, cpu_delta=delta)
            for a in app_list:
                a.percent = round(a.percent, 1)
        uptime = float(_read(self.root, "/proc/uptime", "0 0").split()[0])
        return Snapshot(time=time.time(), cpu=cpu, memory=memory(self.root),
                        io_pressure=pressure("io", self.root), temperatures=temperatures(self.root),
                        disks=disks(self.root) if slow else [], power=power(self.root, profile=slow),
                        gpus=gpus(self.root, query_nvidia=slow and self.query_nvidia), network=net,
                        apps=app_list, uptime=uptime)
