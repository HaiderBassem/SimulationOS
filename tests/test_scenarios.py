"""Scenarios: shipped examples, plan before apply, leave puts back what changed."""
import json
import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest

from helpers import BIN, REPO
from simos import focus, scenarios, workspaces

ETC = os.path.join(REPO, "airootfs", "etc", "xdg", "simulationos")
PROFILES = focus.load(os.path.join(ETC, "focus-profiles.conf"), "/nonexistent")[0]
APPS = {i: workspaces.App(i, i[:-8]) for i in ("kitty.desktop", "firefox.desktop", "nvim.desktop")}
MONITORS = [{"id": 0, "name": "eDP-1", "focused": True}]


class Load(unittest.TestCase):
    def test_shipped_examples(self):
        found, problems = scenarios.load(os.path.join(ETC, "scenarios.conf"), "/nonexistent", PROFILES)
        self.assertEqual(problems, [])
        self.assertEqual(list(found), ["backend", "frontend", "writing", "sysadmin"])
        self.assertEqual(found["backend"].windows, [(1, "kitty.desktop"), (1, "kitty.desktop"), (2, "firefox.desktop")])
        for s in found.values():
            self.assertTrue(s.about, s.id)

    def test_search_has_every_shipped_scenario(self):
        menu = subprocess.run(["bash", os.path.join(BIN, "simos-menu"), "--actions"], capture_output=True,
                              text=True, timeout=5).stdout
        found = scenarios.load(os.path.join(ETC, "scenarios.conf"), "/nonexistent", PROFILES)[0]
        for sid, s in found.items():
            self.assertIn(f"Scenario: {s.name}\tsimos-scenario apply {sid}\t", menu)

    def test_bad_values(self):
        with tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False) as f:
            f.write(textwrap.dedent("""
                [x]
                windows = 1:kitty 99:firefox 2:$(reboot) nope
                install = code rm\\ -rf
                focus = party
                mode = disco
                """))
        self.addCleanup(os.unlink, f.name)
        found, problems = scenarios.load("/nonexistent", f.name, PROFILES)
        x = found["x"]
        self.assertEqual((x.windows, x.install, x.focus, x.mode), ([(1, "kitty.desktop")], ["code"], "", "keep"))
        self.assertEqual(len(problems), 7)        # 3 windows, 2 packages ("rm\\" and "-rf"), focus, mode


class Plan(unittest.TestCase):
    def scenario(self, **kw):
        base = dict(id="t", name="T", windows=[(1, "kitty.desktop"), (2, "code.desktop")], install=["code"],
                    focus="coding", mode="focus")
        base.update(kw)
        return scenarios.Scenario(**base)

    def test_install_is_offered_only_for_a_missing_app(self):
        p = scenarios.plan(self.scenario(), [], MONITORS, APPS)
        self.assertEqual(p.install, ["code"])
        self.assertIn("sudo pacman -S --needed code", "\n".join(p.lines()))
        p = scenarios.plan(self.scenario(windows=[(1, "kitty.desktop")]), [], MONITORS, APPS)
        self.assertEqual(p.install, [])

    def test_mode_already_set_or_keep_changes_nothing(self):
        self.assertEqual(scenarios.plan(self.scenario(), [], MONITORS, APPS, current_mode="focus").mode, "")
        self.assertEqual(scenarios.plan(self.scenario(mode="keep"), [], MONITORS, APPS).mode, "")
        self.assertEqual(scenarios.plan(self.scenario(), [], MONITORS, APPS, current_mode="cosy").mode, "focus")


STUB = """#!/bin/bash
echo "$(basename "$0") $*" >> "$LOG"
case "$(basename "$0") $1" in
    "hyprctl clients") echo '[{"address":"0x1","class":"kitty","workspace":{"id":1}},{"address":"0x2","class":"kitty","workspace":{"id":1}},{"address":"0x3","class":"firefox","workspace":{"id":2}}]' ;;
    "hyprctl monitors") echo '[{"id":0,"name":"eDP-1","focused":true}]' ;;
esac
exit 0
"""


class ApplyAndLeave(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="simos-scenario-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        stubs = os.path.join(self.dir, "bin")
        os.makedirs(stubs)
        for name in ("hyprctl", "simos-focus", "simos-mode"):
            with open(os.path.join(stubs, name), "w") as f:
                f.write(STUB)
            os.chmod(os.path.join(stubs, name), 0o755)
        with open(os.path.join(stubs, "simos"), "w") as f:
            f.write(f'#!/bin/sh\nexec python3 -B {os.path.join(BIN, "simos")} "$@"\n')
        os.chmod(os.path.join(stubs, "simos"), 0o755)
        apps = os.path.join(self.dir, "share", "applications")
        os.makedirs(apps)
        for app in ("kitty", "firefox"):
            with open(os.path.join(apps, app + ".desktop"), "w") as f:
                f.write(f"[Desktop Entry]\nType=Application\nName={app}\nExec={app}\n")
        os.makedirs(os.path.join(self.dir, "state", "simulationos"))
        with open(os.path.join(self.dir, "state", "simulationos", "mode"), "w") as f:
            f.write("glass\n")
        with open(os.path.join(self.dir, "scenarios.conf"), "w") as f:
            f.write("[backend]\nwindows = 1:kitty 1:kitty 2:firefox\nfocus = coding\nmode = cosy\n")
        self.log = os.path.join(self.dir, "log")
        self.env = dict(os.environ, PATH=stubs + ":/usr/bin:/bin", LOG=self.log, HOME=self.dir,
                        XDG_DATA_HOME=os.path.join(self.dir, "share"), XDG_DATA_DIRS="/nonexistent",
                        XDG_RUNTIME_DIR=os.path.join(self.dir, "run"), XDG_STATE_HOME=os.path.join(self.dir, "state"),
                        XDG_CONFIG_HOME=os.path.join(self.dir, "config"),
                        SIMOS_SCENARIOS=os.path.join(self.dir, "scenarios.conf"),
                        SIMOS_FOCUS_PROFILES=os.path.join(ETC, "focus-profiles.conf"), PYTHONDONTWRITEBYTECODE="1")

    def simos(self, *args):
        open(self.log, "w").close()
        r = subprocess.run([os.path.join(BIN, "simos"), "scenario", *args], env=self.env,
                           capture_output=True, text=True, timeout=30)
        with open(self.log) as f:
            return r, f.read().splitlines()

    def test_without_yes_nothing_changes(self):
        r, calls = self.simos("apply", "backend")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("would", r.stdout)
        self.assertFalse(any(c.startswith(("simos-focus", "simos-mode", "hyprctl eval")) for c in calls))

    def test_apply_then_leave(self):
        r, calls = self.simos("apply", "backend", "--yes")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("simos-focus profile coding", calls)
        self.assertIn("simos-mode cosy", calls)
        self.assertFalse(any(c.startswith("hyprctl eval") for c in calls))     # every window was already open
        with open(os.path.join(self.dir, "run", "simulationos", "scenario.json")) as f:
            self.assertEqual(json.load(f)["mode_before"], "glass")

        r, calls = self.simos("leave")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(calls, ["simos-focus stop", "simos-mode glass"])        # and nothing closed
        self.assertFalse(os.path.exists(os.path.join(self.dir, "run", "simulationos", "scenario.json")))


if __name__ == "__main__":
    unittest.main()
