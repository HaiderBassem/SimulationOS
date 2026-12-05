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


if __name__ == "__main__":
    unittest.main()
