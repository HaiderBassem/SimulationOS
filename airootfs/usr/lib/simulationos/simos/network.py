"""Network radar: where does the connection break?

Walks the chain in order and stops at the first broken step:

    link      a network device is connected (Wi-Fi on, cable in)
    address   it got an address (DHCP or static)
    gateway   there is a default route; the router's latency if it answers ping
    dns       names resolve (getent, using the system's resolver)
    internet  NetworkManager's connectivity check reaches the internet
    portal    no captive portal (a sign-in page) is in the way

Everything comes from NetworkManager (nmcli), iproute2 (ip -j) and the
resolver. Traffic generated: one ping to the router, one name lookup and
NetworkManager's own connectivity check (ping.archlinux.org on Arch); no
other host is contacted and nothing is scanned. `neighbours()` lists the
devices this computer has already exchanged packets with (the kernel's
neighbour table): passive, nothing is sent.
"""
import json
import re
import subprocess
from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, List, Optional

RESOLV_CONF = "/etc/resolv.conf"
LOOKUP_NAME = "archlinux.org"          # the same domain NetworkManager's check uses on Arch
STEPS = ("link", "address", "gateway", "dns", "internet", "portal")
REAL_TYPES = {"wifi", "ethernet", "gsm", "cdma", "wwan", "bluetooth", "infiniband"}
VPN_TYPES = {"vpn", "wireguard", "tun"}


@dataclass
class Step:
    name: str
    ok: Optional[bool]               # None: not checked (an earlier step broke) or unknown
    sentence: str
    evidence: List[str] = field(default_factory=list)


@dataclass
class Device:
    name: str
    kind: str
    state: str
    connection: str = ""
    addresses: List[str] = field(default_factory=list)


@dataclass
class Wifi:
    ssid: str
    signal: int                      # %
    band: str                        # "2.4 GHz", "5 GHz", "6 GHz"
    channel: str = ""
    security: str = ""


@dataclass
class Report:
    steps: List[Step]
    broken: Optional[str]            # the first broken step, or None
    summary: str
    devices: List[Device] = field(default_factory=list)
    gateway: str = ""
    gateway_ms: Optional[float] = None
    dns: List[str] = field(default_factory=list)
    wifi: Optional[Wifi] = None
    vpns: List[str] = field(default_factory=list)
    connectivity: str = "unknown"
    portal_url: str = ""

    def to_dict(self):
        return asdict(self)


# ── readers ─────────────────────────────────────────────────────────────────
def terse(line: str) -> List[str]:
    """Split one line of nmcli -t output: ':' separates, '\\:' and '\\\\' are escaped."""
    out, cur, esc = [], [], False
    for ch in line:
        if esc:
            cur.append(ch)
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


def _run(run, cmd, timeout=5):
    try:
        r = run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return None, ""


def devices(run) -> List[Device]:
    rc, out = _run(run, ["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"])
    found = []
    for line in out.splitlines():
        f = terse(line)
        if len(f) >= 4:
            found.append(Device(f[0], f[1], f[2], f[3]))
    _, out = _run(run, ["ip", "-j", "addr", "show", "scope", "global"])
    try:
        # addr_info can hold entries with only lifetimes (no "local"): skip them
        addrs = {i["ifname"]: [f"{a['local']}/{a.get('prefixlen', '')}" for a in i.get("addr_info", []) if a.get("local")]
                 for i in json.loads(out or "[]") if i.get("ifname")}
    except (ValueError, KeyError, TypeError):
        addrs = {}
    for d in found:
        d.addresses = addrs.get(d.name, [])
    return found


def default_gateway(run):
    """(gateway, device) of the default route, IPv4 first, or ("", "")."""
    for fam in ("-4", "-6"):
        _, out = _run(run, ["ip", "-j", fam, "route", "show", "default"])
        try:
            routes = json.loads(out or "[]")
        except ValueError:
            routes = []
        for r in sorted(routes, key=lambda r: r.get("metric", 0)):
            if r.get("gateway"):
                return r["gateway"], r.get("dev", "")
    return "", ""


