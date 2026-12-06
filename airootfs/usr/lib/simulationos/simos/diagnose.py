"""Deterministic health checks: each turns evidence into a finding.

A finding says what was observed, the evidence it rests on, how sure we are,
what to do and what doing it changes, and whether it needs an administrator.
No guessing presented as fact: a cause is only "verified" when the evidence
shows it directly; otherwise it is "likely" or the finding stays an
observation.

Thresholds are named constants below, so they can be read and argued about.
"""
import json
import os
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from typing import List, Optional

from . import admin, config
from .system import Snapshot

# Confidence
OBSERVED = "observed"      # a fact about the machine, no cause claimed
LIKELY = "likely"          # a probable cause, from indirect evidence
VERIFIED = "verified"      # the evidence shows the cause directly

# Severity
INFO, WARNING, PROBLEM = "info", "warning", "problem"

# Thresholds (PSI is the share of time tasks waited, in percent)
MEMORY_SOME_WARN = 10.0    # avg60: apps often wait for memory
MEMORY_FULL_PROBLEM = 5.0  # avg10: everything stalls on memory (thrashing)
CPU_SOME_WARN = 60.0       # avg60: runnable tasks waited most of the time
IO_FULL_WARN = 20.0        # avg60: everything waited for the disk
DISK_FREE_WARN = 0.10      # under 10 % free
DISK_FREE_PROBLEM = 0.03   # under 3 % free, or under 2 GiB
DISK_MIN_BYTES = 2 * 1024 ** 3
BATTERY_HEALTH_WARN = 60   # % of design capacity
HOT_MARGIN = 5.0           # °C below the chip's own "high" mark


@dataclass
class Action:
    label: str                          # "Close Firefox", "Open the disk usage view"
    command: List[str]                  # argv, never a shell string
    changes: str = ""                   # what doing it changes
    needs_admin: bool = False


@dataclass
class Finding:
    id: str                             # stable, for tests and suppressing
    severity: str
    title: str                          # one plain sentence
    detail: str                         # why it matters
    confidence: str
    evidence: List[str] = field(default_factory=list)   # "what we read: value"
    cause: Optional[str] = None
    actions: List[Action] = field(default_factory=list)


def _gib(n):
    return f"{n / 1024 ** 3:.1f} GiB"


def check_memory(s: Snapshot) -> List[Finding]:
    p, m = s.memory.pressure, s.memory
    if not p.available:
        return []
    ev = [f"/proc/pressure/memory: some avg60={p.some60:.1f}% full avg10={p.full10:.1f}%",
          f"available {_gib(m.available)} of {_gib(m.total)}, swap used {_gib(m.swap_used)}"]
    top = max(s.apps, key=lambda a: a.memory, default=None)
    cause, actions = None, []
    endable = top is not None and top.kind == "app"
    if top:
        ev.append(f"largest app: {top.name} (pid {top.pid}) {_gib(top.memory)}")
        cause = f"{top.name} holds the most memory ({_gib(top.memory)})"
        if endable:
            actions.append(Action(f"Close {top.name}", ["simos-center", "--end", str(top.pid)],
                                  f"asks {top.name} to quit; unsaved work in it may be lost"))
    if p.full10 >= MEMORY_FULL_PROBLEM:
        return [Finding("memory-thrashing", PROBLEM, "The computer is out of memory and has slowed down",
                        "Every program is waiting while memory is shuffled to swap.", LIKELY if top else OBSERVED,
                        ev, cause, actions)]
    if p.some60 >= MEMORY_SOME_WARN:
        return [Finding("memory-pressure", WARNING, "Memory is getting tight",
                        "Apps sometimes wait for memory; opening more will slow things down.",
                        LIKELY if top else OBSERVED, ev, cause, actions)]
    return []


