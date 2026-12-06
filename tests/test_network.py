"""Network radar: each way a connection breaks is found at the right step."""
import json
import os
import shutil
import subprocess
import tempfile
import atexit
import unittest

import helpers  # noqa: F401
from simos import diagnose, network as n

TMP = tempfile.mkdtemp(prefix="simos-net-test-")
atexit.register(shutil.rmtree, TMP, True)
RESOLV = os.path.join(TMP, "resolv.conf")
with open(RESOLV, "w") as f:
    f.write("# generated\nnameserver 192.168.0.1\n")
NO_DNS = os.path.join(TMP, "empty.conf")
open(NO_DNS, "w").close()

ADDR = [{"ifname": "wlo1", "addr_info": [{"local": "192.168.0.113", "prefixlen": 24},
                                         {"valid_life_time": 3600}]},        # lifetime-only entry
        {"ifname": "enp3s0", "addr_info": []}]
ROUTE = [{"dst": "default", "gateway": "192.168.0.1", "dev": "wlo1", "metric": 600}]


class FakeNet:
    """Answers the commands radar() runs, from a scenario."""

    def __init__(self, devices="wlo1:wifi:connected:Home\nenp3s0:ethernet:unavailable:\n",
                 addr=ADDR, route=ROUTE, radio="enabled", ping=True, lookup=True, conn="full",
                 wifi_list="yes:Home:72:5180 MHz:WPA2:36\nno:Other:40:2412 MHz:WPA2:1\n", active="Home:802-11-wireless\n"):
        self.devices, self.addr, self.route, self.radio = devices, addr, route, radio
        self.ping, self.lookup, self.conn, self.wifi_list, self.active = ping, lookup, conn, wifi_list, active
        self.calls = []

    def __call__(self, cmd, **_):
        self.calls.append(cmd)
        out, rc = "", 0
        if cmd[:2] == ["nmcli", "-t"] and "device" in cmd and "wifi" not in cmd:
            out = self.devices
        elif cmd[:3] == ["ip", "-j", "addr"]:
            out = json.dumps(self.addr)
        elif cmd[:2] == ["ip", "-j"] and "route" in cmd:
            out = json.dumps(self.route if "-4" in cmd else [])
        elif "wifi" in cmd and "list" in cmd:
            out = self.wifi_list
        elif cmd[-1] == "--active":
            out = self.active
        elif cmd[-2:] == ["radio", "wifi"]:
            out = self.radio + "\n"
        elif cmd[0] == "ping":
            rc, out = (0, "64 bytes from 192.168.0.1: icmp_seq=1 ttl=64 time=3.42 ms\n") if self.ping else (1, "")
        elif cmd[0] == "getent":
            ok = self.lookup is True or (isinstance(self.lookup, int) and self.lookup is not False
                                         and sum(c[0] == "getent" for c in self.calls) > self.lookup)
            rc, out = (0, "95.217.163.246  STREAM archlinux.org\n") if ok else (2, "")
        elif "connectivity" in cmd:
            out = self.conn + "\n"
        elif cmd[0] == "busctl":
            out = 's "http://ping.archlinux.org/nm-check.txt"\n'
        return subprocess.CompletedProcess(cmd, rc, out, "")


def radar(**kw):
    return n.radar(FakeNet(**kw), RESOLV)


