"""Puts the image's Python modules on sys.path, as installed."""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(REPO, "airootfs", "usr", "lib", "simulationos")
BIN = os.path.join(REPO, "airootfs", "usr", "local", "bin")
if LIB not in sys.path:
    sys.path.insert(0, LIB)


def load_script(name):
    """Import a script from usr/local/bin (no .py suffix) as a module."""
    import importlib.machinery
    import importlib.util
    path = os.path.join(BIN, name)
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    # A script may put the installed /usr/lib/simulationos first on sys.path
    # (simos-admin does, on purpose); later tests must still import the repo's.
    path_before = list(sys.path)
    try:
        loader.exec_module(module)
    finally:
        sys.path[:] = path_before
    return module
