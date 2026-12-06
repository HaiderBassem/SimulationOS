"""layer_ui: Search and Overview restart with gtk4-layer-shell preloaded and
draw in software, but the apps they launch must not inherit either setting.
A GTK 3 app given GTK 4 that way (Firefox) crashed before its first window."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

import helpers

# Runs as its own program, because prepare() restarts the process. The
# layer library is a stand-in file: the dynamic loader warns that it cannot
# preload it and goes on, which is all the restart needs.
PROBE = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import layer_ui
layer_ui.LAYER_LIB = sys.argv[2]
layer_ui.prepare()
started_with = dict(l.split("=", 1) for l in open("/proc/self/environ").read().split("\0") if "=" in l)

class Window:
    def get_realized(self):
        return False
    def connect_after(self, signal, handler):
        self.realize = handler

window = Window()
layer_ui.release(window)
drawing_with = os.environ.get("GSK_RENDERER")
window.realize(window)
print(json.dumps({
    "preloaded": started_with.get("LD_PRELOAD", ""),
    "drawing_with": drawing_with,
    "children_preload": os.environ.get("LD_PRELOAD"),
    "children_renderer": os.environ.get("GSK_RENDERER"),
    "leftover": os.environ.get(layer_ui.SAVED),
}))
"""


class LayerUiEnvironment(unittest.TestCase):
    def setUp(self):
        fd, self.lib = tempfile.mkstemp(prefix="simos-test-layer-", suffix=".so")
        os.close(fd)
        self.addCleanup(os.unlink, self.lib)

    def probe(self, **env):
        clean = {k: v for k, v in os.environ.items() if k not in ("LD_PRELOAD", "GSK_RENDERER")}
        fd, script = tempfile.mkstemp(prefix="simos-test-probe-", suffix=".py")
        with os.fdopen(fd, "w") as f:
            f.write(PROBE)
        self.addCleanup(os.unlink, script)
        out = subprocess.run([sys.executable, "-B", script, helpers.LIB, self.lib],
                             env={**clean, **env}, capture_output=True, text=True, timeout=20)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_itself_preloaded_and_in_software_children_neither(self):
        r = self.probe()
        self.assertIn(self.lib, r["preloaded"].split())
        self.assertEqual(r["drawing_with"], "cairo")
        self.assertIsNone(r["children_preload"])
        self.assertIsNone(r["children_renderer"])
        self.assertIsNone(r["leftover"])

    def test_the_users_own_settings_reach_the_children(self):
        r = self.probe(LD_PRELOAD="/usr/lib/libmine.so", GSK_RENDERER="vulkan")
        self.assertEqual(r["drawing_with"], "vulkan")            # the user's choice wins here too
        self.assertEqual(r["children_preload"], "/usr/lib/libmine.so")
        self.assertEqual(r["children_renderer"], "vulkan")

    def test_an_inherited_layer_preload_is_not_passed_on(self):
        # Started by something that leaked it (an older Search): no restart
        # needed, and it still stops here.
        r = self.probe(LD_PRELOAD=self.lib)
        self.assertIsNone(r["children_preload"])


class WithoutLayerLib(unittest.TestCase):
    def test_takes_out_only_the_layer_library(self):
        import layer_ui
        lib = layer_ui.LAYER_LIB
        self.assertIsNone(layer_ui.without_layer_lib(lib))
        self.assertIsNone(layer_ui.without_layer_lib(None))
        self.assertEqual(layer_ui.without_layer_lib(f"{lib} /a.so"), "/a.so")
        self.assertEqual(layer_ui.without_layer_lib(f"/a.so:{lib}:/b.so"), "/a.so /b.so")


if __name__ == "__main__":
    unittest.main()