def dns_servers(path=RESOLV_CONF) -> List[str]:
    try:
        with open(path) as f:
            return [line.split()[1] for line in f if line.startswith("nameserver") and len(line.split()) > 1]
    except OSError:
        return []


def wifi(run) -> Optional[Wifi]:
    # --rescan no: report what is known; never trigger a scan from here
    _, out = _run(run, ["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL,FREQ,SECURITY,CHAN", "device", "wifi", "list",
                        "--rescan", "no"])
    for line in out.splitlines():
        f = terse(line)
        if len(f) >= 6 and f[0] == "yes":
            mhz = int(re.sub(r"\D", "", f[3]) or 0)
            band = "6 GHz" if mhz >= 5925 else "5 GHz" if mhz >= 4900 else "2.4 GHz" if mhz else ""
            return Wifi(f[1], int(f[2] or 0), band, f[5], f[4])
    return None


def vpns(run) -> List[str]:
    _, out = _run(run, ["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active"])
    return [f[0] for f in map(terse, out.splitlines()) if len(f) >= 2 and f[1] in VPN_TYPES]


def wifi_radio(run) -> Optional[bool]:
    rc, out = _run(run, ["nmcli", "-t", "radio", "wifi"])
    return None if rc is None else out.strip() == "enabled"


def connectivity(run, check=False) -> str:
    cmd = ["nmcli", "-t", "networking", "connectivity"] + (["check"] if check else [])
    _, out = _run(run, cmd, timeout=15)
    state = out.strip()
    return state if state in ("none", "portal", "limited", "full", "unknown") else "unknown"


def portal_url(run) -> str:
    """NetworkManager's connectivity-check URL: opening it on a captive network
    shows the sign-in page."""
    _, out = _run(run, ["busctl", "get-property", "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager",
                        "org.freedesktop.NetworkManager", "ConnectivityCheckUri"])
    m = re.match(r'^s "(https?://[^"]+)"', out.strip())
    return m.group(1) if m else ""


def ping_ms(host, run) -> Optional[float]:
    rc, out = _run(run, ["ping", "-c", "1", "-W", "1", "-n", "--", host], timeout=3)
    m = re.search(r"time=([0-9.]+) ms", out)
    return float(m.group(1)) if rc == 0 and m else None


def resolves(name, run, tries=2) -> int:
    """How many lookups it took (1 or 2), or 0 if every one failed. Home
    routers drop a DNS query now and then; one dropped answer is not a
    broken network, so it is asked twice before saying so."""
    for attempt in range(1, tries + 1):
        rc, out = _run(run, ["getent", "ahosts", name], timeout=6)
        if rc == 0 and out.strip():
            return attempt
    return 0


def neighbours(run) -> List[Dict[str, str]]:
    """Devices this computer exchanged packets with recently (passive)."""
    _, out = _run(run, ["ip", "-j", "neigh", "show"])
    try:
        rows = json.loads(out or "[]")
    except ValueError:
        return []
    return [dict(address=r.get("dst", ""), mac=r.get("lladdr", ""), device=r.get("dev", ""),
                 state=",".join(r.get("state", []))) for r in rows
            if r.get("lladdr") and "FAILED" not in r.get("state", []) and r.get("dev", "").split("-")[0] not in ("br", "docker0", "veth")]