class Chain(unittest.TestCase):
    def test_everything_works(self):
        r = radar()
        self.assertIsNone(r.broken)
        self.assertEqual([s.ok for s in r.steps], [True] * 6)
        self.assertEqual(r.gateway_ms, 3.42)
        self.assertEqual((r.wifi.ssid, r.wifi.band, r.wifi.signal), ("Home", "5 GHz", 72))
        self.assertEqual(r.summary, "Internet works over Home (Wi-Fi)")
        self.assertEqual(diagnose.check_network(r), [])

    def test_wifi_off(self):
        r = radar(devices="wlo1:wifi:unavailable:\n", radio="disabled")
        self.assertEqual((r.broken, r.steps[0].sentence), ("link", "Wi-Fi is turned off"))
        self.assertEqual([s.ok for s in r.steps[1:]], [None] * 5)          # stops at the first broken step
        f = diagnose.check_network(r)[0]
        self.assertEqual(f.actions[0].command, ["nmcli", "radio", "wifi", "on"])

    def test_cable_unplugged_on_a_desktop(self):
        r = radar(devices="enp3s0:ethernet:unavailable:\n")
        self.assertEqual(r.steps[0].sentence, "The network cable is not plugged in")

    def test_no_dhcp(self):
        r = radar(addr=[{"ifname": "wlo1", "addr_info": []}])
        self.assertEqual(r.broken, "address")
        self.assertIn("DHCP did not answer", r.summary)
        self.assertEqual(diagnose.check_network(r)[0].actions[0].command, ["nmcli", "device", "connect", "wlo1"])

    def test_no_gateway(self):
        self.assertEqual(radar(route=[]).broken, "gateway")

    def test_a_router_that_ignores_ping_is_not_a_failure(self):
        r = radar(ping=False)
        self.assertIsNone(r.broken)
        self.assertIn("does not answer ping", " ".join(r.steps[2].evidence))

    def test_dns_failing(self):
        r = radar(lookup=False)
        self.assertEqual(r.broken, "dns")
        self.assertIn("192.168.0.1", " ".join(r.steps[3].evidence))
        self.assertEqual(n.radar(FakeNet(), NO_DNS).broken, "dns")         # no nameserver at all

    def test_one_dropped_dns_answer_is_not_a_broken_network(self):
        r = radar(lookup=1)                     # the first lookup fails, the second answers
        self.assertIsNone(r.broken)
        self.assertIn("first lookup got no answer", " ".join(r.steps[3].evidence))

    def test_captive_portal(self):
        r = radar(conn="portal")
        self.assertEqual(r.broken, "portal")
        f = diagnose.check_network(r)[0]
        self.assertEqual(f.actions[0].command, ["xdg-open", "http://ping.archlinux.org/nm-check.txt"])
        self.assertEqual(f.confidence, diagnose.VERIFIED)

    def test_no_internet_behind_a_working_network(self):
        r = radar(conn="limited")
        self.assertEqual(r.broken, "internet")
        self.assertEqual(diagnose.check_network(r)[0].confidence, diagnose.OBSERVED)

    def test_connectivity_check_off_is_unknown_not_broken(self):
        r = radar(conn="unknown")
        self.assertIsNone(r.broken)
        self.assertIsNone(r.steps[4].ok)

    def test_vpn_listed(self):
        self.assertEqual(radar(active="Home:802-11-wireless\nwork:wireguard\n").vpns, ["work"])

    def test_nothing_is_scanned(self):
        fake = FakeNet()
        n.radar(fake, RESOLV)
        wifi_cmd = next(c for c in fake.calls if "wifi" in c and "list" in c)
        self.assertEqual(wifi_cmd[-2:], ["--rescan", "no"])
        self.assertFalse(any(c[0] in ("nmap", "arp-scan") for c in fake.calls))
        pings = [c for c in fake.calls if c[0] == "ping"]
        self.assertEqual(len(pings), 1)                                     # the router only


class Readers(unittest.TestCase):
    def test_terse_escapes(self):
        self.assertEqual(n.terse(r"yes:Café\:Guest:70:2412 MHz:WPA2:1"), ["yes", "Café:Guest", "70", "2412 MHz", "WPA2", "1"])
        self.assertEqual(n.terse(r"a\\b:c"), ["a\\b", "c"])

    def test_missing_tools(self):
        def run(cmd, **_):
            raise FileNotFoundError(cmd[0])
        r = n.radar(run, RESOLV)
        self.assertEqual((r.broken, r.summary), ("link", "Not connected to any network"))

    def test_neighbours_are_passive_and_skip_containers(self):
        rows = [{"dst": "192.168.0.1", "dev": "wlo1", "lladdr": "3c:78:95:81:4a:f8", "state": ["REACHABLE"]},
                {"dst": "172.17.0.2", "dev": "docker0", "lladdr": "02:42:ac:11:00:02", "state": ["STALE"]},
                {"dst": "192.168.0.9", "dev": "wlo1", "state": ["FAILED"]}]
        out = n.neighbours(lambda cmd, **_: subprocess.CompletedProcess(cmd, 0, json.dumps(rows), ""))
        self.assertEqual([r["address"] for r in out], ["192.168.0.1"])


if __name__ == "__main__":
    unittest.main()
