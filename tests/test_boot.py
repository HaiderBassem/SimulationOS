"""simos boot: each boot's phases from systemd's record."""
import json
import os
import subprocess
import tempfile
import unittest

import helpers  # noqa: F401
from simos import boot as b

# recorded on the reference laptop
MSG = ("Startup finished in 6.396s (firmware) + 28.059s (loader) + 1.157s (kernel) + 1.302s (initrd) "
       "+ 2.758s (userspace) = 39.673s.")


class Boot(unittest.TestCase):
    def test_durations(self):
        self.assertEqual(b.duration("755ms"), 0.755)
        self.assertEqual(b.duration("1min 2.5s"), 62.5)
        self.assertIsNone(b.duration("soon"))

    def test_parse_message(self):
        self.assertEqual(b.parse_message(MSG), {"firmware": 6.396, "loader": 28.059, "kernel": 1.157,
                                                "initrd": 1.302, "userspace": 2.758})
        # no firmware/loader (a VM, or BIOS): only what was reported
        self.assertEqual(b.parse_message("Startup finished in 755ms (kernel) + 1min 3.2s (userspace) = 1min 4s."),
                         {"kernel": 0.755, "userspace": 63.2})

    def test_boots_from_the_journal(self):
        lines = [json.dumps({"MESSAGE": MSG, "_BOOT_ID": "f36055f4", "__REALTIME_TIMESTAMP": "1796498840000000"}),
                 json.dumps({"MESSAGE": [1, 2], "_BOOT_ID": "binary"}), "not json"]
        found = b.boots(lambda cmd, **_: subprocess.CompletedProcess(cmd, 0, "\n".join(lines), ""))
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(found[0].total, 39.672, places=3)

    def test_grub_timeout_and_explanation(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write('GRUB_DEFAULT=0\nGRUB_TIMEOUT="3"\n')
        self.addCleanup(os.unlink, f.name)
        menu = b.grub_timeout(f.name)
        self.assertEqual(menu, 3)
        notes = b.explain(b.Boot("x", 0, b.parse_message(MSG)), menu,
                          [{"file": "/boot/initramfs-linux.img", "mib": 133.5}])
        self.assertIn("of which 3 s is the menu countdown", notes[0])
        self.assertIn("133.5 MiB", notes[1])
        quick = b.explain(b.Boot("x", 0, {"loader": 4.1}), menu, [])
        self.assertEqual(len(quick), 1)                         # nothing unusual to explain


if __name__ == "__main__":
    unittest.main()
