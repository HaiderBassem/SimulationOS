"""The Wi-Fi regulatory country: the file, the time zone mapping, the root helper."""
import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from unittest import mock

import helpers
from simos import regdom

CONF = """#
# Wireless regulatory domain configuration
#

#WIRELESS_REGDOM="00"
#WIRELESS_REGDOM="DE"
#WIRELESS_REGDOM="IQ"
#WIRELESS_REGDOM="NO"
#WIRELESS_REGDOM="US"
"""
# Real lines (tab separated) from tzdata 2026.
ZONE_TAB = "# comment\nDE\t+5230+01322\tEurope/Berlin\tmost of Germany\nIQ\t+3321+04425\tAsia/Baghdad\n" \
           "NO\t+5955+01045\tEurope/Oslo\nUS\t+404251-0740023\tAmerica/New_York\tEastern (most areas)\n"
ZONE1970 = "# comment\nDE,DK,NO,SE,SJ\t+5230+01322\tEurope/Berlin\tmost of Germany\n" \
           "BE,LU,NL\t+5050+00420\tEurope/Brussels\n"



def read(path):
    with open(path) as f:
        return f.read()

class File(unittest.TestCase):
    def test_known_and_unset(self):
        self.assertEqual(regdom.known(CONF), {"00", "DE", "IQ", "NO", "US"})
        self.assertIsNone(regdom.current(CONF))

    def test_render_sets_exactly_one(self):
        out = regdom.render(CONF, "IQ")
        self.assertEqual(regdom.current(out), "IQ")
        self.assertEqual([l for l in out.splitlines() if l.startswith("WIRELESS")], ['WIRELESS_REGDOM="IQ"'])
        # Changing it again comments the old one out; comments and order kept.
        again = regdom.render(out, "DE")
        self.assertEqual(regdom.current(again), "DE")
        self.assertIn('#WIRELESS_REGDOM="IQ"', again)
        self.assertEqual(len(again.splitlines()), len(CONF.splitlines()))
        self.assertTrue(again.startswith("#\n# Wireless regulatory domain configuration"))
        self.assertEqual(regdom.render(again, "DE"), again)        # idempotent

    def test_render_refuses_what_the_file_does_not_offer(self):
        for cc in ("FR", "iq", "", "IQ\n", '"; reboot; "', "00 ", None):
            with self.assertRaises(ValueError, msg=cc):
                regdom.render(CONF, cc)

    def test_last_assignment_wins_as_in_sh(self):
        self.assertEqual(regdom.current('WIRELESS_REGDOM="DE"\nWIRELESS_REGDOM="US"\n'), "US")
        self.assertIsNone(regdom.current('WIRELESS_REGDOM=""\n'))
        self.assertIsNone(regdom.current('WIRELESS_REGDOM="$(reboot)"\n'))


class Zones(unittest.TestCase):
    def test_country_for_zone(self):
        cases = {"Asia/Baghdad": "IQ", "America/New_York": "US", "Europe/Berlin": "DE",
                 # A link since tzdata 2022: zone1970.tab does not list it, zone.tab does.
                 "Europe/Oslo": "NO",
                 # Only in zone1970.tab here: its first country.
                 "Europe/Brussels": "BE",
                 "UTC": None, "Asia/Calcutta": None, "": None, None: None}
        for zone, cc in cases.items():
            self.assertEqual(regdom.country_for_zone(zone, ZONE_TAB, ZONE1970), cc, zone)

    def test_zone_of(self):
        self.assertEqual(regdom.zone_of("/usr/share/zoneinfo/Asia/Baghdad"), "Asia/Baghdad")
        self.assertEqual(regdom.zone_of("../usr/share/zoneinfo/America/Argentina/Salta"),
                         "America/Argentina/Salta")
        self.assertEqual(regdom.zone_of("/usr/share/zoneinfo/posix/Europe/Oslo"), "Europe/Oslo")
        self.assertIsNone(regdom.zone_of("/etc/something"))

    @unittest.skipUnless(os.path.exists("/usr/share/zoneinfo/zone.tab"), "no tzdata here")
    def test_against_this_machines_tzdata(self):
        tab = read("/usr/share/zoneinfo/zone.tab")
        t70 = read("/usr/share/zoneinfo/zone1970.tab")
        self.assertEqual(regdom.country_for_zone("Europe/Oslo", tab, t70), "NO")
        self.assertEqual(regdom.country_for_zone("Asia/Riyadh", tab, t70), "SA")


