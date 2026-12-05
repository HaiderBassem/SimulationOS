"""-h and --help on every simos-* command: print what it does, run nothing else.

Each command runs with nothing on PATH but sed (the shell handlers need it),
no display, no D-Bus, no GTK and an unreadable HOME, so any command that does more
than print its help fails here instead of acting on someone's desktop.
"""
import glob
import os
import shutil
import subprocess
import tempfile
import unittest

from helpers import BIN, LIB

COMMANDS = sorted(glob.glob(os.path.join(BIN, "simos*")))


def interpreter(path):
    with open(path) as f:
        first = f.readline()
    return "/usr/bin/python3" if "python" in first else "/bin/bash"


class Help(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = tempfile.mkdtemp(prefix="simos-help-test-")
        os.symlink(shutil.which("sed"), os.path.join(cls.path, "sed"))
        # A gi that cannot be imported: help must not need GTK, so a machine
        # with GTK installed tests the same thing as CI, which has none.
        os.makedirs(os.path.join(cls.path, "nogtk", "gi"))
        with open(os.path.join(cls.path, "nogtk", "gi", "__init__.py"), "w") as f:
            f.write('raise ImportError("help must not import GTK")\n')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.path, True)

    def run_help(self, cmd, flag):
        env = {"PATH": self.path, "HOME": "/nonexistent", "PYTHONPATH": os.path.join(self.path, "nogtk") + os.pathsep + LIB, "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run([interpreter(cmd), cmd, flag], env=env, capture_output=True, text=True, timeout=20)

    def test_every_command_explains_itself_and_does_nothing_else(self):
        self.assertGreater(len(COMMANDS), 30)
        for cmd in COMMANDS:
            name = os.path.basename(cmd)
            with self.subTest(name):
                long, short = self.run_help(cmd, "--help"), self.run_help(cmd, "-h")
                self.assertEqual(long.returncode, 0, long.stderr)
                self.assertEqual(long.stderr, "")
                self.assertGreaterEqual(len([l for l in long.stdout.splitlines() if l.strip()]), 2, long.stdout)
                self.assertEqual(short.stdout, long.stdout)


if __name__ == "__main__":
    unittest.main()
