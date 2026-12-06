#!/usr/bin/env python3
"""Two displays (#41): boot the live ISO on a virtual GPU with two outputs and
check what a person with a second monitor sees. The second display is a
second virtio GPU, as on laptops whose HDMI port belongs to the other GPU.

    python3 scripts/multihead-test.py [path/to/simulationos.iso] [--out DIR]

Checks, each VERIFIED or FAILED with its evidence (results.json, summary.md,
and a screenshot of each display in DIR, default out/multihead-test):

    Two displays        Hyprland sees two monitors, side by side, not overlapping
    Bar on both         a waybar layer surface on each monitor
    Wallpaper on both   a wallpaper layer surface on each monitor
    Second display drawn  the second head's picture is not blank
    Search on display 2   with display 2 focused, simos-search opens there
    Overview on display 2 with display 2 focused, simos-overview opens there
    Settings changes display 2  Settings' own code (backend.monitor_apply)
                        sets display 2's scale; Hyprland reports it, and
                        monitors.lua keeps it

Reuses scripts/install-test.py (QEMU, QMP, serial shell) with
SIMOS_QEMU_HEADS=2. Not covered (see docs/system-map.md, Displays): hot-plug,
closing the lid with an external display, real panels of different DPI.
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time

os.environ["SIMOS_QEMU_HEADS"] = "2"
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("install_test", os.path.join(HERE, "install-test.py"))
it = importlib.util.module_from_spec(spec)
spec.loader.exec_module(it)

CHECKS = ["Two displays", "Bar on both", "Wallpaper on both", "Second display drawn",
          "Search on display 2", "Overview on display 2", "Settings changes display 2"]

# hyprctl as the live user, against the newest Hyprland instance.
HC = ("hc() { sig=$(ls -t /run/user/1000/hypr 2>/dev/null | head -1); runuser -u liveuser -- env "
      "XDG_RUNTIME_DIR=/run/user/1000 HYPRLAND_INSTANCE_SIGNATURE=$sig WAYLAND_DISPLAY=wayland-1 \"$@\"; }; ")


def hc_json(g, what):
    rc, out = g.sh(HC + f"hc hyprctl {what} -j")
    try:
        return json.loads(out or "")
    except ValueError:
        return None


def layers_by_monitor(g):
    """{monitor name: [namespaces]} from hyprctl layers -j."""
    data = hc_json(g, "layers") or {}
    out = {}
    for mon, levels in data.items():
        names = []
        for surfaces in (levels.get("levels") or {}).values():
            names += [s.get("namespace", "") for s in surfaces]
        out[mon] = names
    return out


def blank(ppm_path):
    """True when nearly every pixel of a P6 screendump has the same colour."""
    with open(ppm_path, "rb") as f:
        data = f.read()
    parts, i = [], 0
    while len(parts) < 4:                      # P6, width, height, maxval
        while data[i:i + 1].isspace():
            i += 1
        j = i
        while not data[j:j + 1].isspace():
            j += 1
        parts.append(data[i:j]); i = j
    pixels = data[i + 1:]
    sample = {pixels[k:k + 3] for k in range(0, len(pixels) - 3, 3 * 997)}
    return len(sample) < 8


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("iso", nargs="?", help="ISO to test (default: newest out/simulationos-*.iso)")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "out", "multihead-test"))
    args = ap.parse_args()
    if not args.iso:
        isos = sorted(it.glob.glob(os.path.join(os.path.dirname(args.out), "simulationos-*.iso")),
                      key=os.path.getmtime)
        if not isos:
            ap.error("no ISO given and none in " + os.path.dirname(args.out))
        args.iso = isos[-1]
    os.makedirs(args.out, exist_ok=True)
    T = it.Timeouts()
    res = it.Results(args.out)
    res.data = {k: {"status": "NOT TESTED", "evidence": ""} for k in CHECKS}

    disk = os.path.join(args.out, "scratch.qcow2")
    for stale in (disk, os.path.join(args.out, "OVMF_VARS.fd")):
        if os.path.exists(stale):
            os.remove(stale)
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "2G"], check=True)
    it.log(f"Booting the live ISO with two displays: {os.path.basename(args.iso)}")
    g = it.Guest(args.out, disk, args.iso, "multihead")
    ser = g.serial
    try:
        if not ser.wait_for(r"l+o+g+i+n+:", T.boot, alive=g.vm.alive):
            raise it.Fail("the live system did not boot")
        ser.send(""); time.sleep(2); ser.send("root"); time.sleep(6)
        ser.send("export PS1= PAGER=cat SYSTEMD_PAGER=cat SYSTEMD_COLORS=0 TERM=dumb; stty -echo")
        time.sleep(2)
        g.sh(HC + "for i in $(seq 1 120); do pgrep -x Hyprland >/dev/null "
             "&& [ \"$(hc hyprctl layers 2>/dev/null | grep -c 'namespace: waybar')\" -ge 2 ] && break; sleep 3; done",
             T.desktop + 60)
        time.sleep(5)

        # ---- the displays
        mons = hc_json(g, "monitors") or []
        names = [m["name"] for m in mons]
        boxes = [(m["x"], m["y"], m["x"] + m["width"] / m["scale"], m["y"] + m["height"] / m["scale"]) for m in mons]
        overlap = len(boxes) == 2 and not (boxes[0][2] <= boxes[1][0] or boxes[1][2] <= boxes[0][0]
                                           or boxes[0][3] <= boxes[1][1] or boxes[1][3] <= boxes[0][1])
        res.set("Two displays", len(mons) == 2 and not overlap,
                "; ".join(f"{m['name']} {m['width']}x{m['height']} at {m['x']},{m['y']} scale {m['scale']}" for m in mons)
                or "hyprctl monitors returned nothing")
        if len(mons) != 2:
            raise it.Fail("Hyprland does not see two displays")
        first, second = names[0], names[1]

        lay = layers_by_monitor(g)
        res.set("Bar on both", all("waybar" in lay.get(n, []) for n in names),
                "; ".join(f"{n}: {', '.join(sorted(set(lay.get(n, [])))) or 'nothing'}" for n in names))
        res.set("Wallpaper on both", all("wallpaper" in lay.get(n, []) for n in names),
                "; ".join(f"{n}: {'wallpaper' if 'wallpaper' in lay.get(n, []) else 'no wallpaper'}" for n in names))

        shots = []
        for head in (0, 1):
            ppm = os.path.join(args.out, f"display-{head + 1}.ppm")
            g.qmp.cmd("screendump", filename=ppm, device=f"video{head}")
            time.sleep(1)
            shots.append(ppm)
        drawn = os.path.exists(shots[1]) and not blank(shots[1])
        for ppm in shots:
            if os.path.exists(ppm):
                it.ppm_to_png(ppm, ppm[:-4] + ".png")
                os.remove(ppm)
        res.set("Second display drawn", drawn, f"screenshot of {second}: display-2.png "
                + ("has a picture" if drawn else "is blank"))

        # ---- search and overview follow the focused display
        def opens_on_second(cmd, namespace_hint):
            g.sh(HC + f"hc hyprctl dispatch 'hl.dsp.focus({{ monitor = \"{second}\" }})'")
            time.sleep(1)
            g.sh(HC + f"hc hyprctl dispatch 'hl.dsp.exec_cmd(\"{cmd}\")'")
            where, seen = None, []
            for _ in range(20):
                time.sleep(1)
                lay = layers_by_monitor(g)
                for mon, ns in lay.items():
                    hits = [n for n in ns if namespace_hint in n]
                    if hits:
                        where, seen = mon, hits
                if where:
                    break
            # Inside the throwaway VM: end it before the next check.
            g.sh(f"pkill -u liveuser -f '/usr/local/bin/{cmd}' 2>/dev/null; true")
            time.sleep(2)
            return where, seen

        for key, cmd, hint in (("Search on display 2", "simos-search", "simos"),
                               ("Overview on display 2", "simos-overview", "simos")):
            where, seen = opens_on_second(cmd, hint)
            res.set(key, where == second, f"{cmd} opened on {where} ({', '.join(seen)})" if where
                    else f"{cmd}: no layer surface appeared")

        # ---- Settings: its own code path, on the second display
        mode = next((m for m in mons if m["name"] == second), {})
        mode_s = f"{mode.get('width')}x{mode.get('height')}@{mode.get('refreshRate', 60):.2f}"
        py = ("import sys; sys.path[:0]=['/usr/lib/simulationos/settings','/usr/lib/simulationos']; "
              f"import backend; backend.monitor_apply('{second}', '{mode_s}', 1.25)")
        rc, out = g.sh(HC + f"hc env HOME=/home/liveuser python3 -c \"{py}\"; echo rc=$?")
        time.sleep(2)
        after = {m["name"]: m for m in (hc_json(g, "monitors") or [])}
        rc2, saved = g.sh("grep -F 'output = \"" + second + "\"' /home/liveuser/.config/hypr/monitors.lua")
        ok = (after.get(second, {}).get("scale") == 1.25 and after.get(first, {}).get("scale") == mons[0]["scale"]
              and "scale = 1.25" in (saved or ""))
        res.set("Settings changes display 2", ok,
                f"{second} scale {mons[1]['scale']} -> {after.get(second, {}).get('scale')}; {first} unchanged "
                f"({after.get(first, {}).get('scale')}); monitors.lua: {it.first_line(saved) or 'no line'}"
                + ("" if "rc=0" in (out or "") else f"; {it.first_line(out)}"))
    except it.Fail as e:
        it.log(f"stopped: {e}")
    finally:
        g.close()
    bad = res.failed()
    it.log("MULTIHEAD " + ("PASSED" if not bad else "FAILED: " + ", ".join(bad)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