def check_cpu(s: Snapshot) -> List[Finding]:
    p = s.cpu.pressure
    if not p.available or p.some60 < CPU_SOME_WARN:
        return []
    top = max(s.apps, key=lambda a: a.percent, default=None)
    ev = [f"/proc/pressure/cpu: some avg60={p.some60:.1f}%", f"CPU busy {s.cpu.percent:.0f}% now",
          f"load average {s.cpu.load[0]:.2f} on {s.cpu.cores} cores"]
    cause = None
    if top and top.percent >= 25:
        ev.append(f"busiest app: {top.name} (pid {top.pid}) {top.percent:.0f}% of all cores")
        cause = f"{top.name} is using {top.percent:.0f}% of the processor"
    return [Finding("cpu-busy", WARNING, "The processor has been overloaded for the last minute",
                    "Programs queue for the processor, so everything responds late.",
                    LIKELY if cause else OBSERVED, ev, cause)]


def check_io(s: Snapshot) -> List[Finding]:
    p = s.io_pressure
    if not p.available or p.full60 < IO_FULL_WARN:
        return []
    return [Finding("io-stall", WARNING, "The disk is slowing everything down",
                    "Programs keep waiting for the disk to read or write.", OBSERVED,
                    [f"/proc/pressure/io: full avg60={p.full60:.1f}%"])]


def check_disks(s: Snapshot) -> List[Finding]:
    out = []
    for d in s.disks:
        if not d.total:
            continue
        frac = d.free / d.total
        ev = [f"{d.mount} ({d.fstype} on {d.device}): {_gib(d.free)} free of {_gib(d.total)}"]
        if frac < DISK_FREE_PROBLEM or d.free < DISK_MIN_BYTES:
            sev, title = PROBLEM, f"{d.mount} is almost full"
        elif frac < DISK_FREE_WARN:
            sev, title = WARNING, f"{d.mount} is getting full"
        else:
            continue
        actions = [Action("See what uses the space", ["kitty", "--hold", "-e", "dust", "-x", d.mount],
                          "only shows sizes; you choose what to delete")]
        if d.mount == "/":
            actions.append(Action("Clear old package downloads", admin.command("clean-package-cache", "1"),
                                  "keeps one previous version of each package (enough for one undo)",
                                  needs_admin=True))
        out.append(Finding(f"disk-full:{d.mount}", sev, title,
                           "When a disk fills up, apps fail to save and updates can break halfway.",
                           OBSERVED, ev, actions=actions))
    return out


def check_temperature(s: Snapshot) -> List[Finding]:
    if not s.temperatures:
        return []
    t = s.temperatures[0]
    mark = t.high or (t.critical - 10 if t.critical else None)
    if not mark or t.celsius < mark - HOT_MARGIN:
        return []
    return [Finding("cpu-hot", WARNING, f"The processor is hot ({t.celsius:.0f} °C)",
                    "Hot processors slow themselves down; sustained heat shortens a laptop's life.", OBSERVED,
                    [f"{t.label}: {t.celsius:.0f} °C (high {t.high or '-'} °C, critical {t.critical or '-'} °C)"])]


def check_battery(s: Snapshot) -> List[Finding]:
    out = []
    for b in s.power.batteries:
        if b.health is not None and b.health < BATTERY_HEALTH_WARN:
            out.append(Finding(f"battery-worn:{b.name}", INFO, f"The battery holds {b.health}% of its original charge",
                               "It runs out sooner than it did when new. This is wear, not a fault.", VERIFIED,
                               [f"{b.name}: full charge now / design = {b.health}%"]))
    return out


def failed_units(run=subprocess.run) -> List[Finding]:
    """Failed systemd units, system and yours."""
    out = []
    if not shutil.which("systemctl"):
        return out
    for scope in ([], ["--user"]):
        try:
            r = run(["systemctl", *scope, "--failed", "--output=json", "--no-pager"],
                    capture_output=True, text=True, timeout=5)
            units = json.loads(r.stdout or "[]")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            continue
        for u in units:
            name = u.get("unit", "?")
            out.append(Finding(f"unit-failed:{name}", WARNING, f"A {'background service of yours' if scope else 'system service'} failed: {name}",
                               u.get("description", ""), VERIFIED,
                               [f"systemctl {' '.join(scope)} --failed: {name} ({u.get('active', '')}/{u.get('sub', '')})".replace("  ", " ")],
                               actions=[Action("Show its log", ["kitty", "--hold", "-e", "journalctl", *scope, "-b", "-u", name,
                                                                "-n", "50", "--no-pager"], "only shows the log"),
                                        Action("Restart it",
                                               ["systemctl", "--user", "restart", name] if scope else
                                               admin.command("restart-unit", name),
                                               "starts the service again", needs_admin=not scope)]))
    return out


