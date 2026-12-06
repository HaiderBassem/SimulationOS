"""KDE apps' colours: the scheme comes from the theme's palette, and
kdeglobals keeps everything that is not ours."""
import configparser
import unittest

import helpers  # noqa: F401
from simos import kdecolors as k

CLASSIC = {"base": "0d1626", "surface": "1a2740", "border": "253450", "muted": "5d708c",
           "subtext": "9fb0c9", "text": "d7e3f4", "accent": "7fdcff", "accent2": "b4befe",
           "peach": "fab387", "mint": "a6e3c1", "rose": "f38ba8"}


def ini(text):
    c = configparser.ConfigParser(interpolation=None, strict=True)
    c.optionxform = str
    c.read_string(text)
    return c


class Scheme(unittest.TestCase):
    def test_every_group_kde_reads(self):
        c = ini(k.scheme(CLASSIC))
        for group in ("Window", "View", "Button", "Selection", "Tooltip", "Complementary", "Header"):
            self.assertIn(f"Colors:{group}", c)
            self.assertIn("BackgroundNormal", c[f"Colors:{group}"])
        self.assertEqual(c["General"]["Name"], "SimulationOS")

    def test_colours_come_from_the_palette(self):
        c = ini(k.scheme(CLASSIC))
        self.assertEqual(c["Colors:View"]["BackgroundNormal"], "13,22,38")      # base
        self.assertEqual(c["Colors:View"]["ForegroundNormal"], "215,227,244")   # text
        self.assertEqual(c["Colors:Window"]["BackgroundNormal"], "26,39,64")    # surface
        self.assertEqual(c["Colors:View"]["DecorationFocus"], "127,220,255")    # accent

    def test_unfocused_windows_are_not_dimmed(self):
        self.assertEqual(ini(k.scheme(CLASSIC))["ColorEffects:Inactive"]["Enable"], "false")

    def test_a_broken_palette_is_refused(self):
        with self.assertRaises(ValueError):
            k.scheme({**CLASSIC, "accent": "zzz"})
        with self.assertRaises(ValueError):
            k.scheme({r: v for r, v in CLASSIC.items() if r != "rose"})


class Kdeglobals(unittest.TestCase):
    MINE = ("# my notes\n[General]\nfont=Inter,11,-1,5,400,0,0,0,0,0,0,0,0,0,0,1\nColorScheme=BreezeLight\n\n"
            "[KDE]\nSingleClick=false\n\n[Colors:View]\nBackgroundNormal=255,255,255\n")

    def test_ours_set_and_the_rest_kept(self):
        out = k.update_kdeglobals(self.MINE, CLASSIC, icons="Papirus-Dark")
        c = ini(out.replace("# my notes\n", ""))
        self.assertIn("# my notes", out)
        self.assertEqual(c["KDE"]["SingleClick"], "false")
        self.assertEqual(c["General"]["font"], "Inter,11,-1,5,400,0,0,0,0,0,0,0,0,0,0,1")
        self.assertEqual(c["General"]["ColorScheme"], "SimulationOS")
        self.assertEqual(c["UiSettings"]["ColorScheme"], "SimulationOS")     # the key KDE apps obey
        self.assertEqual(c["Colors:View"]["BackgroundNormal"], "13,22,38")
        self.assertEqual(c["Icons"]["Theme"], "Papirus-Dark")
        self.assertEqual(c["General"]["TerminalApplication"], "kitty")

    def test_running_it_again_changes_nothing(self):
        once = k.update_kdeglobals(self.MINE, CLASSIC, icons="Papirus-Dark")
        self.assertEqual(k.update_kdeglobals(once, CLASSIC, icons="Papirus-Dark"), once)

    def test_from_nothing(self):
        c = ini(k.update_kdeglobals("", CLASSIC))
        self.assertEqual(c["UiSettings"]["ColorScheme"], "SimulationOS")
        self.assertNotIn("Icons", c)

    def test_files(self):
        have = {"/c/kdeglobals": "[KDE]\nSingleClick=false\n"}
        out = dict(k.files(CLASSIC, "/c", "/d", lambda p: have.get(p, ""), icons="Papirus-Dark"))
        self.assertEqual(sorted(out), ["/c/kdeglobals", "/c/qt6ct/colors/SimulationOS.conf",
                                       "/c/qt6ct/qt6ct.conf", "/d/color-schemes/SimulationOS.colors"])
        self.assertEqual(ini(out["/c/kdeglobals"])["KDE"]["SingleClick"], "false")
        self.assertEqual(ini(out["/c/qt6ct/qt6ct.conf"])["Appearance"]["color_scheme_path"],
                         "/c/qt6ct/colors/SimulationOS.conf")


class Qt6ct(unittest.TestCase):
    def test_palette_has_every_role(self):
        c = ini(k.qt6ct_colors(CLASSIC))["ColorScheme"]
        for group in ("active_colors", "disabled_colors", "inactive_colors"):
            cols = [x.strip() for x in c[group].split(",")]
            self.assertEqual(len(cols), 21)                          # QPalette::NColorRoles
            self.assertTrue(all(len(x) == 9 and x.startswith("#ff") for x in cols))
        active = [x.strip() for x in c["active_colors"].split(",")]
        self.assertEqual(active[6], "#ffd7e3f4")                     # Text
        self.assertEqual(active[9], "#ff0d1626")                     # Base
        self.assertEqual(active[10], "#ff1a2740")                    # Window

    def test_conf_keeps_the_users_choices(self):
        mine = "[Appearance]\nstyle=kvantum\n\n[Fonts]\ngeneral=\"Inter,11\"\n"
        c = ini(k.update_qt6ct(mine, "/x/SimulationOS.conf", icons="Papirus-Dark"))
        self.assertEqual(c["Appearance"]["style"], "kvantum")
        self.assertEqual(c["Fonts"]["general"], '"Inter,11"')
        self.assertEqual(c["Appearance"]["custom_palette"], "true")

    def test_new_conf_uses_fusion_and_portal_dialogs(self):
        c = ini(k.update_qt6ct("", "/x/SimulationOS.conf"))["Appearance"]
        self.assertEqual((c["style"], c["standard_dialogs"]), ("Fusion", "xdgdesktopportal"))


if __name__ == "__main__":
    unittest.main()
