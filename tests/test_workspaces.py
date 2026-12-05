"""Workspaces: save which app is where, restore without touching your windows."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

import helpers  # noqa: F401
from simos import workspaces as w

TMP = tempfile.mkdtemp(prefix="simos-ws-test-")


def desktop(name, exec_, wm_class=""):
    d = os.path.join(TMP, "share", "applications")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "w") as f:
        f.write(f"[Desktop Entry]\nType=Application\nName={name[:-8].title()}\nExec={exec_}\n"
                + (f"StartupWMClass={wm_class}\n" if wm_class else "")
                + "[Desktop Action new]\nExec=should-not-be-used\n")


desktop("kitty.desktop", "kitty")
desktop("firefox.desktop", "/usr/lib/firefox/firefox %u")
desktop("org.gnome.Nautilus.desktop", "nautilus --new-window %U")
desktop("code-oss.desktop", "code-oss --unity-launch %F", wm_class="Code")
d = os.path.join(TMP, "share", "applications")
with open(os.path.join(d, "btop.desktop"), "w") as f:
    f.write("[Desktop Entry]\nType=Application\nName=btop++\nExec=btop\nTerminal=true\n")
APPS = w.installed_apps([os.path.join(TMP, "share")])

# recorded shape of hyprctl clients/monitors/workspaces -j (two monitors)
MONITORS = [{"id": 0, "name": "eDP-1", "focused": True}, {"id": 1, "name": "HDMI-A-1", "focused": False}]
CLIENTS = [
    {"address": "0x1", "class": "kitty", "title": "~", "workspace": {"id": 1}, "monitor": 0, "mapped": True},
    {"address": "0x2", "class": "firefox", "title": "News", "workspace": {"id": 2}, "monitor": 1, "mapped": True},
    {"address": "0x3", "class": "Code", "title": "repo", "workspace": {"id": 2}, "monitor": 1, "mapped": True},
    {"address": "0x4", "class": "mystery-tool", "title": "x", "workspace": {"id": 3}, "monitor": 0},
    {"address": "0x5", "class": "kitty", "title": "dropdown", "workspace": {"id": -98}, "monitor": 0},
]
WORKSPACES = [{"id": 1, "name": "1", "monitor": "eDP-1"}, {"id": 2, "name": "Web", "monitor": "HDMI-A-1"},
              {"id": 3, "name": "3", "monitor": "eDP-1"}]


class Apps(unittest.TestCase):
    def test_class_to_app(self):
        self.assertEqual(w.app_for_class("Code", APPS).id, "code-oss.desktop")         # StartupWMClass
        self.assertEqual(w.app_for_class("org.gnome.Nautilus", APPS).id, "org.gnome.Nautilus.desktop")
        self.assertEqual(w.app_for_class("firefox", APPS).id, "firefox.desktop")
        self.assertIsNone(w.app_for_class("mystery-tool", APPS))

    def test_command_drops_field_codes_and_uses_the_main_entry(self):
        self.assertEqual(w.command(APPS["firefox.desktop"]), "/usr/lib/firefox/firefox")
        self.assertEqual(w.command(APPS["btop.desktop"]), "kitty -e btop")         # a terminal app
        self.assertEqual(w.command(APPS["org.gnome.Nautilus.desktop"]), "nautilus --new-window")


class Save(unittest.TestCase):
    def test_snapshot(self):
        lay = w.snapshot(CLIENTS, MONITORS, WORKSPACES, APPS)
        self.assertEqual([(x["app"], x["workspace"], x["monitor"]) for x in lay["windows"]],
                         [("kitty.desktop", 1, "eDP-1"), ("firefox.desktop", 2, "HDMI-A-1"),
                          ("code-oss.desktop", 2, "HDMI-A-1")])
        self.assertEqual(lay["not_saved"], ["mystery-tool"])                         # no .desktop: said plainly
        self.assertEqual([(x["id"], x["name"]) for x in lay["workspaces"]], [(1, ""), (2, "Web")])
        self.assertNotIn("Exec", json.dumps(lay))                                    # ids, never commands

    def test_names_are_checked(self):
        for bad in ("../x", "", "a/b", "-x"):
            with self.assertRaises(ValueError):
                w.path_for(bad)


class Restore(unittest.TestCase):
    LAYOUT = w.snapshot(CLIENTS, MONITORS, WORKSPACES, APPS)

    def test_an_open_app_is_left_alone_and_missing_ones_are_started(self):
        steps = w.plan(self.LAYOUT, CLIENTS[:1], MONITORS, APPS)          # only kitty is open now
        kinds = {(s.kind, s.app) for s in steps if s.app}
        self.assertIn(("already-open", "kitty.desktop"), kinds)
        self.assertIn(("launch", "firefox.desktop"), kinds)
        launch = next(s for s in steps if s.app == "firefox.desktop")
        self.assertEqual(launch.lua, ['hl.exec_cmd("/usr/lib/firefox/firefox", { workspace = "2 silent" })'])

    def test_an_app_that_is_not_installed(self):
        apps = {k: v for k, v in APPS.items() if k != "code-oss.desktop"}
        steps = w.plan(self.LAYOUT, [], MONITORS, apps)
        self.assertIn(("not-installed", "code-oss.desktop"), {(s.kind, s.app) for s in steps})
        self.assertFalse(any("code-oss" in lua for s in steps for lua in s.lua))

    def test_a_monitor_that_is_not_connected(self):
        third = MONITORS + [{"id": 2, "name": "DP-2"}]
        lay = dict(self.LAYOUT, workspaces=self.LAYOUT["workspaces"] + [{"id": 5, "name": "", "monitor": "DP-9"}])
        steps = w.plan(lay, [], third, APPS)                              # DP-9 is not connected
        missing = [s for s in steps if s.kind == "monitor-missing"]
        self.assertEqual(len(missing), 1)
        self.assertIn("using eDP-1", missing[0].detail)
        five = next(s for s in steps if s.kind == "name" and s.workspace == 5)
        self.assertIn('monitor = "eDP-1"', five.lua[0])
        web = next(s for s in steps if s.kind == "name" and s.workspace == 2)
        self.assertIn('monitor = "HDMI-A-1"', web.lua[0])
        self.assertIn('hl.dsp.workspace.rename({ workspace = 2, name = "Web" })', web.lua[-1])

    def test_two_windows_of_one_app(self):
        lay = {"version": 1, "workspaces": [], "windows": [{"app": "kitty.desktop", "workspace": 1},
                                                           {"app": "kitty.desktop", "workspace": 3}]}
        steps = w.plan(lay, CLIENTS[:1], MONITORS, APPS)                  # one kitty is open
        self.assertEqual([(s.kind, s.workspace) for s in steps], [("already-open", 1), ("launch", 3)])

    def test_one_monitor_needs_no_monitor_rules(self):
        steps = w.plan(self.LAYOUT, [], MONITORS[:1], APPS)
        self.assertFalse(any("monitor =" in lua for s in steps for lua in s.lua))

    def test_a_tampered_file_cannot_run_anything(self):
        bad = {"version": 1, "workspaces": [{"id": 1, "name": 'x" }) hl.exec_cmd("rm -rf ~") --'}],
               "windows": [{"app": "$(reboot).desktop", "workspace": 1},
                           {"app": "kitty.desktop", "workspace": "1; reboot"}]}
        steps = w.plan(bad, [], MONITORS, APPS)
        self.assertTrue(all(s.kind == "invalid" for s in steps), [s.kind for s in steps])
        self.assertFalse(any(s.lua for s in steps))

    def test_waiting_for_windows(self):
        steps = w.plan(self.LAYOUT, [], MONITORS, APPS)
        sent, state = [], {"t": 0.0, "clients": []}

        def run(cmd, **_):
            sent.append(cmd)
            if cmd[1] == "eval" and "firefox" in cmd[2]:          # firefox opens a window; others never do
                state["clients"].append({"address": "0xf", "class": "firefox", "workspace": {"id": 2}})
            return subprocess.CompletedProcess(cmd, 0, "", "")

        def sleep(s):
            state["t"] += s
        w.run_plan(steps, run=run, clients=lambda: list(state["clients"]), sleep=sleep, wait=2,
                   now=lambda: state["t"])
        res = {s.app: s.result for s in steps if s.kind == "launch"}
        self.assertEqual(res["firefox.desktop"], "placed")
        self.assertEqual(res["kitty.desktop"], "no-window")
        self.assertTrue(all(c[:2] == ["hyprctl", "eval"] for c in sent))         # only exec and rules
        self.assertFalse(any("close" in c[2] or "window.move" in c[2] for c in sent))
        self.assertTrue(any("opened no window" in line for line in w.report(steps)))


def tearDownModule():
    shutil.rmtree(TMP, True)


if __name__ == "__main__":
    unittest.main()