CHECKS = (check_memory, check_cpu, check_io, check_disks, check_temperature, check_battery)
ORDER = {PROBLEM: 0, WARNING: 1, INFO: 2}


# ── crashes, boot errors, GPU driver ─────────────────────────────────────────
CRASH_DAYS = 3
CRASH_REPEAT_WARN = 3          # the same program this many times in CRASH_DAYS: warning
CRASH_RECENT_HOURS = 24        # ...but only if it still crashed this recently


def _signal_name(n):
    import signal as _s
    try:
        return _s.Signals(int(n)).name
    except (ValueError, TypeError):
        return f"signal {n}"


def running_since(exe, proc="/proc"):
    """Epoch seconds the oldest running process of `exe` started, or None.
    Only processes whose executable we may read (our own) are seen."""
    try:
        with open(os.path.join(proc, "stat")) as f:
            btime = next(int(ln.split()[1]) for ln in f if ln.startswith("btime "))
        hz = os.sysconf("SC_CLK_TCK")
        pids = [p for p in os.listdir(proc) if p.isdigit()]
    except (OSError, StopIteration, ValueError):
        return None
    starts = []
    for pid in pids:
        try:
            if os.readlink(os.path.join(proc, pid, "exe")) != exe:
                continue
            with open(os.path.join(proc, pid, "stat")) as f:
                # Field 22 is the start time in clock ticks; the name (field 2) may hold spaces.
                starts.append(btime + int(f.read().rsplit(")", 1)[1].split()[19]) / hz)
        except (OSError, IndexError, ValueError):
            continue
    return min(starts) if starts else None


def check_crashes(run=subprocess.run, now=None, since=running_since) -> List[Finding]:
    """Programs that crashed recently (systemd-coredump's records)."""
    import time as _t
    try:
        r = run(["coredumpctl", "list", "--json=short", f"--since=-{CRASH_DAYS}d", "--no-pager"],
                capture_output=True, text=True, timeout=10)
        dumps = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    if not dumps:
        return []
    by_exe = {}
    for d in dumps:
        by_exe.setdefault(d.get("exe", "?"), []).append(d)
    ranked = sorted(by_exe.items(), key=lambda kv: (-len(kv[1]), -max(x.get("time", 0) for x in kv[1])))
    evidence = []
    for exe, ds in ranked[:6]:
        last = max(ds, key=lambda x: x.get("time", 0))
        when = _t.strftime("%a %H:%M", _t.localtime(last.get("time", 0) / 1e6))
        evidence.append(f"{exe}: {len(ds)} time{'s' if len(ds) > 1 else ''}, last {when} "
                        f"({_signal_name(last.get('sig'))}, pid {last.get('pid')})")
    top_exe, top = ranked[0]
    name = os.path.basename(top_exe)
    last = max(top, key=lambda x: x.get("time", 0))
    # A program fixed by an update stops crashing, but its old crashes stay
    # on record for days: warn only while it still crashes.
    now = _t.time() if now is None else now
    hours = (now - last.get("time", 0) / 1e6) / 3600
    # Started after its last crash and still running: it has stopped crashing.
    started = since(top_exe)
    stable = started is not None and started > last.get("time", 0) / 1e6
    repeated = len(top) >= CRASH_REPEAT_WARN and hours < CRASH_RECENT_HOURS and not stable
    if repeated:
        title = f"{name} keeps crashing ({len(top)} times in {CRASH_DAYS} days)"
    elif len(top) >= CRASH_REPEAT_WARN and stable:
        title = (f"{name} crashed {len(top)} times in {CRASH_DAYS} days; it has run "
                 f"without crashing for {int((now - started) / 3600)} hours since")
    elif len(top) >= CRASH_REPEAT_WARN:
        title = (f"{name} crashed {len(top)} times in {CRASH_DAYS} days, "
                 f"but not in the last {int(hours)} hours")
    else:
        title = f"{len(dumps)} program crash{'es' if len(dumps) > 1 else ''} in the last {CRASH_DAYS} days"
    return [Finding("crashes", WARNING if repeated else INFO, title,
                    "Each crash was recorded by systemd-coredump; the report shows where it happened.",
                    VERIFIED, evidence,
                    actions=[Action(f"Show the last {name} crash",
                                    ["kitty", "--hold", "-e", "coredumpctl", "info", str(last.get("pid"))],
                                    "only shows the report")])]


