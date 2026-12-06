"""Health checks: each finding must rest on evidence, and claim no more than
the evidence shows."""
import os
import time
import unittest
from types import SimpleNamespace

from helpers import LIB  # noqa: F401
from simos import diagnose as d
from simos import system as s


def snapshot(mem_some60=0.0, mem_full10=0.0, cpu_some60=0.0, io_full60=0.0, disks=(), temps=(),
             batteries=(), apps=()):
    P = s.Pressure
    gib = 1024 ** 3
    return s.Snapshot(
        time=0, cpu=s.Cpu("cpu", 8, 50.0, [50.0] * 8, 2000, [4.0, 3.0, 2.0], P("cpu", some60=cpu_some60)),
        memory=s.Memory(16 * gib, 2 * gib, 14 * gib, gib, 8 * gib, 2 * gib, True,
                        P("memory", some60=mem_some60, full10=mem_full10)),
        io_pressure=P("io", full60=io_full60), temperatures=list(temps), disks=list(disks),
        power=s.Power(True, list(batteries), None), gpus=[], network={}, apps=list(apps))


BIG = s.App("firefox", 42, [42, 43], 6 * 1024 ** 3, percent=80.0)


class Memory(unittest.TestCase):
    def test_calm_machine_has_no_findings(self):
        found = [f for f in d.findings(snapshot(apps=[BIG]), units=False) if not f.id.startswith("gpu-")]  # host-dependent
        self.assertEqual(found, [])
        self.assertEqual(d.verdict([])[0], "ok")

    def test_pressure_warns_and_names_the_largest_app_as_likely_only(self):
        f = d.check_memory(snapshot(mem_some60=15, apps=[BIG]))[0]
        self.assertEqual((f.id, f.severity, f.confidence), ("memory-pressure", d.WARNING, d.LIKELY))
        self.assertIn("firefox", f.cause)
        self.assertTrue(any("/proc/pressure/memory" in e for e in f.evidence))
        self.assertEqual(f.actions[0].command, ["simos-center", "--end", "42"])

    def test_never_offers_to_end_the_desktop(self):
        desk = s.App(s.DESKTOP_NAME, 7, [7], 9 * 1024 ** 3, kind="desktop")
        f = d.check_memory(snapshot(mem_some60=15, apps=[desk]))[0]
        self.assertEqual(f.actions, [])

    def test_without_apps_it_is_only_an_observation(self):
        f = d.check_memory(snapshot(mem_some60=15))[0]
        self.assertEqual(f.confidence, d.OBSERVED)
        self.assertIsNone(f.cause)

    def test_thrashing_is_a_problem(self):
        f = d.check_memory(snapshot(mem_full10=8, apps=[BIG]))[0]
        self.assertEqual(f.severity, d.PROBLEM)
        self.assertEqual(d.verdict([f]), (d.PROBLEM, f.title))


class Cpu(unittest.TestCase):
    def test_overload_names_the_busiest_app(self):
        f = d.check_cpu(snapshot(cpu_some60=70, apps=[BIG]))[0]
        self.assertIn("firefox", f.cause)

    def test_below_threshold_is_quiet(self):
        self.assertEqual(d.check_cpu(snapshot(cpu_some60=30)), [])


class Disks(unittest.TestCase):
    def disk(self, free_gib, total_gib=100, mount="/"):
        return s.Disk(mount, "/dev/x", "ext4", total_gib * 1024 ** 3, free_gib * 1024 ** 3)

    def test_levels(self):
        self.assertEqual(d.check_disks(snapshot(disks=[self.disk(50)])), [])
        self.assertEqual(d.check_disks(snapshot(disks=[self.disk(8)]))[0].severity, d.WARNING)
        self.assertEqual(d.check_disks(snapshot(disks=[self.disk(2)]))[0].severity, d.PROBLEM)
        # a small disk with little space is a problem even above 3 %
        self.assertEqual(d.check_disks(snapshot(disks=[self.disk(1, 20)]))[0].severity, d.PROBLEM)

    def test_root_offers_cache_cleanup_as_an_admin_action(self):
        f = d.check_disks(snapshot(disks=[self.disk(2)]))[0]
        admin = [a for a in f.actions if a.needs_admin]
        self.assertEqual(len(admin), 1)
        self.assertEqual(admin[0].command, ["pkexec", "/usr/local/bin/simos-admin", "clean-package-cache", "1"])

    def test_actions_are_argv_never_shell_strings(self):
        f = d.check_disks(snapshot(disks=[self.disk(2, mount="/home/a b")]))[0]
        for a in f.actions:
            self.assertIsInstance(a.command, list)
        self.assertIn("/home/a b", f.actions[0].command)


