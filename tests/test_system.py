"""Simulation Core: system readings against generated /proc and /sys trees."""
import atexit
import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace

from helpers import LIB  # noqa: F401  (puts the package on sys.path)
from simos import system

MEMINFO = """MemTotal:       16000000 kB
MemFree:         1000000 kB
MemAvailable:    6000000 kB
Cached:          3000000 kB
SReclaimable:     500000 kB
SwapTotal:       8000000 kB
SwapFree:        7000000 kB
"""
PSI = """some avg10=12.50 avg60=8.00 avg300=1.00 total=100
full avg10=6.00 avg60=2.00 avg300=0.10 total=50
"""


class Tree:
    """A throwaway root with only the files a test writes."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="simos-test-")
        atexit.register(shutil.rmtree, self.root, True)

    def write(self, path, text):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)

    def link(self, path, target):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        os.symlink(target, full)


class PressureAndMemory(unittest.TestCase):
    def setUp(self):
        self.t = Tree()
        self.t.write("/proc/meminfo", MEMINFO)
        self.t.write("/proc/pressure/memory", PSI)
        self.t.write("/proc/swaps", "Filename Type Size Used Priority\n/dev/zram0 partition 8000000 1000000 100\n")

    def test_pressure_parsed(self):
        p = system.pressure("memory", self.t.root)
        self.assertTrue(p.available)
        self.assertEqual((p.some10, p.some60, p.full10, p.full300), (12.5, 8.0, 6.0, 0.1))

    def test_missing_pressure_is_unavailable_not_zero_trouble(self):
        p = system.pressure("io", self.t.root)
        self.assertFalse(p.available)

    def test_memory_used_is_total_minus_available(self):
        m = system.memory(self.t.root)
        self.assertEqual(m.total, 16000000 * 1024)
        self.assertEqual(m.used, (16000000 - 6000000) * 1024)
        self.assertEqual(m.cached, 3500000 * 1024)
        self.assertEqual(m.swap_used, 1000000 * 1024)
        self.assertTrue(m.zram)
        self.assertAlmostEqual(m.used_percent, 62.5)


class Power(unittest.TestCase):
    def test_charge_style_battery(self):
        """MSI and others: charge_* in µAh and current_now in µA."""
        t = Tree()
        b = "/sys/class/power_supply/BAT1"
        for k, v in {"type": "Battery", "present": "1", "status": "Discharging", "capacity": "50",
                     "charge_now": "2000000", "charge_full": "4000000", "charge_full_design": "5000000",
                     "current_now": "1000000", "voltage_now": "12000000"}.items():
            t.write(f"{b}/{k}", v + "\n")
        t.write("/sys/class/power_supply/ADP1/type", "Mains\n")
        t.write("/sys/class/power_supply/ADP1/online", "0\n")
        p = system.power(t.root)
        self.assertFalse(p.on_ac)
        bat = p.batteries[0]
        self.assertEqual((bat.percent, bat.health, bat.watts, bat.hours_left), (50, 80, 12.0, 2.0))

    def test_energy_style_battery_charging(self):
        t = Tree()
        b = "/sys/class/power_supply/BAT0"
        for k, v in {"type": "Battery", "status": "Charging", "capacity": "25", "energy_now": "10000000",
                     "energy_full": "40000000", "energy_full_design": "40000000", "power_now": "15000000"}.items():
            t.write(f"{b}/{k}", v)
        bat = system.power(t.root).batteries[0]
        self.assertEqual((bat.health, bat.watts, bat.hours_left), (100, 15.0, 2.0))

    def test_desktop_without_battery(self):
        t = Tree()
        t.write("/sys/class/power_supply/AC/type", "Mains")
        t.write("/sys/class/power_supply/AC/online", "1")
        p = system.power(t.root)
        self.assertEqual(p.batteries, [])
        self.assertTrue(p.on_ac)


class Gpus(unittest.TestCase):
    def test_sleeping_nvidia_is_not_woken(self):
        t = Tree()
        dev = "/sys/class/drm/card0/device"
        t.write(f"{dev}/vendor", "0x10de\n")
        t.write(f"{dev}/power/runtime_status", "suspended\n")
        t.link(f"{dev}/driver", "../../../bus/pci/drivers/nvidia")
        t.write("/sys/class/drm/card1/device/vendor", "0x8086\n")
        t.write("/sys/class/drm/card1/device/power/runtime_status", "active\n")
        t.link("/sys/class/drm/card1/device/driver", "../../../bus/pci/drivers/i915")
        g = system.gpus(t.root)
        self.assertEqual([(x.vendor, x.driver, x.awake) for x in g],
                         [("NVIDIA", "nvidia", False), ("Intel", "i915", True)])
        self.assertIsNone(g[0].percent)


class Temperatures(unittest.TestCase):
    def test_cpu_package_comes_first(self):
        t = Tree()
        t.write("/sys/class/hwmon/hwmon0/name", "acpitz\n")
        t.write("/sys/class/hwmon/hwmon0/temp1_input", "40000\n")
        t.write("/sys/class/hwmon/hwmon1/name", "coretemp\n")
        t.write("/sys/class/hwmon/hwmon1/temp1_input", "71000\n")
        t.write("/sys/class/hwmon/hwmon1/temp1_label", "Package id 0\n")
        t.write("/sys/class/hwmon/hwmon1/temp1_max", "100000\n")
        temps = system.temperatures(t.root)
        self.assertEqual(temps[0].celsius, 71.0)
        self.assertEqual(temps[0].high, 100.0)
        self.assertIn("Package", temps[0].label)


class Disks(unittest.TestCase):
    def test_real_filesystems_once_per_device(self):
        t = Tree()
        t.write("/proc/self/mounts", "\n".join([
            "/dev/nvme0n1p2 / ext4 rw 0 0",
            "/dev/nvme0n1p1 /boot/efi vfat rw 0 0",
            "proc /proc proc rw 0 0",
            "tmpfs /tmp tmpfs rw 0 0",
            "/dev/sda1 /mnt/My\\040Data btrfs rw 0 0",
            "/dev/sda1 /mnt/again btrfs rw 0 0",
        ]))
        fake = lambda path: SimpleNamespace(f_blocks=100, f_frsize=4096, f_bavail=25)  # noqa: E731
        d = system.disks(t.root, stat=fake)
        self.assertEqual([x.mount for x in d], ["/", "/mnt/My Data"])
        self.assertAlmostEqual(d[0].used_percent, 75.0)


class Processes(unittest.TestCase):
    def proc(self, t, pid, ppid, name, ticks, mem_kb, cmd, uid=1000):
        stat = f"{pid} ({name}) S {ppid} " + " ".join(["0"] * 9) + f" {ticks} 0 0 0"
        t.write(f"/proc/{pid}/stat", stat)
        t.write(f"/proc/{pid}/status", f"Name:\t{name}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n"
                                       f"RssAnon:\t{mem_kb} kB\nRssShmem:\t0 kB\n")
        t.write(f"/proc/{pid}/cmdline", "\0".join(cmd) + "\0")

    def test_apps_group_a_program_with_its_children(self):
        t = Tree()
        self.proc(t, 1, 0, "systemd", 0, 0, ["/sbin/init"], uid=0)
        self.proc(t, 10, 1, "start-hyprland", 0, 1000, ["start-hyprland"])
        self.proc(t, 11, 10, "Hyprland", 0, 100000, ["Hyprland"])
        self.proc(t, 20, 11, "firefox", 0, 200000, ["/usr/lib/firefox/firefox"])
        self.proc(t, 21, 20, "Isolated Web Co", 0, 300000, ["/usr/lib/firefox/firefox", "-contentproc"])
        self.proc(t, 30, 11, "kitty", 0, 50000, ["kitty"])
        self.proc(t, 31, 30, "fish", 0, 10000, ["fish"])
        self.proc(t, 40, 11, "python3", 0, 9000, ["python3", "/home/u/bin/backup.py"])
        self.proc(t, 50, 1, "sshd", 0, 5000, ["sshd"], uid=0)
        apps = {a.name: a for a in system.apps(system._procs(t.root), uid=1000)}
        self.assertEqual(sorted(apps["firefox"].pids), [20, 21])
        self.assertEqual(apps["firefox"].memory, 500000 * 1024)
        self.assertEqual(sorted(apps["kitty"].pids), [30, 31])
        self.assertIn("backup.py", apps)                    # a script is named after the script
        self.assertIn(system.DESKTOP_NAME, apps)            # the compositor is "the desktop"
        self.assertNotIn("sshd", apps)                      # other users' processes are not yours

    def test_services_and_desktop_parts_are_never_apps(self):
        t = Tree()
        self.proc(t, 1, 0, "systemd", 0, 0, ["/sbin/init"], uid=0)
        self.proc(t, 5, 1, "systemd", 0, 1000, ["/usr/lib/systemd/systemd", "--user"])
        self.proc(t, 6, 5, "pipewire", 0, 4000, ["/usr/bin/pipewire"])
        self.proc(t, 7, 5, "swaync", 0, 90000, ["swaync"])
        self.proc(t, 10, 1, "start-hyprland", 0, 1000, ["start-hyprland"])
        self.proc(t, 11, 10, "Hyprland", 0, 100000, ["Hyprland"])
        self.proc(t, 12, 11, "waybar", 0, 40000, ["waybar"])
        self.proc(t, 13, 11, "python3", 0, 9000, ["python3", "/usr/local/bin/simos-island"])
        self.proc(t, 20, 11, "firefox", 0, 200000, ["firefox"])
        apps = {a.name: a for a in system.apps(system._procs(t.root), uid=1000)}
        self.assertEqual(apps[system.SERVICES_NAME].kind, "service")
        self.assertEqual(sorted(apps[system.SERVICES_NAME].pids), [5, 6])
        self.assertEqual(apps[system.DESKTOP_NAME].kind, "desktop")
        self.assertEqual(sorted(apps[system.DESKTOP_NAME].pids), [7, 10, 11, 12, 13])
        self.assertEqual(apps["firefox"].kind, "app")
        self.assertEqual(len(apps), 3)

    def test_sampler_measures_cpu_between_two_readings(self):
        t = Tree()
        for f, text in {"/proc/meminfo": MEMINFO, "/proc/loadavg": "1.0 0.5 0.2 1/100 1\n",
                        "/proc/uptime": "100.0 50.0\n", "/proc/net/dev": "h\nh\n  lo: 1 0 0 0 0 0 0 0 1 0\n"
                        " wlan0: 1000 0 0 0 0 0 0 0 500 0\n"}.items():
            t.write(f, text)
        t.write("/proc/stat", "cpu  100 0 0 900 0 0 0 0\ncpu0 100 0 0 900 0 0 0 0\n")
        s = system.Sampler(t.root, with_apps=False)
        s.prev = s._counters()
        # 1000 more jiffies, 250 of them busy: 25 %
        t.write("/proc/stat", "cpu  350 0 0 1650 0 0 0 0\ncpu0 350 0 0 1650 0 0 0 0\n")
        t.write("/proc/net/dev", "h\nh\n wlan0: 3000 0 0 0 0 0 0 0 1500 0\n")
        snap = s.sample(warmup=0, slow=False)
        self.assertEqual(snap.cpu.percent, 25.0)
        self.assertEqual(snap.cpu.per_core, [25.0])
        self.assertIn("wlan0", snap.network)
        self.assertNotIn("lo", snap.network)
        self.assertGreater(snap.network["wlan0"]["rx"], 0)


if __name__ == "__main__":
    unittest.main()