AUTH_FACILITIES = {"4", "10"}  # auth, authpriv: a mistyped password is not a system fault


def check_boot_errors(run=subprocess.run) -> List[Finding]:
    """Critical messages (priority 0-2) this boot. Lower priorities ("err")
    are too often harmless to report; `journalctl -b -p err` shows them."""
    try:
        r = run(["journalctl", "-b", "-p", "0..2", "-o", "json", "--no-pager", "-q"],
                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return []
    found = []
    for line in (r.stdout or "").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if str(e.get("SYSLOG_FACILITY", "")) in AUTH_FACILITIES:
            continue
        who = e.get("SYSLOG_IDENTIFIER") or e.get("_COMM") or "kernel"
        if who == "systemd-coredump":       # a crash: check_crashes reports those, once
            continue
        msg = e.get("MESSAGE")
        if not isinstance(msg, str):
            continue
        found.append(f"{who}: {msg.splitlines()[0][:200] if msg.strip() else msg}")
    if not found:
        return []
    return [Finding("boot-critical", WARNING,
                    f"{len(found)} critical message{'s' if len(found) > 1 else ''} since this boot",
                    "Something reported a critical error; the log shows the context.", OBSERVED, found[:6],
                    actions=[Action("Show them in the log", ["kitty", "--hold", "-e", "journalctl", "-b", "-p", "0..2",
                                                            "--no-pager"], "only shows the log")])]


def check_gpu_driver(root="/") -> List[Finding]:
    """A display controller (PCI class 0x03) with no driver bound: it cannot
    be used, and on a laptop it may not power down either."""
    base = os.path.join(root, "sys", "bus", "pci", "devices")
    out = []
    try:
        devs = sorted(os.listdir(base))
    except OSError:
        return out
    vendors = {"0x10de": "NVIDIA", "0x8086": "Intel", "0x1002": "AMD"}
    for dev in devs:
        path = os.path.join(base, dev)
        try:
            with open(os.path.join(path, "class")) as f:
                cls = f.read().strip()
            with open(os.path.join(path, "vendor")) as f:
                vendor = f.read().strip()
        except OSError:
            continue
        if not cls.startswith("0x03") or os.path.lexists(os.path.join(path, "driver")):   # the link = bound
            continue
        # Only real GPUs: virtual machines' basic display devices (QEMU,
        # VirtualBox, cloud VMs) normally run without a PCI driver.
        name = vendors.get(vendor)
        if not name:
            continue
        actions = []
        if vendor == "0x10de":
            actions.append(Action("Set up the NVIDIA driver", ["simos-welcome"],
                                  "opens Welcome, which installs it after asking"))
        out.append(Finding(f"gpu-no-driver:{dev}", WARNING, f"The {name} graphics card has no driver",
                           "It cannot be used, and on a laptop it may stay powered and drain the battery.",
                           VERIFIED, [f"PCI {dev} (class {cls}, vendor {vendor}): no driver bound"], actions=actions))
    return out


def slow_findings(run=subprocess.run) -> List[Finding]:
    """Checks that run commands: failed units, crashes, critical boot messages.
    The Command Center runs these every UNITS_EVERY refreshes, not every one."""
    return failed_units(run) + check_crashes(run) + check_boot_errors(run)


def check_config(user_path=None, system_path=config.SYSTEM_CONF) -> List[Finding]:
    """Invalid lines in your simos.conf: commands use the default instead,
    so nothing breaks, but the setting you wrote has no effect."""
    _, problems = config.effective(system_path, user_path)
    if not problems:
        return []
    path = problems[0].file
    n = len(problems)
    return [Finding("config-invalid", WARNING,
                    "A setting you changed has no effect" if n == 1 else f"{n} settings you changed have no effect",
                    "They are not valid, so the default is used instead.", VERIFIED,
                    [f"{os.path.basename(p.file)} line {p.line}: {p.key}={p.value} - {p.message}" for p in problems],
                    actions=[Action("Edit the file", ["kitty", "--class", "simos-edit", "-e", "nano", path],
                                    "opens it in a text editor")])]


def check_network(rep) -> List[Finding]:
    """The first broken step of the network chain (simos.network.radar), with
    the fix that matches it."""
    if rep is None or rep.broken is None:
        return []
    step = next((x for x in rep.steps if x.name == rep.broken), None)
    if step is None:                                   # the check itself failed
        return [Finding("network-unchecked", WARNING, rep.summary, "", OBSERVED, [])]
    connected = [d for d in rep.devices if d.state.startswith("connected")]
    actions = []
    if rep.broken == "link":
        if "Wi-Fi is turned off" in step.sentence:
            actions.append(Action("Turn Wi-Fi on", ["nmcli", "radio", "wifi", "on"], "turns the Wi-Fi radio on"))
        actions.append(Action("Choose a network", ["simos-wifi"], "shows the networks in range"))
    elif rep.broken == "address" and connected:
        actions.append(Action("Reconnect", ["nmcli", "device", "connect", connected[0].name],
                              f"asks {connected[0].connection or connected[0].name} for an address again"))
    elif rep.broken == "portal" and rep.portal_url:
        actions.append(Action("Open the sign-in page", ["xdg-open", rep.portal_url],
                              "opens the page the network redirects to"))
    elif rep.broken == "internet":
        actions.append(Action("Check again", ["nmcli", "networking", "connectivity", "check"],
                              "asks NetworkManager to test the connection now"))
    if rep.broken in ("address", "gateway", "dns"):
        actions.append(Action("Network settings", ["nm-connection-editor"], "only opens the settings"))
    detail = {"link": "Nothing else can work until a network is connected.",
              "address": "Without an address the computer cannot talk to the router.",
              "gateway": "The computer has an address but no route to the internet.",
              "dns": "The internet may be reachable, but names like archlinux.org cannot be looked up, "
                     "so websites and updates fail.",
              "internet": "The network itself works, but nothing beyond it is reachable.",
              "portal": "Until you sign in (hotel, airport, café Wi-Fi), the internet is blocked."}[rep.broken]
    confidence = OBSERVED if rep.broken == "internet" else VERIFIED
    return [Finding(f"network-{rep.broken}", PROBLEM, step.sentence, detail, confidence, step.evidence,
                    actions=actions)]


def findings(s: Snapshot, units=True, net=None) -> List[Finding]:
    """net: a simos.network.radar() report, when the caller ran one (it costs
    a ping and a lookup, so it is not done on every refresh)."""
    out = [f for check in CHECKS for f in check(s)] + check_config() + check_network(net) + check_gpu_driver()
    if units:
        out += slow_findings()
    return sorted(out, key=lambda f: ORDER.get(f.severity, 9))


def verdict(found: List[Finding]):
    """(level, sentence) for the top of the command center."""
    if any(f.severity == PROBLEM for f in found):
        return PROBLEM, next(f.title for f in found if f.severity == PROBLEM)
    if any(f.severity == WARNING for f in found):
        n = sum(f.severity == WARNING for f in found)
        return WARNING, found[0].title if n == 1 else f"{n} things need attention"
    return "ok", "Everything is running smoothly"


def to_dict(f: Finding):
    return asdict(f)