class Hardware(unittest.TestCase):
    def test_hot_cpu(self):
        hot = s.Temperature("coretemp: Package id 0", 97.0, high=100.0, critical=100.0)
        self.assertEqual(d.check_temperature(snapshot(temps=[hot]))[0].id, "cpu-hot")
        warm = s.Temperature("coretemp: Package id 0", 80.0, high=100.0)
        self.assertEqual(d.check_temperature(snapshot(temps=[warm])), [])

    def test_worn_battery_is_information_not_alarm(self):
        b = s.Battery("BAT0", 80, "Discharging", 55, 10.0, 2.0)
        f = d.check_battery(snapshot(batteries=[b]))[0]
        self.assertEqual((f.severity, f.confidence), (d.INFO, d.VERIFIED))
        self.assertEqual(d.verdict([f])[0], "ok")


class FailedUnits(unittest.TestCase):
    def test_system_unit_restart_needs_admin_user_unit_does_not(self):
        def fake_run(cmd, **_):
            units = '[{"unit":"bad.service","active":"failed","sub":"failed","description":"Bad"}]'
            return SimpleNamespace(stdout=units)
        found = d.failed_units(run=fake_run)
        system_f, user_f = found
        restart = next(a for a in system_f.actions if a.label == "Restart it")
        self.assertTrue(restart.needs_admin)
        # root goes through simos-admin, never sudo or a shell
        self.assertEqual(restart.command, ["pkexec", "/usr/local/bin/simos-admin", "restart-unit", "bad.service"])
        self.assertFalse(next(a for a in user_f.actions if a.label == "Restart it").needs_admin)
        self.assertEqual(system_f.confidence, d.VERIFIED)



def runner(out, rc=0):
    def run(cmd, **_):
        return SimpleNamespace(returncode=rc, stdout=out)
    return run


class Crashes(unittest.TestCase):
    # recorded from coredumpctl list --json=short (times in microseconds)
    DUMPS = [{"time": 1796403409540732, "pid": 876, "uid": 1000, "sig": 6, "exe": "/usr/bin/mako"},
             {"time": 1796403636575895, "pid": 136323, "uid": 1000, "sig": 6, "exe": "/usr/bin/mako"},
             {"time": 1796403897683718, "pid": 142974, "uid": 1000, "sig": 6, "exe": "/usr/bin/mako"},
             {"time": 1796417038189550, "pid": 9, "uid": 999, "sig": 11, "exe": "/usr/bin/postgres"}]
    LAST_MAKO = 1796403897.683718

    def test_crashes_that_stopped_are_information(self):
        import json
        # Fixed by an update: three crashes on record, none for two days.
        f = d.check_crashes(runner(json.dumps(self.DUMPS)), now=self.LAST_MAKO + 48 * 3600,
                            since=lambda exe: None)[0]
        self.assertEqual(f.severity, d.INFO)
        self.assertEqual(f.title, "mako crashed 3 times in 3 days, but not in the last 48 hours")

    def test_running_since_the_last_crash_is_information(self):
        import json
        # Crashed this morning, restarted after the fix, running for 12 hours.
        f = d.check_crashes(runner(json.dumps(self.DUMPS)), now=self.LAST_MAKO + 14 * 3600,
                            since=lambda exe: self.LAST_MAKO + 2 * 3600 if exe == "/usr/bin/mako" else None)[0]
        self.assertEqual(f.severity, d.INFO)
        self.assertEqual(f.title, "mako crashed 3 times in 3 days; it has run without crashing for 12 hours since")

    def test_running_but_started_before_the_last_crash_still_warns(self):
        import json
        f = d.check_crashes(runner(json.dumps(self.DUMPS)), now=self.LAST_MAKO + 600,
                            since=lambda exe: self.LAST_MAKO - 3600)[0]
        self.assertEqual(f.severity, d.WARNING)

    def test_running_since_reads_proc(self):
        import sys
        # This test's own interpreter: started before now, after boot.
        t = d.running_since(os.path.realpath(sys.executable))
        self.assertIsNotNone(t)
        self.assertLess(t, time.time() + 1)
        self.assertIsNone(d.running_since("/nonexistent/program"))

    def test_a_program_crashing_repeatedly_is_a_warning(self):
        import json
        f = d.check_crashes(runner(json.dumps(self.DUMPS)), now=self.LAST_MAKO + 600,
                            since=lambda exe: None)[0]
        self.assertEqual((f.severity, f.confidence), (d.WARNING, d.VERIFIED))
        self.assertEqual(f.title, "mako keeps crashing (3 times in 3 days)")
        self.assertIn("SIGABRT", f.evidence[0])
        self.assertIn("SIGSEGV", f.evidence[1])
        self.assertEqual(f.actions[0].command[-2:], ["info", "142974"])       # the latest mako crash

    def test_a_single_crash_is_information(self):
        import json
        f = d.check_crashes(runner(json.dumps(self.DUMPS[3:])))[0]
        self.assertEqual(f.severity, d.INFO)

    def test_no_crashes(self):
        self.assertEqual(d.check_crashes(runner("", rc=1)), [])               # "No coredumps found"

    def test_no_coredumpctl(self):
        def run(cmd, **_):
            raise FileNotFoundError
        self.assertEqual(d.check_crashes(run), [])


