"""simos-admin: the root boundary refuses everything it was not built for."""
import os
import re
import subprocess
import unittest
from unittest import mock

import helpers
from simos import admin   # before the script, so its "from simos import admin" gets this copy

POLICY = os.path.join(helpers.REPO, "airootfs", "usr", "share", "polkit-1", "actions",
                      "org.simulationos.admin.policy")


class FakeRun:
    """Records calls; `failed` is the set of units systemctl reports as failed."""

    def __init__(self, failed=()):
        self.failed, self.calls = set(failed), []

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0 if cmd[-1] in self.failed else 1)


class Verbs(unittest.TestCase):
    def test_restart_a_failed_unit(self):
        run = FakeRun(failed={"cups.service"})
        p = admin.plan(["restart-unit", "cups.service"], run)
        self.assertEqual(p.commands, [["/usr/bin/systemctl", "restart", "--", "cups.service"]])
        self.assertEqual(run.calls, [["/usr/bin/systemctl", "is-failed", "--quiet", "--", "cups.service"]])

    def test_instances_are_valid_unit_names(self):
        p = admin.plan(["restart-unit", "getty@tty2.service"], FakeRun(failed={"getty@tty2.service"}))
        self.assertEqual(p.args, ["getty@tty2.service"])

    def test_a_running_unit_is_not_restarted(self):
        # Restarting sddm while it runs would end the session: only failed units.
        with self.assertRaisesRegex(admin.Refused, "has not failed"):
            admin.plan(["restart-unit", "sddm.service"], FakeRun())

    def test_package_cache(self):
        p = admin.plan(["clean-package-cache", "2"], FakeRun())
        self.assertEqual(p.commands, [["/usr/bin/paccache", "-r", "-k", "2"]])

    def test_fixed_verbs(self):
        self.assertEqual(admin.plan(["enable-trim"]).commands,
                         [["/usr/bin/systemctl", "enable", "--now", "fstrim.timer"]])
        self.assertEqual(admin.plan(["enable-time-sync"]).commands,
                         [["/usr/bin/timedatectl", "set-ntp", "true"]])

    def test_wifi_country(self):
        self.assertEqual(admin.plan(["wifi-country", "IQ"]).commands,
                         [["/usr/lib/simulationos/wifi-country", "IQ"]])
        self.assertEqual(admin.plan(["wifi-country", "00"]).commands,
                         [["/usr/lib/simulationos/wifi-country", "00"]])

    def test_every_command_is_an_absolute_argv(self):
        run = FakeRun(failed={"a.service"})
        for argv in (["restart-unit", "a.service"], ["clean-package-cache", "1"], ["enable-trim"],
                     ["enable-time-sync"], ["wifi-country", "DE"]):
            for cmd in admin.plan(argv, run).commands:
                self.assertIsInstance(cmd, list)
                # Root-owned locations only: the system's binaries, or our own helpers.
                self.assertTrue(cmd[0].startswith(("/usr/bin/", "/usr/lib/simulationos/")), cmd)


