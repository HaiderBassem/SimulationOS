"""Hyprland's event socket: which events matter, lines split across reads."""
import os
import shutil
import socket
import tempfile
import unittest

import helpers  # noqa: F401
from simos import hyprevents as h


class Lines(unittest.TestCase):
    def test_lines_split_across_reads(self):
        lines, rest = h.feed(b"", b"workspace>>2\nactivewin")
        self.assertEqual((lines, rest), (["workspace>>2"], b"activewin"))
        lines, rest = h.feed(rest, b"dowv2>>0x1\n")
        self.assertEqual((lines, rest), (["activewindowv2>>0x1"], b""))

    def test_only_events_that_can_show_or_hide_a_window(self):
        self.assertTrue(h.affects_visibility(["windowtitlev2>>0x1,vim", "workspacev2>>3,3"]))
        self.assertTrue(h.affects_visibility(["activespecialv2>>,,eDP-1"]))       # special workspace closed
        self.assertTrue(h.affects_visibility(["movewindowv2>>0x1,4,4"]))
        self.assertFalse(h.affects_visibility(["windowtitlev2>>0x1,vim", "activewindowv2>>0x2",
                                               "openlayer>>notifications", "activelayout>>kb,us"]))
        self.assertFalse(h.affects_visibility(["workspacefoo>>1", ""]))


class Connect(unittest.TestCase):
    def test_no_hyprland_is_none(self):
        self.assertIsNone(h.connect({}))
        self.assertIsNone(h.connect({"HYPRLAND_INSTANCE_SIGNATURE": "gone", "XDG_RUNTIME_DIR": "/nonexistent"}))

    def test_connects_and_never_blocks(self):
        run = tempfile.mkdtemp(prefix="simos-hypr-test-")
        self.addCleanup(shutil.rmtree, run, True)
        os.makedirs(os.path.join(run, "hypr", "sig"))
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(server.close)
        server.bind(os.path.join(run, "hypr", "sig", ".socket2.sock"))
        server.listen(1)
        sock = h.connect({"HYPRLAND_INSTANCE_SIGNATURE": "sig", "XDG_RUNTIME_DIR": run})
        self.assertIsNotNone(sock)
        self.addCleanup(sock.close)
        conn, _ = server.accept()
        self.addCleanup(conn.close)
        with self.assertRaises(BlockingIOError):        # nothing sent yet: returns at once
            sock.recv(100)
        conn.sendall(b"workspacev2>>2,2\n")
        sock.setblocking(True)
        self.assertEqual(h.feed(b"", sock.recv(100))[0], ["workspacev2>>2,2"])


if __name__ == "__main__":
    unittest.main()
