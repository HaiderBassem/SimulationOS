"""Icon and cursor themes offered in Settings → Appearance."""
import os
import shutil
import tempfile
import unittest

import helpers  # noqa: F401
from simos import appearance as a


class Themes(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="simos-icons-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        for path in ("Papirus/48x48", "Adwaita/scalable", "Adwaita/cursors", "Bibata/cursors", "hicolor/48x48",
                     "default", "Listed", "empty-folder"):
            os.makedirs(os.path.join(self.dir, path), exist_ok=True)
        with open(os.path.join(self.dir, "Listed", "index.theme"), "w") as f:
            f.write("[Icon Theme]\nName=Listed\nDirectories=apps/48\n")
        with open(os.path.join(self.dir, "default", "index.theme"), "w") as f:
            f.write("[Icon Theme]\nInherits=Adwaita\n")

    def test_icon_themes(self):
        self.assertEqual(a.icon_themes([self.dir, "/nonexistent"]), ["Adwaita", "Listed", "Papirus"])

    def test_cursor_themes(self):
        self.assertEqual(a.cursor_themes([self.dir]), ["Adwaita", "Bibata"])     # not "default", an alias


if __name__ == "__main__":
    unittest.main()