class Refusals(unittest.TestCase):
    def refused(self, argv, run=None):
        run = run or FakeRun(failed={a for a in argv[1:]})     # "failed" so only validation can refuse
        with self.assertRaises(admin.Refused, msg=argv):
            admin.plan(argv, run)
        return run

    def test_unknown_and_missing_verbs(self):
        for argv in ([], ["rm"], ["bash"], ["RESTART-UNIT", "a.service"], ["restart_unit", "a.service"],
                     ["../restart-unit"], ["restart-unit "], [""]):
            self.refused(argv)

    def test_wrong_argument_counts(self):
        for argv in (["restart-unit"], ["restart-unit", "a.service", "b.service"], ["enable-trim", "x"],
                     ["enable-time-sync", "--now"], ["clean-package-cache"], ["clean-package-cache", "1", "2"]):
            self.refused(argv)

    def test_snapshot_restore(self):
        p = admin.plan(["snapshot-restore", "12"])
        self.assertEqual(p.commands, [["/usr/lib/simulationos/snapshot-restore", "12"]])
        for argv in (["snapshot-restore"], ["snapshot-restore", "0"], ["snapshot-restore", "01"],
                     ["snapshot-restore", "-1"], ["snapshot-restore", "1234567"], ["snapshot-restore", "1", "2"],
                     ["snapshot-restore", "1;reboot"], ["snapshot-restore", "../1"], ["snapshot-restore", "--help"],
                     ["snapshot-restore", "1 "], ["snapshot-restore", "１"]):
            self.refused(argv)

    def test_injection_attempts_never_reach_systemctl(self):
        hostile = ["a.service; rm -rf /", "a.service && reboot", "$(reboot).service", "`id`.service",
                   "a.service|sh", "--force", "-a.service", "--now.service", "a.service\nb.service",
                   "a.service\0", "../../etc/passwd", "/etc/systemd/system/a.service", "a b.service",
                   "a\\x2d.service", "a.target", "a.service.sh", "*.service", "~root.service", ".service",
                   "a" * 300 + ".service", "ａ.service"]
        for unit in hostile:
            run = self.refused(["restart-unit", unit])
            self.assertEqual(run.calls, [], unit)        # refused before anything ran

    def test_wifi_country_codes(self):
        for cc in ("iq", "IRQ", "I", "", "0", "000", "I Q", "IQ;", "--help", "-IQ", "../IQ", "ＩＱ", "Iq",
                   "$(id)", "IQ\n", "01"):
            self.refused(["wifi-country", cc])
        for argv in (["wifi-country"], ["wifi-country", "IQ", "DE"]):
            self.refused(argv)

    def test_keep_must_be_a_small_number(self):
        for keep in ("0", "6", "10", "-1", "1.5", "one", "", " 1", "1;", "٣", "１"):
            self.refused(["clean-package-cache", keep])

    def test_refusal_messages_do_not_echo_input(self):
        try:
            admin.plan(["restart-unit", "evil; payload.service"], FakeRun())
        except admin.Refused as e:
            self.assertNotIn("payload", str(e))


class Policy(unittest.TestCase):
    def test_each_verb_has_its_own_polkit_action(self):
        with open(POLICY) as f:
            text = f.read()
        ids = dict(re.findall(r'<action id="([^"]+)">.*?exec\.argv1">([^<]+)<', text, re.S))
        self.assertEqual({v: a for v, (_, a) in admin.VERBS.items()}, {argv1: aid for aid, argv1 in ids.items()})
        self.assertEqual(text.count("exec.path\">/usr/local/bin/simos-admin<"), len(admin.VERBS))
        self.assertNotIn("<allow_any>yes", text)
        self.assertNotIn("<allow_active>yes", text)


class Program(unittest.TestCase):
    """The executable: root only, logs, runs the plan without a shell."""

    @classmethod
    def setUpClass(cls):
        cls.prog = helpers.load_script("simos-admin")

    def run_main(self, argv, euid=0, run_rc=0, env=None):
        logs, calls = [], []

        def fake_run(cmd, **kw):
            calls.append((cmd, kw))
            return subprocess.CompletedProcess(cmd, run_rc)
        with mock.patch.object(self.prog.os, "geteuid", return_value=euid), \
             mock.patch.object(self.prog.syslog, "syslog", side_effect=lambda *a: logs.append(a[-1])), \
             mock.patch.object(self.prog.syslog, "openlog"), \
             mock.patch.object(self.prog.os, "access", return_value=True), \
             mock.patch.object(self.prog.subprocess, "run", side_effect=fake_run), \
             mock.patch.dict(self.prog.os.environ, env or {"PKEXEC_UID": "1000"}), \
             mock.patch("sys.stderr"):
            rc = self.prog.main(argv)
        return rc, logs, calls

    def test_not_root_is_refused(self):
        rc, logs, calls = self.run_main(["enable-trim"], euid=1000)
        self.assertEqual((rc, calls), (2, []))

    def test_runs_the_plan_without_a_shell(self):
        rc, logs, calls = self.run_main(["enable-trim"])
        self.assertEqual(rc, 0)
        cmd, kw = calls[0]
        self.assertEqual(cmd, ["/usr/bin/systemctl", "enable", "--now", "fstrim.timer"])
        self.assertNotIn("shell", kw)
        self.assertEqual(kw["env"], {"PATH": "/usr/bin", "LANG": "C.UTF-8"})
        self.assertTrue(any("enable-trim" in m and "uid 1000" in m for m in logs))

    def test_refused_input_is_not_written_to_the_journal(self):
        rc, logs, calls = self.run_main(["secret-verb-with-data", "x"])
        self.assertEqual((rc, calls), (2, []))
        self.assertFalse(any("secret" in m for m in logs))
        self.assertTrue(any(m.startswith("refused ? ") for m in logs))

    def test_failure_is_reported(self):
        rc, logs, calls = self.run_main(["enable-time-sync"], run_rc=4)
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