class BootErrors(unittest.TestCase):
    SUDO = '{"PRIORITY":"2","SYSLOG_FACILITY":"10","SYSLOG_IDENTIFIER":"sudo","MESSAGE":"pam_unix(sudo:auth): auth could not identify password"}'
    KERNEL = '{"PRIORITY":"2","SYSLOG_FACILITY":"0","MESSAGE":"mce: [Hardware Error]: Machine check events logged"}'

    def test_a_mistyped_password_is_not_a_system_fault(self):
        self.assertEqual(d.check_boot_errors(runner(self.SUDO + "\n")), [])

    def test_a_crash_is_reported_once_by_the_crash_check(self):
        dump = '{"PRIORITY":"2","SYSLOG_IDENTIFIER":"systemd-coredump","MESSAGE":"Process 1 (firefox) dumped core.\\n\\nStack trace:\\n#0 ..."}'
        self.assertEqual(d.check_boot_errors(runner(dump + "\n")), [])

    def test_only_the_first_line_of_a_message(self):
        multi = '{"PRIORITY":"2","SYSLOG_FACILITY":"0","MESSAGE":"first line\\nsecond line"}'
        self.assertEqual(d.check_boot_errors(runner(multi + "\n"))[0].evidence, ["kernel: first line"])

    def test_critical_kernel_message(self):
        f = d.check_boot_errors(runner(self.SUDO + "\n" + self.KERNEL + "\n"))[0]
        self.assertEqual((f.severity, f.title), (d.WARNING, "1 critical message since this boot"))
        self.assertIn("Machine check", f.evidence[0])


class GpuDriver(unittest.TestCase):
    def tree(self, nvidia_driver):
        import os, tempfile, shutil
        root = tempfile.mkdtemp(prefix="simos-gpu-test-")
        self.addCleanup(shutil.rmtree, root, True)
        for dev, cls, vendor, drv in (("0000:00:02.0", "0x030000", "0x8086", "i915"),
                                      ("0000:01:00.0", "0x030200", "0x10de", nvidia_driver),
                                      ("0000:00:1f.3", "0x040380", "0x8086", None),        # audio, no driver: ignored
                                      ("0000:00:03.0", "0x030000", "0x1d0f", None)):       # a cloud VM's display: ignored
            p = os.path.join(root, "sys", "bus", "pci", "devices", dev)
            os.makedirs(p)
            for name, value in (("class", cls), ("vendor", vendor)):
                with open(os.path.join(p, name), "w") as f:
                    f.write(value + "\n")
            if drv:
                os.symlink("../../../bus/pci/drivers/" + drv, os.path.join(p, "driver"))
        return root

    def test_all_graphics_cards_have_drivers(self):
        self.assertEqual(d.check_gpu_driver(self.tree("nvidia")), [])

    def test_nvidia_without_a_driver(self):
        f = d.check_gpu_driver(self.tree(None))
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0].title, "The NVIDIA graphics card has no driver")
        self.assertEqual(f[0].actions[0].command, ["simos-welcome"])


if __name__ == "__main__":
    unittest.main()
