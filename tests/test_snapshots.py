"""System snapshots: Snapper's list read the way a person asks for it."""
import datetime
import subprocess
import json
import os
import tempfile
import unittest

import helpers  # noqa: F401
from simos import snapshots as s


def row(n, kind="single", pre=None, desc="", cleanup="", userdata=None, date="2026-12-06 03:09:49"):
    # Every field Snapper 0.13 prints with --jsonout list (seen on a test install).
    return {"subvolume": "/", "number": n, "default": False, "active": False, "type": kind,
            "pre-number": pre, "date": date, "user": "root", "used-space": None,
            "cleanup": cleanup, "description": desc, "userdata": userdata}


LIST = json.dumps({"root": [
    row(0, desc="current", date=""),
    row(1, desc="Fresh install", userdata={"important": "yes"}),
    row(2, "pre", desc="pacman -Syu", cleanup="number"),
    row(3, "post", pre=2, desc="pacman -Syu", cleanup="number"),
    row(4, desc="before trying a new kernel", userdata={"important": "yes"}),
    row(5, "pre", desc="", cleanup="number"),            # interrupted: no post
]})


class Parse(unittest.TestCase):
    def test_pairs_become_one_update(self):
        e = {x.number: x for x in s.parse(LIST)}
        self.assertEqual(sorted(e), [1, 2, 4, 5])            # 0 (the running system) and posts hidden
        self.assertEqual((e[2].kind, e[2].after, e[2].description), ("update", 3, "pacman -Syu"))
        self.assertEqual((e[5].after, e[5].description), (None, "package update"))

    def test_install_and_manual(self):
        e = {x.number: x for x in s.parse(LIST)}
        self.assertEqual(e[1].kind, "install")
        self.assertTrue(e[1].important)
        self.assertEqual(e[1].cleanup, "")                    # kept until deleted
        self.assertEqual((e[4].kind, e[4].description), ("manual", "before trying a new kernel"))

    def test_newest_first(self):
        self.assertEqual([x.number for x in s.parse(LIST)], [5, 4, 2, 1])


class Commands(unittest.TestCase):
    def test_create(self):
        self.assertEqual(s.create_argv("before the upgrade"),
                         ["snapper", "-c", "root", "create", "--description", "before the upgrade",
                          "--userdata", "important=yes"])
        for bad in ("", "x" * 101, "line\nbreak", "tab\there", "\x1b[31m"):
            with self.assertRaises(ValueError):
                s.create_argv(bad)

    def test_delete(self):
        self.assertEqual(s.delete_argv("7"), ["snapper", "-c", "root", "delete", "7"])
        for bad in ("0", "-1", "7;reboot", "01", "1234567", ""):
            with self.assertRaises(ValueError):
                s.delete_argv(bad)


class Availability(unittest.TestCase):
    def test_ext4_explains_instead_of_failing(self):
        ok, why = s.available(lambda *a, **k: None, snapshots_dir="/no/such/mount")
        self.assertFalse(ok)
        self.assertIn("simos-update undo", why)

    def test_running_snapshot(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("@snapshots/12/snapshot\n")
        self.addCleanup(os.unlink, f.name)
        self.assertEqual(s.running_snapshot(f.name), 12)
        self.assertIsNone(s.running_snapshot("/nonexistent"))


INFO = """<?xml version="1.0"?>
<snapshot>
  <type>{type}</type>
  <num>{num}</num>
  <date>2026-12-06 04:17:11</date>
  {pre}<description>{desc}</description>
  {cleanup}<userdata>
    <key>important</key>
    <value>yes</value>
  </userdata>
</snapshot>
"""


class SnapperCannotAnswer(unittest.TestCase):
    """Booted into a snapshot from GRUB: / is an overlay and Snapper refuses
    ("subvolume is not a btrfs subvolume"). The list comes from info.xml."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.dir)
        for num, kind, pre, desc, cleanup in ((1, "single", None, "Fresh install", None),
                                              (2, "pre", None, "pacman -Syu", "number"),
                                              (3, "post", 2, "", "number")):
            os.mkdir(os.path.join(self.dir, str(num)))
            with open(os.path.join(self.dir, str(num), "info.xml"), "w") as f:
                f.write(INFO.format(type=kind, num=num, desc=desc,
                                    pre=f"<pre_num>{pre}</pre_num>\n  " if pre else "",
                                    cleanup=f"<cleanup>{cleanup}</cleanup>\n  " if cleanup else ""))
        os.mkdir(os.path.join(self.dir, "9"))            # no info.xml: ignored
        with open(os.path.join(self.dir, "notes"), "w") as f:
            f.write("x")

    def refuse(self, cmd, **kw):
        return subprocess.CompletedProcess(cmd, 1, "", "IO Error (subvolume is not a btrfs subvolume).")

    def test_list_from_info_xml(self):
        st = s.entries(self.refuse, self.dir, btrfs=lambda p: True)
        self.assertTrue(st.ok, st.reason)
        self.assertEqual([(e.number, e.kind, e.after) for e in st.entries], [(2, "update", 3), (1, "install", None)])
        self.assertTrue(st.entries[1].important)
        # UTC in the file, local time like Snapper's own list.
        local = datetime.datetime(2026, 12, 6, 4, 17, 11, tzinfo=datetime.timezone.utc).astimezone()
        self.assertEqual(st.entries[1].date, local.strftime("%Y-%m-%d %H:%M:%S"))

    def test_a_record_must_describe_its_own_directory(self):
        os.mkdir(os.path.join(self.dir, "5"))
        with open(os.path.join(self.dir, "5", "info.xml"), "w") as f:
            f.write(INFO.format(type="single", num=1, desc="copied", pre="", cleanup=""))
        st = s.entries(self.refuse, self.dir, btrfs=lambda p: True)
        self.assertNotIn(5, [e.number for e in st.entries])

    def test_unreadable_reports_snappers_error(self):
        st = s.entries(self.refuse, "/nonexistent", btrfs=lambda p: True)
        self.assertFalse(st.ok)
        self.assertIn("not a btrfs subvolume", st.reason)

    def test_ext4_still_explains(self):
        st = s.entries(self.refuse, self.dir, btrfs=lambda p: False)
        self.assertFalse(st.ok)
        self.assertIn("simos-update undo", st.reason)


if __name__ == "__main__":
    unittest.main()
