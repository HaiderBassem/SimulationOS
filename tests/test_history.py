"""What changed?: events from pacman's log, SimulationOS backups and failed units."""
import atexit
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from datetime import datetime

import helpers  # noqa: F401  (puts the package on sys.path)
from simos import history as h

TMP = tempfile.mkdtemp(prefix="simos-history-test-")
atexit.register(shutil.rmtree, TMP, True)

LOG = """\
[2019-01-01 12:00] [PACMAN] Running 'pacman -S vim'
[2019-01-01 12:00] [ALPM] transaction started
[2019-01-01 12:00] [ALPM] installed vim (8.1-1)
[2019-01-01 12:00] [ALPM] transaction completed
[2026-12-01T10:00:00+0300] [PACMAN] Running 'pacman -Syu'
[2026-12-01T10:00:01+0300] [ALPM] transaction started
[2026-12-01T10:00:02+0300] [ALPM] upgraded linux (6.1-1 -> 6.2-1)
[2026-12-01T10:00:02+0300] [ALPM] upgraded firefox (130.0-1 -> 131.0-1)
[2026-12-01T10:00:02+0300] [ALPM] installed newdep (1.0-1)
[2026-12-01T10:00:03+0300] [ALPM] warning: /etc/foo installed as /etc/foo.pacnew
[2026-12-01T10:00:04+0300] [ALPM] transaction completed
[2026-12-01T10:00:05+0300] [ALPM] running 'systemd-update.hook'...
[2026-12-02T09:00:00+0300] [PACMAN] Running 'pacman -Rns oldapp'
[2026-12-02T09:00:01+0300] [ALPM] transaction started
[2026-12-02T09:00:01+0300] [ALPM] removed oldapp (2.0-1)
[2026-12-02T09:00:02+0300] [ALPM] transaction completed
[2026-12-03T08:00:00+0300] [PACMAN] Running 'pacman -S --needed git'
[2026-12-03T08:00:01+0300] [ALPM] transaction started
[2026-12-03T08:00:01+0300] [ALPM] transaction completed
[2026-12-04T07:00:01+0300] [ALPM] transaction started
[2026-12-04T07:00:01+0300] [ALPM] upgraded mesa (24.0-1 -> 24.1-1)
"""


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    return path


def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z").timestamp()


class Packages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log = write(os.path.join(TMP, "pacman.log"), LOG)
        cls.ev = h.package_events(cls.log)

    def test_one_event_per_transaction_that_changed_something(self):
        # the --needed run that changed nothing is not an event
        self.assertEqual([e.title for e in self.ev], [
            "Installed 1 package", "Updated 2 packages, installed 1 package", "Removed 1 package",
            "Updated 1 package (did not finish)"])

    def test_both_timestamp_formats(self):
        self.assertEqual(self.ev[1].time, ts("2026-12-01T10:00:01+0300"))
        self.assertEqual(datetime.fromtimestamp(self.ev[0].time).year, 2019)

    def test_details_and_undo(self):
        up = self.ev[1]
        self.assertIn("upgraded linux 6.1-1 → 6.2-1", up.details)
        self.assertIn("command: pacman -Syu", up.details)
        self.assertEqual(up.undo_command, ["simos-update", "undo"])
        self.assertIn("pacman -S oldapp", self.ev[2].undo)
        self.assertIn("pacman -Rns vim", self.ev[0].undo)
        self.assertFalse(self.ev[3].complete)

    def test_since(self):
        self.assertEqual(len(h.package_events(self.log, since=ts("2026-12-02T00:00:00+0300"))), 2)

    def test_missing_log(self):
        self.assertEqual(h.package_events(os.path.join(TMP, "none.log")), [])

    def test_a_long_log_is_quick(self):
        block = "".join(LOG.splitlines(True)[4:12])
        big = write(os.path.join(TMP, "big.log"), block * 8000)          # ~64,000 lines
        t = time.monotonic()
        n = len(h.package_events(big))
        elapsed = time.monotonic() - t
        self.assertEqual(n, 8000)
        self.assertLess(elapsed, 2.0, f"{elapsed:.2f} s")


class Backups(unittest.TestCase):
    def test_system_and_user_backups(self):
        sysd, usrd = os.path.join(TMP, "sys"), os.path.join(TMP, "usr")
        write(os.path.join(sysd, "20261205-235842", "etc", "a.conf"), "x")
        write(os.path.join(sysd, "20261204-100000", "etc", "a.conf"), "x")
        write(os.path.join(sysd, "latest"), os.path.join(sysd, "20261205-235842") + "\n")
        write(os.path.join(usrd, "backup-20261205-235858", "hypr", "hyprland.lua"), "x")
        os.makedirs(os.path.join(usrd, "theme-original"), exist_ok=True)        # not a backup
        ev = sorted(h.backup_events(sysd, usrd), key=lambda e: e.time, reverse=True)
        self.assertEqual([e.source for e in ev], ["simulationos"] * 3)
        self.assertIn("--rollback", ev[1].undo)                  # only the latest can be rolled back
        self.assertNotIn("--rollback", ev[2].undo)
        self.assertIn("1 file backed up", ev[0].details[0])


class Units(unittest.TestCase):
    def test_failed_units_with_their_time(self):
        def run(cmd, **_):
            user = "--user" in cmd
            if "list-units" in cmd:
                out = "" if user else "cups.service loaded failed failed CUPS\n"
            else:
                out = "Id=cups.service\nStateChangeTimestamp=@1733400000\nResult=exit-code\n"
            return subprocess.CompletedProcess(cmd, 0, out, "")
        ev = h.unit_events(run)
        self.assertEqual(len(ev), 1)
        self.assertEqual((ev[0].time, ev[0].title), (1733400000.0, "cups.service (a system service) failed"))
        self.assertIn("result: exit-code", ev[0].details)

    def test_no_systemctl(self):
        def run(cmd, **_):
            raise FileNotFoundError(cmd[0])
        self.assertEqual(h.unit_events(run), [])


class Together(unittest.TestCase):
    def test_newest_first_within_the_window(self):
        log = write(os.path.join(TMP, "p2.log"), LOG)
        ev = h.events(days=4, now=ts("2026-12-04T12:00:00+0300"), pacman_log=log,
                      system_dir=os.path.join(TMP, "none"), user_dir=os.path.join(TMP, "none"),
                      run=lambda cmd, **_: subprocess.CompletedProcess(cmd, 0, "", ""))
        self.assertEqual([e.title for e in ev], ["Updated 1 package (did not finish)", "Removed 1 package",
                                                 "Updated 2 packages, installed 1 package"])
        self.assertTrue(h.NOT_TRACKED.startswith("Not tracked"))


if __name__ == "__main__":
    unittest.main()