def load_helper():
    path = os.path.join(helpers.LIB, "wifi-country")
    loader = importlib.machinery.SourceFileLoader("wifi_country", path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    m = importlib.util.module_from_spec(spec)
    before = list(__import__("sys").path)
    try:
        loader.exec_module(m)
    finally:
        __import__("sys").path[:] = before
    m.regdom = regdom                      # the repo's copy, not an installed one
    return m


class Helper(unittest.TestCase):
    def setUp(self):
        self.h = load_helper()
        self.dir = tempfile.mkdtemp()
        self.conf = os.path.join(self.dir, "wireless-regdom")
        with open(self.conf, "w") as f:
            f.write(CONF)
        self.tabs = {}
        for name, text in (("zone.tab", ZONE_TAB), ("zone1970.tab", ZONE1970)):
            self.tabs[name] = os.path.join(self.dir, name)
            with open(self.tabs[name], "w") as f:
                f.write(text)
        self.iw = []

        def fake_run(cmd, **kw):
            self.iw.append(cmd)
            return mock.Mock(returncode=0, stderr="")
        self.patches = [mock.patch.object(regdom, "CONF", self.conf),
                        mock.patch.object(regdom, "ZONE_TAB", self.tabs["zone.tab"]),
                        mock.patch.object(regdom, "ZONE1970_TAB", self.tabs["zone1970.tab"]),
                        mock.patch.object(self.h.os, "geteuid", return_value=0),
                        mock.patch.object(self.h.subprocess, "run", side_effect=fake_run)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def run_helper(self, *argv):
        try:
            self.h.main(list(argv))
        except SystemExit as e:
            return e.code
        return 0

    def test_set_and_apply(self):
        self.assertEqual(self.run_helper("IQ"), 0)
        self.assertEqual(regdom.current(read(self.conf)), "IQ")
        self.assertEqual(self.iw, [["/usr/bin/iw", "reg", "set", "IQ"]])
        self.assertEqual(os.stat(self.conf).st_mode & 0o777, 0o644)

    def test_from_timezone_without_apply(self):
        with mock.patch.object(self.h.os, "readlink", return_value="/usr/share/zoneinfo/Europe/Oslo"):
            self.assertEqual(self.run_helper("--from-timezone", "--no-apply"), 0)
        self.assertEqual(regdom.current(read(self.conf)), "NO")
        self.assertEqual(self.iw, [])

    def test_from_timezone_without_a_country_is_world(self):
        with mock.patch.object(self.h.os, "readlink", return_value="/usr/share/zoneinfo/UTC"):
            self.assertEqual(self.run_helper("--from-timezone", "--no-apply"), 0)
        self.assertEqual(regdom.current(read(self.conf)), "00")

    def test_refusals_change_nothing(self):
        for argv in (["FR"], ["iq"], ["IQ;reboot"], [], ["IQ", "DE"], ["--from-timezone", "IQ"]):
            self.assertEqual(self.run_helper(*argv), 1, argv)
            self.assertEqual(read(self.conf), CONF, argv)
        self.assertEqual(self.iw, [])
        self.assertEqual(sorted(os.listdir(self.dir)), ["wireless-regdom", "zone.tab", "zone1970.tab"])

    def test_needs_root(self):
        with mock.patch.object(self.h.os, "geteuid", return_value=1000):
            self.assertEqual(self.run_helper("IQ"), 1)
        self.assertEqual(read(self.conf), CONF)


if __name__ == "__main__":
    unittest.main()
