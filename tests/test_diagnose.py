"""Health checks: each finding must rest on evidence, and claim no more than
the evidence shows."""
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
        self.assertEqual(d.findings(snapshot(apps=[BIG]), units=False), [])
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


if __name__ == "__main__":
    unittest.main()
