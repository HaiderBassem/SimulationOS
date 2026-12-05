"""Focus profiles: parsed and validated in Python; simos-focus starts them and
puts back exactly what they changed. The desktop is replaced by stubs that
record each call (swaync-client, simos-mode, hyprctl, systemd, gtk-launch)."""
import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest

from helpers import BIN, LIB, REPO
from simos import focus

SHIPPED = os.path.join(REPO, "airootfs", "etc", "xdg", "simulationos", "focus-profiles.conf")


class Profiles(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="simos-focus-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, text):
        path = os.path.join(self.dir, "user.conf")
        with open(path, "w") as f:
            f.write(textwrap.dedent(text))
        return path

    def test_shipped_profiles(self):
        profiles, problems = focus.load(SHIPPED, os.path.join(self.dir, "none"))
        self.assertEqual(problems, [])
        self.assertEqual(list(profiles), ["deep-work", "coding", "reading", "meeting", "presenting"])
        for p in profiles.values():
            self.assertTrue(p.about, p.id)                    # each states what it changes

    def test_user_file_replaces_a_profile_and_adds_one(self):
        user = self.write("""
            [coding]
            minutes = 120
            workspace = 3
            open = kitty code-oss.desktop
            [gym]
            name = Gym
            minutes = 45
            dnd = keep
            """)
        profiles, problems = focus.load(SHIPPED, user)
        self.assertEqual(problems, [])
        c = profiles["coding"]
        self.assertEqual((c.minutes, c.workspace, c.open), (120, 3, ["kitty.desktop", "code-oss.desktop"]))
        self.assertIn("gym", profiles)

    def test_bad_values_fall_back_and_are_reported(self):
        user = self.write("""
            [x]
            minutes = 9999
            dnd = maybe
            mode = party
            workspace = 42
            open = --help $(reboot) kitty
            [Bad Name]
            minutes = 5
            """)
        profiles, problems = focus.load(SHIPPED, user)
        x = profiles["x"]
        self.assertEqual((x.minutes, x.dnd, x.mode, x.workspace, x.open), (25, "on", "keep", 0, ["kitty.desktop"]))
        self.assertEqual(len(problems), 7)                   # 4 values, 2 apps, 1 name
        self.assertNotIn("Bad Name", profiles)

    def test_search_has_every_shipped_profile(self):
        menu = subprocess.run(["bash", os.path.join(BIN, "simos-menu"), "--actions"], capture_output=True,
                              text=True, timeout=5).stdout
        commands = {line.split("\t")[1] for line in menu.splitlines() if "\t" in line}
        for pid, p in focus.load(SHIPPED, os.path.join(self.dir, "none"))[0].items():
            self.assertIn(f"simos-focus profile {pid}", commands)
            self.assertIn(f"Focus: {p.name}\t", menu)

    def test_lines_are_plain_key_value(self):
        p = focus.load(SHIPPED, os.path.join(self.dir, "none"))[0]["deep-work"]
        self.assertEqual(p.lines().splitlines()[:4], ["id=deep-work", "minutes=50", "dnd=on", "mode=focus"])


STUB = """#!/bin/bash
echo "$(basename "$0") $*" >> "$LOG"
case "$(basename "$0") $1" in
    "swaync-client -D") echo "${DND:-false}" ;;
    "hyprctl activeworkspace") echo '{"id": 2}' ;;
esac
exit 0
"""


@unittest.skipUnless(shutil.which("jq"), "jq not installed")
class Session(unittest.TestCase):
    """simos-focus profile NAME, then stop: only what it changed goes back."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="simos-focus-run-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        stubs = os.path.join(self.dir, "bin")
        os.makedirs(stubs)
        for name in ("swaync-client", "simos-mode", "hyprctl", "systemd-run", "systemctl", "gtk-launch",
                     "notify-send", "pw-play"):
            path = os.path.join(stubs, name)
            with open(path, "w") as f:
                f.write(STUB)
            os.chmod(path, 0o755)
        # simos from the repository
        with open(os.path.join(stubs, "simos"), "w") as f:
            f.write(f'#!/bin/sh\nexec python3 -B {os.path.join(BIN, "simos")} "$@"\n')
        os.chmod(os.path.join(stubs, "simos"), 0o755)
        # simos-focus, reading the repository's common.sh
        with open(os.path.join(BIN, "simos-focus")) as f:
            script = f.read().replace("/usr/lib/simulationos/common.sh", os.path.join(LIB, "common.sh"))
        self.focus = os.path.join(stubs, "simos-focus")
        with open(self.focus, "w") as f:
            f.write(script)
        os.chmod(self.focus, 0o755)
        self.log = os.path.join(self.dir, "log")
        self.state = os.path.join(self.dir, "state")
        os.makedirs(os.path.join(self.state, "simulationos"))
        with open(os.path.join(self.state, "simulationos", "mode"), "w") as f:
            f.write("glass\n")
        user = os.path.join(self.dir, "config", "simulationos")
        os.makedirs(user)
        with open(os.path.join(user, "focus-profiles.conf"), "w") as f:
            f.write("[deep-work]\nminutes = 50\ndnd = on\nmode = focus\nworkspace = 4\nopen = kitty\n")
        self.env = dict(os.environ, PATH=stubs + ":/usr/bin:/bin", LOG=self.log, HOME=self.dir,
                        XDG_RUNTIME_DIR=os.path.join(self.dir, "run"), XDG_STATE_HOME=self.state,
                        XDG_CONFIG_HOME=os.path.join(self.dir, "config"), SIMOS_FOCUS_PROFILES=SHIPPED,
                        SIMOS_SYSTEM_CONF=os.path.join(self.dir, "none"), PYTHONDONTWRITEBYTECODE="1")

    def run_focus(self, *args, dnd="false"):
        open(self.log, "w").close()
        env = dict(self.env, DND=dnd)
        r = subprocess.run([self.focus, *args], env=env, capture_output=True, text=True, timeout=20)
        with open(self.log) as f:
            return r, f.read().splitlines()

    def test_start_and_stop_put_back_only_what_changed(self):
        r, calls = self.run_focus("profile", "deep-work")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("simos-mode focus", calls)
        self.assertIn("hyprctl dispatch hl.dsp.focus({ workspace = 4 })", calls)
        self.assertIn("swaync-client -dn -sw", calls)
        self.assertIn("gtk-launch kitty.desktop", calls)
        with open(os.path.join(self.dir, "run", "simulationos", "focus")) as f:
            fields = f.read().split()
        self.assertEqual(fields[1:], ["50", "0", "deep-work", "glass", "2"])

        r, calls = self.run_focus("stop")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("simos-mode glass", calls)                                   # mode back
        self.assertIn("hyprctl dispatch hl.dsp.focus({ workspace = 2 })", calls)  # workspace back
        self.assertIn("swaync-client -df -sw", calls)                             # DND off again
        self.assertFalse(any(c.startswith(("hyprctl dispatch hl.dsp.window.close", "pkill", "kill")) for c in calls))

    def test_dnd_that_was_already_on_stays_on(self):
        self.run_focus("profile", "deep-work", dnd="true")
        _, calls = self.run_focus("stop")
        self.assertNotIn("swaync-client -df -sw", calls)

    def test_adding_time_keeps_what_to_restore(self):
        self.run_focus("profile", "deep-work")
        self.run_focus("add", "10")
        _, calls = self.run_focus("stop")
        self.assertIn("simos-mode glass", calls)

    def test_unknown_or_unsafe_profile_names(self):
        for name in ("nope", "../x", "$(id)"):
            r, calls = self.run_focus("profile", name)
            self.assertEqual(r.returncode, 2, name)
            self.assertFalse(any(c.startswith("simos-mode") for c in calls))


if __name__ == "__main__":
    unittest.main()
