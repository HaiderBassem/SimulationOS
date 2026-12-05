"""Themes are staged, checked and swapped in; undo puts the last one back."""
import atexit
import filecmp
import os
import shutil
import tempfile
import unittest

from helpers import REPO, load_script

HOME = tempfile.mkdtemp(prefix="simos-theme-test-")
atexit.register(shutil.rmtree, HOME, True)
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=os.path.join(HOME, ".config"),
                  XDG_STATE_HOME=os.path.join(HOME, ".local", "state"))
theme = load_script("simos-theme")
theme.run = lambda *a: None          # no pkill/hyprctl/gsettings from tests
theme.osd = lambda *a: None
SKEL = os.path.join(REPO, "airootfs", "etc", "skel", ".config")


class Theme(unittest.TestCase):
    def setUp(self):
        for d in (theme.CONF, theme.STATE):
            shutil.rmtree(d, ignore_errors=True)
        for rel in theme.FILES:
            os.makedirs(os.path.dirname(os.path.join(theme.CONF, rel)), exist_ok=True)
            shutil.copy2(os.path.join(SKEL, rel), os.path.join(theme.CONF, rel))
        self.original = tempfile.mkdtemp(prefix="simos-theme-orig-")
        self.addCleanup(shutil.rmtree, self.original, True)
        shutil.copytree(theme.CONF, self.original, dirs_exist_ok=True)

    def unchanged(self):
        return all(filecmp.cmp(os.path.join(theme.CONF, r), os.path.join(self.original, r), shallow=False)
                   for r in theme.FILES)

    def leftovers(self):
        return [f for _, _, fs in os.walk(theme.CONF) for f in fs if f.endswith(".simos-theme")]

    def test_apply_changes_every_file_and_undo_restores_them_exactly(self):
        changed = theme.apply("ember", theme.palette_for("ember"))
        self.assertEqual(sorted(changed), sorted(theme.FILES))
        self.assertFalse(self.unchanged())
        self.assertEqual(theme.undo(quiet=True), "classic")
        self.assertTrue(self.unchanged())
        self.assertIsNone(theme.undo(quiet=True))                   # nothing left

    def test_undo_walks_back_and_keeps_five(self):
        for name in ("ember", "rose", "grape", "sand", "mono", "aurora"):
            theme.apply(name, theme.palette_for(name), quiet=True)
        self.assertEqual(len(theme.snapshots()), theme.KEEP)
        self.assertEqual(theme.undo(quiet=True), "mono")
        self.assertEqual(theme.undo(quiet=True), "sand")

    def test_a_broken_colour_is_rejected_and_nothing_changes(self):
        bad = dict(theme.palette_for("ember"), accent="12345g")
        with self.assertRaises(theme.Rejected):
            theme.apply("broken", bad)
        self.assertTrue(self.unchanged())
        self.assertEqual(theme.snapshots(), [])
        self.assertEqual(theme.load_current()["name"], "classic")

    def test_one_bad_file_stops_all_of_them(self):
        real = theme.check_file

        def check(rel, path):
            if rel.startswith("kitty/"):                            # the last file fails
                raise theme.Rejected("kitty: test")
            return real(rel, path)
        theme.check_file = check
        self.addCleanup(setattr, theme, "check_file", real)
        with self.assertRaises(theme.Rejected):
            theme.apply("ember", theme.palette_for("ember"))
        self.assertTrue(self.unchanged())
        self.assertEqual(self.leftovers(), [])

    @unittest.skipUnless(shutil.which("luac"), "luac not installed")
    def test_lua_that_does_not_parse_is_rejected(self):
        path = os.path.join(theme.CONF, "hypr", "theme.lua")
        with open(path, "a") as f:
            f.write("\nlocal x = {\n")
        with self.assertRaises(theme.Rejected):
            theme.check_file("hypr/theme.lua", path)

    def test_braces(self):
        self.assertTrue(theme._braces_balance("a { b: c; } /* } */", css=True))
        self.assertFalse(theme._braces_balance("a { b: c; ", css=True))
        self.assertFalse(theme._braces_balance("} {", css=False))


if __name__ == "__main__":
    unittest.main()
