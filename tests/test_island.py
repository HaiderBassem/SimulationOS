"""The island in the bar: what it shows for each state."""
import atexit
import os
import shutil
import tempfile
import time
import unittest

from helpers import load_script

RUNTIME = tempfile.mkdtemp(prefix="simos-test-")
atexit.register(shutil.rmtree, RUNTIME, True)
os.environ["XDG_RUNTIME_DIR"] = RUNTIME
os.makedirs(os.path.join(RUNTIME, "simulationos"), exist_ok=True)
island = load_script("simos-island")


class Island(unittest.TestCase):
    def tearDown(self):
        for f in ("focus", "record.pid"):
            try:
                os.unlink(os.path.join(island.RUNTIME, f))
            except OSError:
                pass

    def test_clock_and_shortening(self):
        self.assertEqual(island.clock(83), "01:23")
        self.assertEqual(island.clock(3723), "1:02:03")
        self.assertEqual(island.short("x" * 50, 10), "x" * 9 + "…")

    def test_focus_countdown(self):
        with open(os.path.join(island.RUNTIME, "focus"), "w") as f:
            f.write(f"{int(time.time()) + 125} 25 0\n")
        item = island.focus()
        self.assertEqual(item["class"], "focus")
        self.assertRegex(item["text"], r"Focus 02:0[45]")

    def test_finished_focus_is_hidden(self):
        with open(os.path.join(island.RUNTIME, "focus"), "w") as f:
            f.write(f"{int(time.time()) - 5} 25 0\n")
        self.assertIsNone(island.focus())

    def test_recording_wins_over_focus(self):
        with open(os.path.join(island.RUNTIME, "record.pid"), "w") as f:
            f.write(str(os.getpid()))
        with open(os.path.join(island.RUNTIME, "focus"), "w") as f:
            f.write(f"{int(time.time()) + 600} 25 0\n")
        island.prayer = lambda: None
        island.music = lambda: None
        self.assertEqual(island.current()["kind"], "record")

    def test_idle_is_empty(self):
        island.prayer = lambda: None
        island.music = lambda: None
        self.assertEqual(island.current()["text"], "")


class Waiting(unittest.TestCase):
    """It waits for events; the timer only covers what changes by itself."""
    T = __import__("datetime").datetime(2026, 12, 6, 12, 0, 0)

    def at(self, minutes):
        return self.T + __import__("datetime").timedelta(minutes=minutes)

    def test_far_from_a_prayer_sleeps_until_its_window_opens(self):
        value, wake = island.prayer_state([(self.at(60), "Dhuhr")], self.T)
        self.assertIsNone(value)
        self.assertEqual(wake, island.IDLE_MAX)                 # capped
        value, wake = island.prayer_state([(self.at(17), "Dhuhr")], self.T)
        self.assertEqual(wake, 120)                             # opens 15 min before

    def test_before_a_prayer_wakes_when_the_minute_changes(self):
        value, wake = island.prayer_state([(self.at(8.5), "Asr")], self.T)
        self.assertEqual(value["text"], "󱠧 Asr in 9 min")
        self.assertAlmostEqual(wake, 30)                        # 8.5 min left → "in 8 min" in 30 s

    def test_after_a_prayer_wakes_when_the_window_closes(self):
        value, wake = island.prayer_state([(self.at(-5), "Asr"), (self.at(200), "Maghrib")], self.T)
        self.assertEqual(value["text"], "󱠧 Asr now")
        self.assertAlmostEqual(wake, 600)

    def test_clocks_tick_every_second_nothing_else_does(self):
        self.assertLessEqual(island.wait_time({"kind": "focus"}, now=100.25), 0.76)
        island._prayer["next"] = None
        self.assertEqual(island.wait_time({"kind": "music"}), island.IDLE_MAX)
        self.assertEqual(island.wait_time({"kind": "idle"}), island.IDLE_MAX)

    def test_inotify_sees_focus_start(self):
        w = island.Watch([island.RUNTIME])
        self.addCleanup(os.close, w.fd)
        self.assertEqual(w.changed(), [])
        with open(os.path.join(island.RUNTIME, "focus"), "w") as f:
            f.write("1 25 0\n")
        self.assertIn((island.RUNTIME, "focus"), w.changed())


if __name__ == "__main__":
    unittest.main()