# ── the chain ───────────────────────────────────────────────────────────────
def radar(run: Callable = subprocess.run, resolv_conf=RESOLV_CONF, recheck=False) -> Report:
    devs = [d for d in devices(run)]
    real = [d for d in devs if d.kind in REAL_TYPES and d.state != "unmanaged"]
    connected = [d for d in real if d.state.startswith("connected")]
    gw, gw_dev = default_gateway(run)
    rep = Report([], None, "", devices=real, gateway=gw, dns=dns_servers(resolv_conf),
                 wifi=wifi(run), vpns=vpns(run))
    steps = rep.steps

    def stop(step):
        steps.append(step)
        rep.broken = step.name
        rep.summary = step.sentence
        for name in STEPS[len(steps):]:
            steps.append(Step(name, None, "not checked"))
        return rep

    # 1. link
    states = [f"{d.name} ({d.kind}): {d.state}" for d in real]
    if not connected:
        radio = wifi_radio(run)
        if any(d.kind == "wifi" for d in real) and radio is False:
            return stop(Step("link", False, "Wi-Fi is turned off", states + ["nmcli radio wifi: disabled"]))
        if any(d.kind == "ethernet" and d.state == "unavailable" for d in real) and \
                not any(d.kind == "wifi" for d in real):
            return stop(Step("link", False, "The network cable is not plugged in", states))
        return stop(Step("link", False, "Not connected to any network", states or ["no network devices found"]))
    names = ", ".join(f"{d.connection or d.name} ({'Wi-Fi' if d.kind == 'wifi' else d.kind})" for d in connected)
    steps.append(Step("link", True, f"Connected to {names}", states))

    # 2. address
    with_addr = [d for d in connected if d.addresses]
    if not with_addr:
        return stop(Step("address", False, f"Connected to {names}, but it gave this computer no address "
                                            "(DHCP did not answer)", [f"{d.name}: no global address" for d in connected]))
    steps.append(Step("address", True, "Has an address", [f"{d.name}: {', '.join(d.addresses)}" for d in with_addr]))

    # 3. gateway
    if not gw:
        return stop(Step("gateway", False, "There is no way out to the internet (no default gateway)",
                         ["ip route: no default route"]))
    rep.gateway_ms = ping_ms(gw, run)
    ev = [f"default route via {gw} on {gw_dev}"]
    ev.append(f"router answers ping in {rep.gateway_ms:.0f} ms" if rep.gateway_ms is not None
              else "the router does not answer ping (some routers never do)")
    steps.append(Step("gateway", True, f"Router {gw}", ev))

    # 4. dns
    if not rep.dns:
        return stop(Step("dns", False, "No DNS server is set, so names cannot be looked up", [f"{resolv_conf}: no nameserver"]))
    took = resolves(LOOKUP_NAME, run)
    if not took:
        return stop(Step("dns", False, "Names do not resolve: the DNS server does not answer",
                         [f"DNS servers: {', '.join(rep.dns)}", f"looking up {LOOKUP_NAME} failed twice"]))
    steps.append(Step("dns", True, "Names resolve", [f"DNS servers: {', '.join(rep.dns)}", f"{LOOKUP_NAME} resolved"
                      + (" (the first lookup got no answer)" if took > 1 else "")]))

    # 5. internet and 6. portal (NetworkManager's check)
    rep.connectivity = connectivity(run, check=recheck)
    ev = [f"NetworkManager connectivity: {rep.connectivity}"]
    if rep.connectivity == "portal":
        rep.portal_url = portal_url(run)
        steps.append(Step("internet", None, "Blocked by a sign-in page", ev))
        return stop(Step("portal", False, "This network wants you to sign in first (a captive portal)", ev))
    if rep.connectivity in ("limited", "none"):
        return stop(Step("internet", False, "Connected to the network, but it has no internet access", ev))
    if rep.connectivity == "unknown":
        steps.append(Step("internet", None, "Not checked: NetworkManager's connectivity check is off", ev))
        steps.append(Step("portal", None, "not checked"))
        rep.summary = "Names resolve; the internet itself was not checked"
        return rep
    steps.append(Step("internet", True, "The internet is reachable", ev))
    steps.append(Step("portal", True, "No sign-in page in the way", ev))
    rep.summary = f"Internet works over {names}"
    return rep
