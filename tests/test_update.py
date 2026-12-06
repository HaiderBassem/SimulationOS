"""simos-update: the snapshot it names, and the firmware step.

The real script runs with the repository's common.sh and stub commands:
pacman, sudo, snapper, findmnt and fwupdmgr are fakes driven by the
environment; answers to its questions come on stdin.
"""
import json
import os
import stat
import subprocess
import tempfile
import unittest

from helpers import BIN, LIB

LOGGER = '#!/bin/bash\necho "$(basename "$0") $*" >> "$STUBLOG"\n'
STUBS = {
    "checkupdates": '#!/bin/bash\n[ -s "$UPDATES" ] && cat "$UPDATES"\n',
    "curl": "#!/bin/sh\nexit 1\n",
    "pacman-conf": "#!/bin/sh\nexit 0\n",
    "pacman": '#!/bin/bash\necho "pacman $*" >> "$STUBLOG"\nexit 0\n',
    "findmnt": '#!/bin/sh\necho "$FS"\n',
    "snapper": '#!/bin/bash\necho "snapper $*" >> "$STUBLOG"\ncat "$SNAPS"\n',
    # pacman -Syu through sudo: snap-pac's "pre" snapshot appears, when $NEW_PRE is set.
    "sudo": r'''#!/bin/bash
echo "sudo $*" >> "$STUBLOG"
if [ "$1 $2" = "pacman -Syu" ]; then
    [ -n "${NEW_PRE:-}" ] && python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p))
d["root"].append({"number": int(sys.argv[2]), "type": "pre"}); json.dump(d, open(p, "w"))' "$SNAPS" "$NEW_PRE"
    exit "${SYU_RC:-0}"
fi
exit 0
''',
    "fwupdmgr": r'''#!/bin/bash
echo "fwupdmgr $*" >> "$STUBLOG"
case "$1" in
    get-updates) [ -n "${FW_OUT:-}" ] && echo "$FW_OUT"; exit "${FW_RC:-2}" ;;
    update) exit "${FW_UPDATE_RC:-0}" ;;
esac
exit 0
''',
}
LOGGED = ["paccache", "pkill", "notify-send"]


class Update(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="simos-update-")
        stubs = os.path.join(self.dir, "bin")
        os.mkdir(stubs)
        for name, body in {**{n: LOGGER for n in LOGGED}, **STUBS}.items():
            path = os.path.join(stubs, name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, stat.S_IRWXU)
        with open(os.path.join(BIN, "simos-update")) as f:
            script = f.read().replace("/usr/lib/simulationos/common.sh", os.path.join(LIB, "common.sh"))
        self.script = os.path.join(self.dir, "simos-update")
        with open(self.script, "w") as f:
            f.write(script)
        self.stublog = os.path.join(self.dir, "log")
        self.snaps = os.path.join(self.dir, "snaps.json")
        self.updates = os.path.join(self.dir, "updates")
        with open(self.snaps, "w") as f:
            json.dump({"root": [{"number": 0, "type": "single"}, {"number": 3, "type": "pre"},
                                {"number": 4, "type": "post"}]}, f)
        with open(self.updates, "w") as f:
            f.write("firefox 140.0-1 -> 140.1-1\n")
        home = os.path.join(self.dir, "home")
        os.mkdir(home)
        self.env = dict(os.environ, PATH=stubs + ":/usr/bin:/bin", STUBLOG=self.stublog, SNAPS=self.snaps,
                        UPDATES=self.updates, FS="btrfs", HOME=home,
                        XDG_STATE_HOME=os.path.join(home, "state"), XDG_RUNTIME_DIR=os.path.join(home, "run"))

    def tearDown(self):
        subprocess.run(["rm", "-r", "--", self.dir], check=False)

    def update(self, stdin="", rc=0, **env):
        p = subprocess.run(["bash", self.script, "_update"], input=stdin, capture_output=True, text=True,
                           env={**self.env, **env}, timeout=60)
        self.assertEqual(p.returncode, rc, p.stdout + p.stderr)
        log = ""
        if os.path.exists(self.stublog):
            with open(self.stublog) as f:
                log = f.read()
        return p.stdout, log

    # ── the snapshot to go back to
    def test_names_the_new_snapshot(self):
        out, _ = self.update(NEW_PRE="5")
        self.assertIn("simos snapshots restore 5", out)
        self.assertNotIn("simos-update undo", out)

    def test_no_new_snapshot_falls_back_to_undo(self):
        # snap-pac missing or failed: an older "pre" snapshot is not this update's.
        out, _ = self.update()
        self.assertNotIn("snapshots restore", out)
        self.assertIn("simos-update undo", out)

    def test_ext4_never_asks_snapper(self):
        out, log = self.update(FS="ext4")
        self.assertNotIn("snapper", log)
        self.assertIn("simos-update undo", out)

    def test_failed_package_update_stops_before_firmware(self):
        out, log = self.update(rc=1, SYU_RC="1", NEW_PRE="5")
        self.assertIn("did not finish", out)
        self.assertNotIn("fwupdmgr", log)

    # ── firmware
    def test_firmware_nothing_to_do(self):
        out, log = self.update(FW_RC="2")
        self.assertIn("Firmware is up to date", out)
        self.assertNotIn("fwupdmgr update", log)

    def test_firmware_declined(self):
        out, log = self.update("n\n", FW_RC="0", FW_OUT="UEFI dbx: 371 -> 400")
        self.assertIn("UEFI dbx", out)
        self.assertIn("Firmware left as it is", out)
        self.assertNotIn("fwupdmgr update", log)

    def test_firmware_accepted_never_reboots_by_itself(self):
        out, log = self.update("y\n", FW_RC="0", FW_OUT="UEFI dbx: 371 -> 400")
        self.assertRegex(log, r"fwupdmgr update .*--no-reboot-check")
        self.assertIn("Firmware updated", out)

    def test_firmware_failure_is_not_fatal(self):
        out, _ = self.update("y\n", FW_RC="0", FW_OUT="UEFI dbx: 371 -> 400", FW_UPDATE_RC="1", NEW_PRE="5")
        self.assertIn("did not finish", out)
        self.assertIn("simos snapshots restore 5", out)

    def test_firmware_check_error_is_reported(self):
        out, _ = self.update(FW_RC="1", FW_OUT="Failed to connect to daemon")
        self.assertIn("Could not check the firmware: Failed to connect to daemon", out)

    def test_firmware_checked_when_packages_are_current(self):
        open(self.updates, "w").close()
        out, log = self.update(FW_RC="2")
        self.assertIn("All packages are up to date", out)
        self.assertIn("fwupdmgr get-updates", log)
        self.assertNotIn("pacman -Syu", log)


if __name__ == "__main__":
    unittest.main()
