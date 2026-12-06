#!/usr/bin/env python3
"""install-test.py - end-to-end installation acceptance for SimulationOS.

Drives the REAL user journey in QEMU and proves each link of the chain:

    ISO -> live Hyprland -> "Install SimulationOS" -> Calamares (GUI)
        -> install to a blank disk -> power off -> ISO DETACHED
        -> GRUB -> linux-cachyos -> systemd -> SDDM -> user login -> Hyprland
        -> reboot -> boots again -> clean power off

Method (the same technique CachyOS uses with quickemu/quicktest, without the
extra tooling): the guest is controlled like a person would control it -
QEMU `send-key` for the keyboard, an absolute-pointer tablet for the mouse,
`screendump` + tesseract OCR to read the screen. A serial console is used
only to OBSERVE (live medium: root shell; installed system: a shell obtained
by logging in graphically and running sudo with the user's password - which is
itself the proof that login and sudo authentication work).

Nothing in the installed system is modified to make the test pass, and the
ISO is not attached during any installed-system boot.

Usage:
    scripts/install-test.py [path/to.iso]          full run
    scripts/install-test.py --phase install        live + install only
    scripts/install-test.py --phase boot           installed-disk boots only
    scripts/install-test.py --keep                 leave the VM running on failure

Results: out/install-test/{results.json,summary.md,*.png,*.log}
Exit status is non-zero if any required check is not VERIFIED.

Needs: qemu-system-x86_64, OVMF/edk2 firmware, tesseract. Python stdlib only.
"""
import argparse
import datetime
import glob
import gzip
import hashlib
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import zlib

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TEST_USER = "simulationtest"
TEST_PASS = "Sim0S-install-test"
# SIMOS_TEST_ENCRYPT=1: tick "Encrypt system" in Erase disk mode, and type
# this passphrase at each prompt of the installed system's boot (#59).
ENCRYPT = os.environ.get("SIMOS_TEST_ENCRYPT") == "1"
LUKS_PASS = "Sim0S-disk-test"
TEST_HOST = "simos-test"

OVMF_CODE = [
    "/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_CODE.fd",
    "/usr/share/edk2/x64/OVMF_CODE.4m.fd", "/usr/share/edk2-ovmf/x64/OVMF_CODE.fd",
    "/opt/homebrew/share/qemu/edk2-x86_64-code.fd", "/usr/local/share/qemu/edk2-x86_64-code.fd",
]
OVMF_VARS = [
    "/usr/share/OVMF/OVMF_VARS_4M.fd", "/usr/share/OVMF/OVMF_VARS.fd",
    "/usr/share/edk2/x64/OVMF_VARS.4m.fd", "/usr/share/edk2-ovmf/x64/OVMF_VARS.fd",
    "/opt/homebrew/share/qemu/edk2-i386-vars.fd", "/usr/local/share/qemu/edk2-i386-vars.fd",
]

# NOT APPLICABLE: the check does not exist for this install (the snapshot
# checks on ext4); it is reported, with the reason, and is not a failure.
STATUSES = ("VERIFIED", "FAILED", "BLOCKED", "NOT TESTED", "NOT APPLICABLE")

# The acceptance matrix, in report order. Every key starts as NOT TESTED.
MATRIX = [
    "Live ISO UEFI boot", "Live graphical.target", "Live SDDM", "Live autologin", "Live Hyprland",
    "Live Hyprland config", "Installer launcher", "Calamares UI", "Partition", "Disk encryption", "Mount", "unpackfs",
    "Machine ID", "fstab", "Locale", "Keyboard", "Timezone", "User creation", "removeuser",
    "simulationos-deloop", "Normal mkinitcpio", "GRUB install", "GRUB branding", "NetworkManager enablement",
    "SDDM enablement", "Calamares completion", "Shutdown", "ISO detached", "Installed GRUB boot",
    "Installed linux-cachyos", "Installed initramfs", "Installed systemd", "Installed SDDM",
    "Installed user login", "Installed Hyprland", "Network", "Audio", "liveuser absent",
    "live autologin absent", "NOPASSWD absent", "root locked", "sudo requires password",
    "pacman", "System health", "Snapshots", "Snapshot restore", "second reboot", "Snapshot boot", "shutdown",
]

# Btrfs installs (docs/adr/0023): the subvolumes the installer must create,
# by mount point. ext4 installs are still accepted; the snapshot checks are
# then recorded as NOT TESTED with the reason.
BTRFS_SUBVOLUMES = {"/": "@", "/home": "@home", "/.snapshots": "@snapshots", "/var/log": "@log",
                    "/var/cache": "@cache", "/var/tmp": "@tmp"}


def log(msg):
    print(f"[{datetime.datetime.now():%H:%M:%S}] {msg}", flush=True)


class Fail(Exception):
    """A step failed in a way that makes continuing pointless."""


# ------------------------------------------------------------------- results
class Results:
    def __init__(self, outdir):
        self.outdir = outdir
        self.data = {k: {"status": "NOT TESTED", "evidence": ""} for k in MATRIX}

    def set(self, key, ok, evidence=""):
        status = ok if ok in STATUSES else ("VERIFIED" if ok else "FAILED")
        self.data.setdefault(key, {})
        self.data[key] = {"status": status, "evidence": str(evidence).strip()[:400]}
        mark = {"VERIFIED": "\033[32mok     \033[0m", "FAILED": "\033[31mFAILED \033[0m"}.get(status, status + " ")
        log(f"  {mark} {key}" + (f"  ({self.data[key]['evidence'][:110]})" if evidence else ""))
        self.save()
        return status == "VERIFIED"

    def save(self):
        with open(os.path.join(self.outdir, "results.json"), "w") as fh:
            json.dump({"generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "checks": self.data}, fh, indent=2)
        with open(os.path.join(self.outdir, "summary.md"), "w") as fh:
            fh.write("| Check | Status | Evidence |\n|---|---|---|\n")
            for key, val in self.data.items():
                ev = val["evidence"].replace("|", "\\|").replace("\n", " ")
                fh.write(f"| {key} | {val['status']} | {ev} |\n")

    def failed(self, keys=None):
        keys = keys or list(self.data)
        return [k for k in keys if self.data[k]["status"] not in ("VERIFIED", "NOT APPLICABLE")]


# ----------------------------------------------------------------------- QMP
class QMP:
    def __init__(self, path, timeout=60):
        deadline = time.time() + timeout
        while True:
            try:
                self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sock.connect(path)
                break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.3)
        self.sock.settimeout(60)
        self.buf = b""
        self._read()                       # greeting
        self.cmd("qmp_capabilities")

    def _read(self):
        while True:
            while b"\n" not in self.buf:
                chunk = self.sock.recv(65536)
                if not chunk:
                    raise ConnectionError("QMP connection closed")
                self.buf += chunk
            line, self.buf = self.buf.split(b"\n", 1)
            if line.strip():
                msg = json.loads(line)
                if "event" in msg:
                    continue
                return msg

    def cmd(self, name, **args):
        req = {"execute": name}
        if args:
            req["arguments"] = args
        self.sock.sendall(json.dumps(req).encode() + b"\n")
        msg = self._read()
        if "error" in msg:
            raise RuntimeError(f"QMP {name}: {msg['error']}")
        return msg.get("return")

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


# QEMU key names for characters that need a specific key or Shift.
_KEYS = {
    " ": "spc", "-": "minus", "=": "equal", "[": "bracket_left", "]": "bracket_right",
    ";": "semicolon", "'": "apostrophe", "`": "grave_accent", "\\": "backslash",
    ",": "comma", ".": "dot", "/": "slash", "\n": "ret", "\t": "tab",
}
_SHIFTED = {
    "!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7", "*": "8", "(": "9",
    ")": "0", "_": "minus", "+": "equal", "{": "bracket_left", "}": "bracket_right",
    ":": "semicolon", '"': "apostrophe", "~": "grave_accent", "|": "backslash",
    "<": "comma", ">": "dot", "?": "slash",
}


# -------------------------------------------------------------------- screen
def ppm_to_png(ppm_path, png_path, scale=1):
    """Convert a binary PPM (P6) to PNG, optionally nearest-neighbour upscaled."""
    with open(ppm_path, "rb") as fh:
        data = fh.read()
    tokens, pos = [], 0
    while len(tokens) < 4:
        while data[pos:pos + 1].isspace():
            pos += 1
        if data[pos:pos + 1] == b"#":
            pos = data.index(b"\n", pos) + 1
            continue
        end = pos
        while not data[end:end + 1].isspace():
            end += 1
        tokens.append(data[pos:end])
        pos = end
    pos += 1
    if tokens[0] != b"P6":
        raise ValueError("not a P6 PPM")
    w, h = int(tokens[1]), int(tokens[2])
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        row = data[pos + y * stride: pos + (y + 1) * stride]
        if scale == 2:
            wide = bytearray(stride * 2)
            for c in range(3):
                wide[c::6] = row[c::3]
                wide[c + 3::6] = row[c::3]
            row = bytes(wide)
            raw += b"\x00" + row + b"\x00" + row
        else:
            raw += b"\x00" + row

    def chunk(tag, body):
        out = struct.pack(">I", len(body)) + tag + body
        return out + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w * scale, h * scale, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 3)) + chunk(b"IEND", b"")
    with open(png_path, "wb") as fh:
        fh.write(png)
    return w, h


def _norm(text):
    return re.sub(r"[^a-z0-9]+", "", text.lower())


class Screen:
    """Look at the guest display and act on it."""

    def __init__(self, qmp, outdir):
        self.qmp, self.outdir = qmp, outdir
        self.count = 0
        self.size = (1280, 800)
        self.have_ocr = shutil.which("tesseract") is not None

    # -- capture
    def _dump(self, name):
        self.count += 1
        base = os.path.join(self.outdir, f"{self.count:03d}-{name}")
        ppm = base + ".ppm"
        self.qmp.cmd("screendump", filename=ppm)
        for _ in range(50):
            if os.path.exists(ppm) and os.path.getsize(ppm) > 100:
                break
            time.sleep(0.1)
        self.size = ppm_to_png(ppm, base + ".png")
        return base, ppm

    def shot(self, name):
        base, ppm = self._dump(name)
        os.remove(ppm)
        return base + ".png"

    def words(self, name="ocr"):
        """OCR the screen. Returns (png_path, [(text, x, y, w, h, line_id)])."""
        base, ppm = self._dump(name)
        big = base + ".x2.png"
        ppm_to_png(ppm, big, scale=2)          # UI text is small; 2x helps OCR a lot
        os.remove(ppm)
        out = []
        if self.have_ocr:
            res = subprocess.run(["tesseract", big, "stdout", "--psm", "11", "-l", "eng", "tsv"],
                                 capture_output=True, text=True)
            for line in res.stdout.splitlines()[1:]:
                f = line.split("\t")
                if len(f) < 12 or not f[11].strip():
                    continue
                out.append((f[11].strip(), int(f[6]) // 2, int(f[7]) // 2, int(f[8]) // 2, int(f[9]) // 2,
                            (f[2], f[3], f[4])))
        os.remove(big)
        return base + ".png", out

    def widest_run(self, rgb, rows, name="pixels"):
        """Longest horizontal run of exactly `rgb`, in pixels, over the given rows."""
        base, ppm = self._dump(name)
        with open(ppm, "rb") as fh:
            data = fh.read()
        ppm_to_png(ppm, base + ".png")
        os.remove(ppm)
        m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+\d+\s", data)
        if not m:
            return 0
        w, h = int(m.group(1)), int(m.group(2))
        best, want = 0, bytes(rgb)
        for y in rows:
            if y >= h:
                break
            row = data[m.end() + y * w * 3: m.end() + (y + 1) * w * 3]
            run = 0
            for x in range(w):
                run = run + 1 if row[x * 3:x * 3 + 3] == want else 0
                best = max(best, run)
        return best

    def text(self, name="ocr"):
        return " ".join(w[0] for w in self.words(name)[1])

    def find(self, phrase, name="find"):
        """Return the centre (x, y) of `phrase` on screen, or None."""
        want = _norm(phrase)
        _, words = self.words(name)
        for i in range(len(words)):
            acc = ""
            for j in range(i, min(i + 8, len(words))):
                if words[j][5] != words[i][5]:
                    break
                acc += _norm(words[j][0])
                if acc == want or (len(want) > 5 and want in acc):
                    x0, y0 = words[i][1], min(w[2] for w in words[i:j + 1])
                    x1 = words[j][1] + words[j][3]
                    y1 = max(w[2] + w[4] for w in words[i:j + 1])
                    return (x0 + x1) // 2, (y0 + y1) // 2
                if not want.startswith(acc):
                    break
        return None

    def wait_text(self, phrases, timeout, name="wait", interval=4):
        """Wait until any of `phrases` is visible. Returns the phrase or None."""
        if isinstance(phrases, str):
            phrases = [phrases]
        deadline = time.time() + timeout
        while True:
            seen = _norm(self.text(name))
            for p in phrases:
                if _norm(p) in seen:
                    return p
            if time.time() > deadline:
                return None
            time.sleep(interval)

    # -- input
    def key(self, combo, hold=80):
        keys = [{"type": "qcode", "data": k} for k in combo.split("+")]
        self.qmp.cmd("send-key", keys=keys, **{"hold-time": hold})
        time.sleep(0.25)

    def type(self, text, delay=0.06):
        for ch in text:
            if ch in _SHIFTED:
                combo = "shift+" + _SHIFTED[ch]
            elif ch.isupper():
                combo = "shift+" + ch.lower()
            else:
                combo = _KEYS.get(ch, ch)
            keys = [{"type": "qcode", "data": k} for k in combo.split("+")]
            self.qmp.cmd("send-key", keys=keys, **{"hold-time": 60})
            time.sleep(delay)
        time.sleep(0.3)

    def move(self, x, y):
        w, h = self.size
        self.qmp.cmd("input-send-event", events=[
            {"type": "abs", "data": {"axis": "x", "value": int(x * 32767 / w)}},
            {"type": "abs", "data": {"axis": "y", "value": int(y * 32767 / h)}}])
        time.sleep(0.2)

    def click(self, x, y):
        self.move(x, y)
        for down in (True, False):
            self.qmp.cmd("input-send-event", events=[{"type": "btn", "data": {"down": down, "button": "left"}}])
            time.sleep(0.12)
        time.sleep(0.4)

    def click_text(self, phrase, name="click", dx=0, dy=0):
        pos = self.find(phrase, name)
        if pos is None:
            return False
        self.click(pos[0] + dx, pos[1] + dy)
        return True


# -------------------------------------------------------------------- serial
class Serial:
    """Serial console of the guest: type lines, read what came back.

    Output is read from QEMU's own chardev logfile, so nothing is lost while
    no client is connected.
    """

    def __init__(self, sock_path, log_path):
        self.sock_path, self.log_path = sock_path, log_path
        self.sock = None
        self.seq = 0

    def connect(self, timeout=60):
        deadline = time.time() + timeout
        while True:
            try:
                self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sock.connect(self.sock_path)
                self.sock.setblocking(False)
                return
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.3)

    def send(self, line):
        self._drain()
        self.sock.setblocking(True)
        self.sock.sendall(line.encode() + b"\n")
        self.sock.setblocking(False)

    def _drain(self):
        try:
            while self.sock.recv(65536):
                pass
        except (BlockingIOError, OSError):
            pass

    def clean(self):
        try:
            with open(self.log_path, "rb") as fh:
                data = fh.read()
        except FileNotFoundError:
            return ""
        text = data.replace(b"\x00", b"").decode("utf-8", "replace")
        text = re.sub(r"\x1b\][^\x07\x1b]*(\x07|\x1b\\)", "", text)     # OSC
        text = re.sub(r"\x1b\[[0-9;?=]*[a-zA-Z]", "", text)             # CSI
        return text.replace("\r", "\n")

    def mark(self):
        """Position in the console output; pass it to wait_for to ignore what came before."""
        return len(self.clean())

    def wait_for(self, pattern, timeout, alive=None, since=0):
        deadline = time.time() + timeout
        rx = re.compile(pattern, re.M)
        while True:
            self._drain()
            m = rx.search(self.clean(), since)
            if m:
                return m
            if alive and not alive():
                return None
            if time.time() > deadline:
                return None
            time.sleep(1.5)

    @staticmethod
    def _squeeze(text):
        return re.sub(r"(.)\1+", r"\1", text)

    def _marker(self, text, word, tag, start):
        """(start, end) of a marker line at or after `start`, or None."""
        want = self._squeeze(f"##{word} {tag}")
        for m in re.finditer(r"^#.*$", text[start:], re.M):
            if self._squeeze(m.group(0).strip()) == want:
                return start + m.start(), start + m.end()
        return None

    @staticmethod
    def _unhex(block):
        """Decode `od -tx1` output, undoing repeated characters; None if it is damaged."""
        out = bytearray()
        for tok in block.split():
            if len(tok) != 2:
                runs = [m.group(1) for m in re.finditer(r"(.)\1*", tok)]
                if len(tok) < 2 or len(runs) > 2:
                    return None
                tok = runs[0] * 2 if len(runs) == 1 else runs[0] + runs[1]
            try:
                out.append(int(tok, 16))
            except ValueError:
                return None
        return bytes(out)

    def run(self, cmd, timeout=180):
        """Run a shell command in the logged-in serial shell; return (rc, output).

        The emulated UART repeats a character now and then under KVM (seen on
        the hosted runners: "wallpapeer", "###END"), so nothing is trusted as it
        arrives. The guest keeps the output in a file and sends it gzipped, as
        hex bytes, with an MD5 and the exit status; a repeated character is
        undone, the sum is checked, and a damaged transfer is asked for again.
        (gzip because the UART is paced at its baud rate: a whole Calamares log
        as plain hex takes minutes.) The markers
        have no doubled characters once squeezed, and are assembled by printf
        in the guest, so an echoed command line is never mistaken for output.
        """
        self.seq += 1
        base = "T" + ".".join(f"{self.seq:04d}")
        deadline = time.time() + timeout
        text = ""
        for attempt in "abc":
            tag = base + attempt
            emit = (f"printf '\\n##BEG%s {tag}\\n' IN; od -An -v -tx1 $_f.gz; printf '\\n##SU%s {tag}\\n' M; "
                    f"{{ md5sum <$_f.gz; echo $_r; }} | od -An -v -tx1; printf '\\n##EN%s {tag}\\n' D")
            if attempt == "a":
                self.send(f"_f=/tmp/.simos-test.$UID; {{ {cmd} ; }} >$_f 2>&1; _r=$?; gzip -c <$_f >$_f.gz; " + emit)
            else:
                self.send(emit)
                deadline = max(deadline, time.time() + 60)
            while True:
                self._drain()
                text = self.clean()
                beg = self._marker(text, "BEGIN", tag, 0)
                mid = beg and self._marker(text, "SUM", tag, beg[1])
                end = mid and self._marker(text, "END", tag, mid[1])
                if end:
                    break
                if time.time() > deadline:
                    return None, text[-1500:]
                time.sleep(1.5)
            data = self._unhex(text[beg[1]:mid[0]])
            trailer = (self._unhex(text[mid[1]:end[0]]) or b"").decode("ascii", "replace").split()
            if (data is not None and len(trailer) >= 3 and trailer[-1].isdigit()
                    and trailer[0] == hashlib.md5(data).hexdigest()):
                body = gzip.decompress(data) if data else b""
                return int(trailer[-1]), body.decode("utf-8", "replace").replace("\r", "").strip()
        return None, "serial transfer still damaged after 3 attempts: " + text[-600:]


# ------------------------------------------------------------------------ VM
class VM:
    def __init__(self, workdir, disk, iso=None, ram=4096, cpus=None, accel=None, tag="vm"):
        self.workdir, self.disk, self.iso, self.tag = workdir, disk, iso, tag
        self.ram = ram
        self.cpus = cpus or min(4, os.cpu_count() or 2)
        self.accel = accel or os.environ.get("SIMOS_QEMU_ACCEL", "kvm:tcg")
        # Unix socket paths are limited to ~104 bytes; fall back to a short
        # temporary directory when the work directory is deep.
        sockdir = workdir
        if len(os.path.join(workdir, f"{tag}.serial")) > 96:
            sockdir = tempfile.mkdtemp(prefix="simos-")
        self.qmp_path = os.path.join(sockdir, f"{tag}.qmp")
        self.ser_path = os.path.join(sockdir, f"{tag}.serial")
        self.ser_log = os.path.join(workdir, f"{tag}-serial.log")
        self.vars = os.path.join(workdir, "OVMF_VARS.fd")
        self.proc = None

    def start(self):
        code = next((p for p in OVMF_CODE if os.path.exists(p)), None)
        vars_src = next((p for p in OVMF_VARS if os.path.exists(p)), None)
        if not code or not vars_src:
            raise Fail("OVMF/edk2 firmware not found")
        if not os.path.exists(self.vars):
            shutil.copyfile(vars_src, self.vars)      # kept across boots: holds the EFI boot entries
        for p in (self.qmp_path, self.ser_path, self.ser_log):
            if os.path.exists(p):
                os.remove(p)
        args = [
            "qemu-system-x86_64",
            "-machine", "q35", "-cpu", "max", "-smp", str(self.cpus), "-m", str(self.ram),
            # virtio-gpu, not "std": Hyprland needs a DRM device it can create a
            # renderer on. On plain VGA (bochs) it starts but draws nothing.
            "-display", "none",
            *(["-vga", "none", "-device", "virtio-vga,id=video0",
               *[a for n in range(1, HEADS) for a in ("-device", f"virtio-gpu-pci,id=video{n}")]] if HEADS > 1
              else ["-vga", os.environ.get("SIMOS_QEMU_VGA", "virtio")]),
            "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={code}",
            "-drive", f"if=pflash,format=raw,unit=1,file={self.vars}",
            "-drive", f"file={self.disk},if=virtio,format=qcow2,cache=unsafe,discard=unmap",
            "-device", "virtio-net-pci,netdev=n0", "-netdev", "user,id=n0",
            "-audiodev", "none,id=nosnd", "-device", "intel-hda", "-device", "hda-duplex,audiodev=nosnd",
            "-device", "qemu-xhci", "-device", "usb-tablet",
            "-chardev", f"socket,id=ser0,path={self.ser_path},server=on,wait=off,logfile={self.ser_log}",
            "-serial", "chardev:ser0",
            "-qmp", f"unix:{self.qmp_path},server=on,wait=off",
        ]
        # "kvm:tcg" = try KVM, fall back to emulation (hosted runners, macOS).
        for accel in self.accel.split(":"):
            args += ["-accel", accel]
        if self.iso:
            args += ["-drive", f"file={self.iso},media=cdrom,readonly=on", "-boot", "order=d,menu=off"]
        with open(os.path.join(self.workdir, f"{self.tag}-qemu.cmd"), "w") as fh:
            fh.write(" ".join(args) + "\n")
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL,
                                     stderr=open(os.path.join(self.workdir, f"{self.tag}-qemu.err"), "w"))
        time.sleep(1.5)
        if self.proc.poll() is not None:
            raise Fail(f"QEMU exited immediately (see {self.tag}-qemu.err)")

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def wait_exit(self, timeout):
        try:
            self.proc.wait(timeout=timeout)
            return True
        except subprocess.TimeoutExpired:
            return False

    def kill(self):
        if self.alive():
            self.proc.kill()
            self.proc.wait()


# ================================================================== the test
def kvm_usable():
    return os.path.exists("/dev/kvm") and os.access("/dev/kvm", os.R_OK | os.W_OK)


# Displays. 1 (default) is the install test's single screen;
# scripts/multihead-test.py sets 2. Each extra display is its own virtio GPU
# (video1, ...): with -display none, QEMU leaves a GPU's second output
# disconnected, since no UI window enables it. Screendump display N as
# device "video{N-1}".
HEADS = int(os.environ.get("SIMOS_QEMU_HEADS", "1"))


class Timeouts:
    """Budgets in seconds. Emulation (no KVM) is roughly 6x slower."""

    def __init__(self):
        k = 1 if kvm_usable() else int(os.environ.get("SIMOS_TCG_FACTOR", "6"))
        self.boot = 420 * k          # firmware -> login prompt / greeter
        self.desktop = 300 * k       # greeter/login -> usable desktop
        self.ui = 90 * k             # one installer page
        self.install = 1800 * k      # all Calamares jobs
        self.shutdown = 120 * k
        self.cmd = 60 * k


def first_line(text):
    return (text or "").strip().splitlines()[0].strip() if (text or "").strip() else ""


def lines(text):
    return [ln.strip() for ln in (text or "").splitlines() if ln.strip()]


class Guest:
    """One running VM with its screen and serial console."""

    def __init__(self, outdir, disk, iso, tag):
        self.vm = VM(outdir, disk, iso=iso, tag=tag)
        self.vm.start()
        self.qmp = QMP(self.vm.qmp_path)
        self.screen = Screen(self.qmp, outdir)
        self.screen.count = len(glob.glob(os.path.join(outdir, "[0-9][0-9][0-9]-*.png")))
        self.serial = Serial(self.vm.ser_path, self.vm.ser_log)
        self.serial.connect()

    def sh(self, cmd, timeout=120):
        rc, out = self.serial.run(cmd, timeout)
        return rc, out

    def ok(self, cmd, timeout=120):
        return self.sh(cmd, timeout)[0] == 0

    def close(self):
        self.qmp.close()
        self.vm.kill()


# Calamares appends to its session log; $L is only the run that is in progress.
THIS_RUN = ("L=/tmp/calamares-this-run.log; awk '/=== START CALAMARES/ { buf = \"\" } { buf = buf $0 \"\\n\" } "
            "END { printf \"%s\", buf }' /root/.cache/calamares/session.log > $L 2>/dev/null; ")


# ------------------------------------------------------------- phase: install
def phase_install(args, res, outdir, T):
    disk = os.path.join(outdir, "simulationos-test.qcow2")
    for stale in (disk, os.path.join(outdir, "OVMF_VARS.fd")):
        if os.path.exists(stale):
            os.remove(stale)
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "30G"], check=True)

    log(f"Booting the live ISO: {os.path.basename(args.iso)} ({'KVM' if kvm_usable() else 'TCG emulation'})")
    g = Guest(outdir, disk, args.iso, "live")
    ser, sc = g.serial, g.screen
    try:
        # ---- live boot
        if not ser.wait_for(r"l+o+g+i+n+:", T.boot, alive=g.vm.alive):
            res.set("Live ISO UEFI boot", False, "no login prompt on the serial console")
            raise Fail("the live system did not boot")
        ser.send("")
        time.sleep(2)
        ser.send("root")
        time.sleep(6)
        ser.send("export PS1= PAGER=cat SYSTEMD_PAGER=cat SYSTEMD_PAGERSECURE=0 SYSTEMD_COLORS=0 TERM=dumb; stty -echo")
        time.sleep(2)
        rc, out = g.sh("test -d /sys/firmware/efi && uname -r", T.cmd)
        res.set("Live ISO UEFI boot", rc == 0 and "cachyos" in (out or ""), f"UEFI, kernel {first_line(out)}")
        if rc != 0:
            raise Fail("no usable root shell on the live serial console")

        log("Waiting for the live desktop")
        # The instance signature is looked up on every call: hc is first used
        # while waiting for Hyprland, before its instance directory exists.
        hc = ("hc() { sig=$(ls -t /run/user/1000/hypr 2>/dev/null | head -1); runuser -u liveuser -- env "
              "XDG_RUNTIME_DIR=/run/user/1000 HYPRLAND_INSTANCE_SIGNATURE=$sig hyprctl \"$@\"; }; ")
        # Ready = drawn: the bar and wallpaper surfaces exist, not merely their processes.
        g.sh(hc + "for i in $(seq 1 120); do systemctl is-active --quiet graphical.target && pgrep -x Hyprland >/dev/null "
             "&& hc layers 2>/dev/null | grep -q 'namespace: waybar' && hc layers 2>/dev/null | grep -q 'namespace: wallpaper' "
             "&& break; sleep 3; done", T.desktop + 60)
        time.sleep(5)
        rc, out = g.sh("systemctl is-active graphical.target; systemctl get-default")
        res.set("Live graphical.target", "active" in lines(out)[:1] and "graphical.target" in (out or ""), " / ".join(lines(out)))
        rc, out = g.sh("systemctl is-active sddm.service display-manager.service")
        res.set("Live SDDM", lines(out)[:2] == ["active", "active"], "sddm.service " + " / ".join(lines(out)))
        rc, out = g.sh("loginctl list-sessions --no-legend | grep -E 'liveuser.*seat0' | head -1")
        res.set("Live autologin", rc == 0 and "liveuser" in (out or ""), first_line(out) or "no liveuser session on seat0")

        rc, out = g.sh(hc + "pgrep -x Hyprland >/dev/null && echo RUNNING; "
                       "grep -qE 'no renderer for gl formats|Failed to initialize renderer state' "
                       "/run/user/1000/hypr/*/hyprland.log && echo NO_RENDERER; "
                       "hc layers | grep -oE 'namespace: (waybar|wallpaper)' | sort -u; "
                       "pgrep -x -u liveuser 'waybar|swaybg|swaync|copyq|hyprpolkitagent' -l | awk '{print $2}' | sort -u | tr '\\n' ' '")
        o = out or ""
        res.set("Live Hyprland", "RUNNING" in o and "NO_RENDERER" not in o and "namespace: waybar" in o
                and "namespace: wallpaper" in o and all(p in o for p in ("swaync", "swaybg", "copyq", "hyprpolkitagen")),
                " ".join(lines(o)))
        rc, out = g.sh(hc + "hc configerrors")
        rc2, dep = g.sh(hc + "hc deprecated-config -j")
        clean = rc == 0 and not lines(out) and (dep or "").strip() == "[]"
        res.set("Live Hyprland config", clean, "hyprctl configerrors: " + ("none" if not lines(out) else first_line(out))
                + "; deprecated options: " + ("none" if (dep or "").strip() == "[]" else first_line(dep)))
        sc.shot("live-desktop")

        # ---- installer launcher: the application-menu entry (.desktop file)
        log("Launching the installer from the application menu")
        # The bar's bold monospace label does not OCR reliably ("Install Sin
        # ationos", or nothing), so the button is recognised by what it is: the
        # one wide accent-coloured block in the bar. The launcher test below
        # proves the entry it starts.
        bar_button = sc.widest_run((0x17, 0x93, 0xd1), rows=range(4, 30), name="live-bar") >= 150
        sc.key("meta_l+d")
        time.sleep(4 if kvm_usable() else 8)
        sc.type("Install Sim")
        time.sleep(2)
        sc.shot("launcher-menu")
        sc.key("ret")
        opened = sc.wait_text("Welcome to the SimulationOS", T.ui * 2, "installer-welcome")
        rc, out = g.sh("pgrep -a -x calamares")
        cmdline_ok = "-c /usr/share/simulationos/calamares" in (out or "")
        res.set("Installer launcher", bool(opened) and cmdline_ok and bar_button,
                f"menu entry -> pkexec -> {first_line(out)[:70]}; bar button visible: {bar_button}")
        if not opened:
            rc, out = g.sh("tail -5 /home/liveuser/simulationos-install.log")
            raise Fail("Calamares did not open: " + (out or "")[-300:])

        # ---- Calamares pages
        def page(marker, name):
            got = sc.wait_text(marker, T.ui, name)
            if not got:
                res.set("Calamares UI", False, f"page '{name}' not reached")
                raise Fail(f"installer page '{name}' not reached")

        sc.key("alt+n")
        page(["The system language will be set", "Region:"], "installer-location")
        sc.key("alt+n")
        page(["Keyboard model", "Type here to test"], "installer-keyboard")
        sc.key("alt+n")
        page("Erase disk", "installer-partition")
        if not sc.click_text("Erase disk", "installer-partition-click"):
            raise Fail("could not select 'Erase disk'")
        page(["After:", "EFI system"], "installer-partition-erase")
        if ENCRYPT:
            if not sc.click_text("Encrypt system", "installer-encrypt-click"):
                raise Fail("could not tick 'Encrypt system'")
            time.sleep(1)
            # From the checkbox, Tab reaches the passphrase, then its confirmation.
            sc.key("tab"); sc.type(LUKS_PASS)
            sc.key("tab"); sc.type(LUKS_PASS)
            time.sleep(2)
            sc.shot("installer-encrypt-filled")
        layout = sc.text("installer-partition-layout")
        sc.key("alt+n")
        page("What is your name", "installer-users")
        pos = sc.find("What is your name", "installer-users-label")
        sc.click(pos[0], pos[1] + 27)                 # the name field sits under its label
        sc.type("Simulation Test")
        sc.key("tab"); sc.key("ctrl+a"); sc.type(TEST_USER)
        sc.key("tab"); sc.key("ctrl+a"); sc.type(TEST_HOST)
        sc.key("tab"); sc.type(TEST_PASS)
        sc.key("tab"); sc.type(TEST_PASS)
        time.sleep(2)
        sc.shot("installer-users-filled")
        sc.key("alt+n")
        page("This is an overview", "installer-summary")
        summary = sc.text("installer-summary-text")
        sc.key("alt+i")
        page("not be able to undo", "installer-confirm")
        res.set("Calamares UI", True, "welcome, location, keyboard, partition, users, summary navigated")
        golden = all(w in _norm(layout + summary) for w in ("btrfs", "efi"))
        log("Starting the installation" + ("" if golden else " (WARNING: summary does not show EFI + Btrfs)"))
        sc.key("alt+i")

        # ---- wait for the jobs
        deadline = time.time() + T.install
        last, failed, done = "", "", False
        while time.time() < deadline:
            time.sleep(20)
            rc, out = g.sh(THIS_RUN + "grep -c 'Installation failed' $L; "
                           "grep 'Starting job' $L | tail -1 | sed 's/.*Starting job //'; "
                           "grep -c 'installed system verified' $L", T.cmd)
            ls = lines(out) if rc is not None else []
            if len(ls) >= 3:
                if ls[1] != last:
                    last = ls[1]
                    log(f"    job {last}")
                if ls[0] != "0":
                    failed = last
                    break
            if sc.wait_text(["All done", "Installation Failed"], 0, "installer-progress") == "All done":
                done = True
                break
        sc.shot("installer-end")
        # Only the outline of the log: the serial line manages a few hundred
        # characters a second on the hosted runners.
        rc, slog = g.sh(THIS_RUN + "grep -E 'Starting job|ERROR|Installation failed|installed system verified' $L "
                        "| cut -c1-200 | tail -n 80", T.cmd * 2)
        with open(os.path.join(outdir, "calamares-session.log"), "w") as fh:
            fh.write(slog or "")
        if not done:
            rc, out = g.sh(THIS_RUN + "grep -A6 'Installation failed' $L | head -12")
            res.set("Calamares completion", False, f"failed in job {failed or last}: {' '.join(lines(out))[:260]}")
            raise Fail(f"installation failed in job {failed or last}")
        res.set("Calamares completion", "installed system verified" in (slog or ""),
                "finished page reached; target verification job passed")

        # ---- inspect what was written, from the live system
        log("Inspecting the installed disk")
        inspect_target(g, res, T)

        # ---- power off
        ser.send("systemctl poweroff")
        res.set("Shutdown", g.vm.wait_exit(T.shutdown), "live system powered off cleanly after the installation")
    finally:
        try:
            sc.shot("live-final")
        except Exception:                                # the VM may already be gone
            pass
        g.close()


def inspect_target(g, res, T):
    """Mount the freshly installed disk read-only and check each installer job's result."""
    sh = g.sh
    root = "/dev/vda2"
    rc, out = sh("lsblk -rno FSTYPE /dev/vda2")
    part_fs = first_line(out) or "?"
    if part_fs == "crypto_LUKS":
        # Calamares leaves the volume open after its umount job: use it, or open it.
        rc, out = sh(f"M=$(lsblk -rno NAME,TYPE /dev/vda2 | awk '$2 == \"crypt\" {{ print $1; exit }}'); "
                     f"if [ -n \"$M\" ]; then ln -sf \"/dev/mapper/$M\" /dev/mapper/simostest && echo OPENED; else "
                     f"printf %s '{LUKS_PASS}' | cryptsetup open --key-file - /dev/vda2 simostest && echo OPENED; fi; "
                     "cryptsetup luksDump /dev/vda2 | grep -E '^(Version|Cipher|PBKDF|Memory):' | sort -u | tr -s ' \t' ' '", T.cmd)
        if "OPENED" not in (out or ""):
            res.set("Disk encryption", False, "/dev/vda2 is LUKS but the test passphrase does not open it: " + (out or "")[-200:])
            res.set("Mount", False, "the encrypted root could not be opened")
            return
        root = "/dev/mapper/simostest"
        luks = " ".join(ln for ln in lines(out) if ln != "OPENED")
        res.set("Disk encryption", "NOT TESTED", f"installed: /dev/vda2 is LUKS ({luks}); unlocking at boot is checked in the boot phase")
    elif ENCRYPT:
        res.set("Disk encryption", False, f"'Encrypt system' was ticked, but /dev/vda2 is {part_fs}, not LUKS")
    else:
        res.set("Disk encryption", "NOT APPLICABLE", "not chosen (SIMOS_TEST_ENCRYPT=1 tests it)")
    rc, out = sh(f"lsblk -rno FSTYPE {root}")
    fs = first_line(out) or "?"
    root_opt = "ro,subvol=@" if fs == "btrfs" else "ro"
    # On Btrfs, /home is its own subvolume: mount it too, or the user's home looks missing.
    home = f" && mount -o ro,subvol=@home {root} /mnt/t/home" if fs == "btrfs" else ""
    rc, out = sh(f"mkdir -p /mnt/t && mount -o {root_opt} {root} /mnt/t && mount -o ro /dev/vda1 /mnt/t/boot/efi{home} && echo MOUNTED")
    if "MOUNTED" not in (out or ""):
        res.set("Mount", False, f"could not mount {root} and /dev/vda1: " + (out or "")[-200:])
        return
    rc, out = sh("lsblk -rno NAME,FSTYPE,PARTTYPENAME /dev/vda; blkid -o value -s PTTYPE /dev/vda")
    o = out or ""
    res.set("Partition", "vda1 vfat EFI" in o.replace("\\x20", " ") and f"vda2 {part_fs}" in o and fs in ("ext4", "btrfs")
            and "gpt" in o, " | ".join(lines(o)))
    rc, out = sh("findmnt -rno TARGET,SOURCE,FSTYPE /mnt/t; findmnt -rno TARGET,SOURCE,FSTYPE /mnt/t/boot/efi")
    res.set("Mount", len(lines(out)) == 2, " | ".join(lines(out)))   # /mnt/t/home is a separate line, not asked for
    rc, out = sh("grep -c '^NAME=\"SimulationOS\"' /mnt/t/etc/os-release; du -sxm /mnt/t | cut -f1; test -x /mnt/t/usr/bin/Hyprland && echo HYPR")
    ls = lines(out)
    res.set("unpackfs", len(ls) >= 3 and ls[0] == "1" and int(ls[1]) > 3000 and "HYPR" in ls,
            f"root filesystem {ls[1] if len(ls) > 1 else '?'} MiB, SimulationOS os-release, Hyprland present")
    rc, out = sh("cat /mnt/t/etc/machine-id; cat /etc/machine-id")
    ls = lines(out)
    res.set("Machine ID", len(ls) == 2 and re.fullmatch(r"[0-9a-f]{32}", ls[0]) is not None and ls[0] != ls[1],
            f"target {ls[0] if ls else '?'} differs from the live medium")
    rc, out = sh(f"grep -v '^#' /mnt/t/etc/fstab | grep -v '^$'; echo ---; blkid -o value -s UUID /dev/vda1 {root}")
    body, _, uuids = (out or "").partition("---")
    uu = lines(uuids)
    fst = lines(body)
    if fs == "btrfs":
        # One line per subvolume, each by the root UUID and subvol name, plus the ESP.
        want = all(any(f" {mp} " in f" {ln} " and f"subvol=/{sv}" in ln for ln in fst) for mp, sv in BTRFS_SUBVOLUMES.items())
        fstab_ok = len(uu) == 2 and want and len(fst) == len(BTRFS_SUBVOLUMES) + 1
    else:
        fstab_ok = len(uu) == 2 and len(fst) == 2
    ids, crypt_ev = uu, ""
    if part_fs == "crypto_LUKS":
        # Root by the mapper name crypttab gives this disk's LUKS volume.
        rc, out = sh("awk '!/^#/ && NF' /mnt/t/etc/crypttab; blkid -o value -s UUID /dev/vda2")
        cl = lines(out)
        ct = cl[0].split() if len(cl) >= 2 else []
        ok_ct = len(cl) == 2 and len(ct) >= 2 and ct[1] == f"UUID={cl[1]}"
        ids = uu[:1] + ([f"/dev/mapper/{ct[0]}"] if ok_ct else ["(crypttab does not name /dev/vda2's LUKS volume)"])
        crypt_ev = " | crypttab: " + (cl[0] if cl else "empty")
    res.set("fstab", fstab_ok and all(any(u in ln for ln in fst) for u in ids)
            and not re.search(r"archiso|airootfs|/run/|loop", body), " | ".join(fst) + crypt_ev)
    rc, out = sh("cat /mnt/t/etc/locale.conf | head -1; grep -c -v '^#' /mnt/t/etc/locale.gen")
    res.set("Locale", "LANG=" in (out or ""), " / ".join(lines(out)[:1]) + " (locale.gen entries: " + (lines(out)[-1] if lines(out) else "?") + ")")
    rc, out = sh("grep -h -E '^(KEYMAP|XKBLAYOUT)=' /mnt/t/etc/vconsole.conf /mnt/t/etc/default/keyboard")
    res.set("Keyboard", "KEYMAP=" in (out or "") and "XKBLAYOUT=" in (out or ""), " ".join(lines(out)))
    rc, out = sh("readlink /mnt/t/etc/localtime; readlink /etc/localtime")
    res.set("Timezone", "zoneinfo/" in first_line(out), "target /etc/localtime -> " + first_line(out))
    rc, out = sh(f"grep '^{TEST_USER}:' /mnt/t/etc/passwd; stat -c '%u %a' /mnt/t/home/{TEST_USER}; "
                 f"grep -E '^wheel:.*{TEST_USER}' /mnt/t/etc/group | cut -d: -f1; "
                 f"awk -F: '$1==\"{TEST_USER}\"{{print substr($2,1,3)}}' /mnt/t/etc/shadow; "
                 f"test -f /mnt/t/home/{TEST_USER}/.config/hypr/hyprland.lua && echo SKEL; cat /mnt/t/etc/hostname")
    o = out or ""
    res.set("User creation", f"/home/{TEST_USER}:/usr/bin/fish" in o and "1000 700" in o and "wheel" in o and "$" in o
            and "SKEL" in o and TEST_HOST in o, " | ".join(lines(o)))
    rc, out = sh("grep -c '^liveuser:' /mnt/t/etc/passwd; test -e /mnt/t/home/liveuser && echo HOME_LEFT; "
                 "grep -cE '(^|[:,])liveuser(,|$)' /mnt/t/etc/group")
    res.set("removeuser", lines(out) == ["0", "0"], "liveuser absent from passwd, group and /home")
    rc, out = sh("cd /mnt/t; for f in etc/sudoers.d/10-simulationos-live etc/polkit-1/rules.d/49-simulationos-live-nopasswd.rules "
                 "etc/sddm.conf.d/20-simulationos-live-autologin.conf etc/systemd/system/getty@tty1.service.d/autologin.conf "
                 "etc/mkinitcpio.conf.d/archiso.conf usr/local/bin/simulationos-install usr/share/simulationos/calamares "
                 "usr/lib/simulationos/calamares-compat usr/bin/calamares; do test -e $f && echo LEFT:$f; done; "
                 "awk -F: '$1==\"root\"{print \"root:\" substr($2,1,1)}' etc/shadow; "
                 "grep -rhsE '^[^#]*NOPASSWD' etc/sudoers etc/sudoers.d | head -1; cat etc/sudoers.d/10-simulationos-wheel | grep -v '^#'")
    o = out or ""
    res.set("simulationos-deloop", "LEFT:" not in o and "root:!" in o and "NOPASSWD" not in o and "%wheel ALL=(ALL:ALL) ALL" in o,
            "live sudo/polkit/autologin/archiso config and installer removed; root locked; wheel must authenticate"
            if "LEFT:" not in o else " ".join(lines(o)))
    rc, out = sh("ls -l /mnt/t/boot/vmlinuz-linux-cachyos /mnt/t/boot/initramfs-linux-cachyos.img | awk '{print $5, $9}'; "
                 "grep '^HOOKS' /mnt/t/etc/mkinitcpio.conf; lsinitcpio /mnt/t/boot/initramfs-linux-cachyos.img | grep -c archiso")
    ls = lines(out)
    res.set("Normal mkinitcpio", len(ls) == 4 and ls[-1] == "0" and "archiso" not in ls[2],
            f"{ls[2] if len(ls) > 2 else ''}; archiso files in the image: {ls[-1] if ls else '?'}")
    rc, out = sh(f"U=$(blkid -o value -s UUID {root}); grep -c \"root=UUID=$U\" /mnt/t/boot/grub/grub.cfg; "
                 "grep -c 'vmlinuz-linux-cachyos' /mnt/t/boot/grub/grub.cfg; grep -c 'initramfs-linux-cachyos.img' /mnt/t/boot/grub/grub.cfg; "
                 "find /mnt/t/boot/efi/EFI -iname '*.efi' | sed 's|/mnt/t/boot/efi/||' | sort | tr '\\n' ' '; echo; "
                 "efibootmgr | grep -i simulationos | head -1")
    ls = lines(out)
    res.set("GRUB install", len(ls) >= 5 and all(x != "0" for x in ls[:3]) and "grubx64.efi" in ls[3].lower()
            and "boot/bootx64.efi" in ls[3].lower() and "simulationos" in ls[4].lower(),
            f"grub.cfg boots linux-cachyos by root UUID; ESP: {ls[3] if len(ls) > 3 else '?'}; {ls[4] if len(ls) > 4 else 'no EFI entry'}")
    # The boot menu is SimulationOS's: its name, its theme, its kernel
    # parameters, not Arch's defaults. (cachyos-calamares' grubcfg silently
    # skipped all of this once: the menu said "Arch Linux", CI run 47431321236.)
    rc, out = sh("G=/mnt/t/boot/grub/grub.cfg; grep -c \"^menuentry 'SimulationOS\" $G; grep -c 'Arch Linux' $G; "
                 "grep -c 'themes/simulationos/theme.txt' $G; grep -c 'vmlinuz-linux-cachyos.*nowatchdog' $G; "
                 "sed -n \"s/^GRUB_TIMEOUT=//p\" /mnt/t/etc/default/grub | tr -d \"'\\\"\"")
    ls = lines(out)
    ok = len(ls) == 5 and ls[0] != "0" and ls[1] == "0" and ls[2] != "0" and ls[3] != "0" and ls[4] == "3"
    res.set("GRUB branding", ok,
            "menu entry 'SimulationOS', no 'Arch Linux', SimulationOS theme, kernel parameters, 3 s timeout" if ok else
            "menuentry SimulationOS / 'Arch Linux' / theme / nowatchdog / timeout = " + " / ".join(ls))
    rc, out = sh("readlink /mnt/t/etc/systemd/system/multi-user.target.wants/NetworkManager.service")
    res.set("NetworkManager enablement", "NetworkManager.service" in (out or ""), first_line(out))
    rc, out = sh("readlink /mnt/t/etc/systemd/system/display-manager.service; readlink /mnt/t/etc/systemd/system/default.target; "
                 "grep -A3 '^\\[Autologin\\]' /mnt/t/etc/sddm.conf | grep -E '^User=' ")
    o = out or ""
    res.set("SDDM enablement", "sddm.service" in o and "graphical.target" in o and "User=liveuser" not in o,
            " | ".join(lines(o)))
    snapshot_checks(sh, res, fs, root)
    sh("umount -R /mnt/t")


def snapshot_checks(sh, res, fs, root="/dev/vda2"):
    """The installed disk (mounted at /mnt/t): Snapper set up, a first
    snapshot that can boot (it holds grub.cfg), GRUB's snapshot menu, and
    the initramfs able to boot a read-only snapshot."""
    if fs != "btrfs":
        res.set("Snapshots", "NOT APPLICABLE", f"root is {fs}: snapshots exist only on Btrfs installs")
        return
    rc, out = sh(f"mkdir -p /mnt/top && mount -o ro,subvolid=5 {root} /mnt/top && ls /mnt/top | tr '\\n' ' '; echo; "
                 "grep -h '^SNAPPER_CONFIGS' /mnt/t/etc/conf.d/snapper; "
                 "grep -hE '^(SUBVOLUME|ALLOW_GROUPS|NUMBER_LIMIT|TIMELINE_CREATE)=' /mnt/t/etc/snapper/configs/root | tr '\\n' ' '; echo; "
                 "grep -l 'Fresh install' /mnt/top/@snapshots/*/info.xml | head -1; "
                 "N=$(grep -l 'Fresh install' /mnt/top/@snapshots/*/info.xml | head -1 | xargs -r dirname); "
                 "test -s \"$N/snapshot/boot/grub/grub.cfg\" && echo FIRST_HAS_GRUBCFG; "
                 # grub-btrfs quotes the subvolume: subvol="@snapshots/1/snapshot"
                 "grep -c 'grub-btrfs.cfg' /mnt/t/boot/grub/grub.cfg; grep -Ec 'subvol=\"?@snapshots/' /mnt/t/boot/grub/grub-btrfs.cfg; "
                 "ls /mnt/t/etc/systemd/system/*/snapper-cleanup.timer /mnt/t/etc/systemd/system/*/grub-btrfsd.service 2>/dev/null | wc -l; "
                 # The three files the simulationos-snapshot-overlay hook adds, by exact path.
                 "lsinitcpio /mnt/t/boot/initramfs-linux-cachyos.img | grep -Ec "
                 "'^(\\./)?usr/lib/(simulationos/snapshot-overlay|systemd/system/simos-snapshot-overlay\\.service|"
                 "systemd/system/initrd-root-fs\\.target\\.wants/simos-snapshot-overlay\\.service)$'; "
                 "umount /mnt/top")
    ls = lines(out)
    o = out or ""
    sub_ok = all(f"{sv} " in ls[0] + " " for sv in BTRFS_SUBVOLUMES.values()) if ls else False
    nums = [x for x in ls if x.isdigit()]
    ok = (sub_ok and 'SNAPPER_CONFIGS="root"' in o and 'ALLOW_GROUPS="wheel"' in o and 'TIMELINE_CREATE="no"' in o
          and "info.xml" in o and "FIRST_HAS_GRUBCFG" in o and len(nums) >= 4 and all(x != "0" for x in nums[:2])
          and nums[2] == "2" and nums[3] == "3")
    res.set("Snapshots", ok, "subvolumes " + (ls[0] if ls else "?") + "; Snapper for /, wheel may list; first snapshot "
            "'Fresh install' holds grub.cfg; GRUB snapshot menu; cleanup timer + grub-btrfsd enabled; overlay unit in the initramfs"
            if ok else " | ".join(ls)[:600])


def snapshot_boot(g, T, res):
    """Reboot, choose the newest snapshot in GRUB's menu by keyboard, log in,
    and check the session runs on an overlay over that snapshot.

    Menu positions (grub.cfg from this installer): 0 SimulationOS, 1 Advanced
    options, 2 UEFI Firmware Settings, 3 SimulationOS snapshots. grub-btrfs's
    list starts with a header line, then the snapshots, newest first; each
    snapshot's submenu again starts with a header, then its kernel. Returns
    whether a shell is available afterwards."""
    sc = g.screen
    g.sh(f"printf '%s\\n' '{TEST_PASS}' | sudo -S -p '' -v")
    rc, out = g.sh("snapper --jsonout -c root list | python3 -c 'import json,sys; "
                   "print(max(r[\"number\"] for r in json.load(sys.stdin)[\"root\"]))'")
    newest = first_line(out)
    log(f"Rebooting into snapshot {newest} from the GRUB menu")
    since = g.serial.mark()
    # Not typed into the serial shell (the UART drops characters; see the
    # power-off below): through the checksummed transfer, a moment ahead.
    rc, out = g.sh("sudo -n systemd-run --quiet --on-active=3 systemctl reboot", 60)
    if rc != 0:
        res.set("Snapshot boot", False, f"the reboot could not be scheduled (rc={rc}): {first_line(out)}")
        return False
    if not g.serial.wait_for(r"B+d+s+D+x+e+:? *s+t+a+r+t+i+n+g+", T.shutdown * 3, since=since):
        res.set("Snapshot boot", False, "the firmware did not start the boot loader after the reboot")
        return False
    # Stop GRUB's 3 s countdown: Up on the first entry changes nothing.
    t0 = time.time()
    while time.time() - t0 < 6:
        sc.key("up")
        time.sleep(0.3)
    sc.shot("snapshot-grub-main")
    for keys in (["down"] * 3, ["down"], ["down"]):
        for k in keys:
            sc.key(k)
            time.sleep(0.3)
        time.sleep(0.5)
        sc.shot("snapshot-grub-menu")
        sc.key("ret")
        time.sleep(1.5)
    typed = greeter_login(g, T, "boot3")
    terminal, asked, shell = (False, False, False)
    if typed:
        terminal, asked, shell = desktop_shell(g, T, "boot3")
    if not shell:
        res.set("Snapshot boot", False, f"after choosing snapshot {newest} in GRUB, no session came up")
        return False
    rc, out = g.sh("findmnt -no FSTYPE /; cat /run/simos-snapshot/subvolume; "
                   "simos snapshots | head -1")
    ls = lines(out)
    o = out or ""
    ok = bool(ls) and ls[0] == "overlay" and f"@snapshots/{newest}/snapshot" in o and f"running snapshot {newest}" in o
    res.set("Snapshot boot", ok, f"chose snapshot {newest} in the GRUB menu: / is an overlay on @snapshots/{newest}/snapshot "
            "(the initrd's RAM overlay), the session works, and simos snapshots says which snapshot is running"
            if ok else " | ".join(ls)[:400])
    return True


# ---------------------------------------------------------------- phase: boot
GREETER = ["User name", "Password", "Login"]


def unlock_disk(g, T, name):
    """Encrypted install: answer each passphrase prompt once, until the
    greeter shows. GRUB asks first (/boot is inside the encrypted root); the
    initramfs asks again only without a key file. Returns the prompts
    answered, GRUB's with the seconds it took to decrypt.

    GRUB's prompt stays on screen while it decrypts ("Attempting to decrypt
    master key..."): it must not be taken for a second prompt, or the
    passphrase lands in GRUB's menu (its "e" opens the editor)."""
    sc, answered, t0 = g.screen, [], time.time()
    grub_done = None
    while time.time() - t0 < T.boot:
        text = sc.text(f"{name}-unlock")
        if any(w in text for w in GREETER):
            break
        if grub_done is None and "Enter passphrase for hd" in text and "Attempting" not in text:
            sc.shot(f"{name}-unlock-grub")
            sc.type(LUKS_PASS)
            sc.key("ret")
            grub_done = time.time()
            answered.append("GRUB")
        elif answered == ["GRUB"] and "Attempting" not in text:
            answered[0] = f"GRUB (decrypted in {time.time() - grub_done:.0f}s or less)"
        elif "Please enter passphrase" in text and "initramfs" not in answered:
            sc.shot(f"{name}-unlock-initramfs")
            sc.type(LUKS_PASS)
            sc.key("ret")
            answered.append("initramfs")
        time.sleep(2)
    return answered


def greeter_login(g, T, name):
    """Log in at the SDDM greeter the way a person would. Returns True once typed."""
    sc = g.screen
    if not sc.wait_text(GREETER, T.boot, f"{name}-greeter", interval=5):
        return False
    time.sleep(3)
    sc.shot(f"{name}-greeter-ready")
    # Put the cursor in the user-name field explicitly: the greeter remembers
    # the last user, so which field has focus differs between boots.
    pos = sc.find("User name", f"{name}-greeter-user")
    if pos:
        sc.click(pos[0] + 40, pos[1] + 30)
    sc.key("ctrl+a")
    sc.type(TEST_USER)
    sc.key("tab")
    sc.type(TEST_PASS)
    sc.shot(f"{name}-greeter-filled")
    sc.key("ret")
    return True


def desktop_shell(g, T, name):
    """Open a terminal in the user's session and get a serial login from it.

    Returns (terminal_seen, sudo_prompt_seen, serial_ok).
    """
    sc, ser = g.screen, g.serial
    prompt = f"{TEST_USER}@{TEST_HOST}"
    terminal = False
    deadline = time.time() + T.desktop
    while time.time() < deadline and not terminal:
        time.sleep(10)
        seen = _norm(sc.text(f"{name}-desktop"))
        if any(_norm(w) in seen for w in ("User name", "Login failed")):
            continue                                   # still at the greeter
        sc.key("meta_l+ret")
        terminal = bool(sc.wait_text(prompt, T.ui, f"{name}-terminal", interval=5))
    if not terminal:
        return False, False, False
    sc.shot(f"{name}-terminal-open")
    # Real sudo, real password prompt, typed by "the user".
    # The console log still holds the prompts of the previous boot: only a
    # prompt that appears from here on is the getty being started now.
    # The user@host text first appears in fastfetch's output, while the shell
    # is still starting; keys typed then are lost (CI run 47431321236). Let
    # the shell settle, and retype on a clean line until sudo asks.
    since = ser.mark()
    asked = False
    for attempt in range(3):
        time.sleep(8 if attempt == 0 else 4)
        sc.key("ctrl+c")
        time.sleep(1)
        sc.type("sudo systemctl start serial-getty@ttyS0.service\n")
        asked = bool(sc.wait_text("password for", T.ui // 2, f"{name}-sudo-prompt", interval=3))
        if asked:
            break
        log(f"    no sudo prompt yet (attempt {attempt + 1}/3); retyping")
    if not asked:
        return terminal, False, False
    sc.type(TEST_PASS + "\n")
    if not ser.wait_for(r"l+o+g+i+n+:", T.ui * 2, since=since):
        return terminal, asked, False
    since = ser.mark()
    ser.send(TEST_USER)
    ser.wait_for(r"P+a+s+w+o+r+d+:", T.ui, since=since)
    time.sleep(1)
    ser.send(TEST_PASS)
    time.sleep(5)
    # The account's login shell is fish; the harness speaks POSIX sh. Fish
    # reads typeahead into its own buffer and drops it on exec, so nothing may
    # be sent until bash's own prompt is there (CI run 47438163580: fish echoed
    # slowly over the UART, and the lines after exec vanished with it).
    bash_up = None
    for attempt in range(3):
        since = ser.mark()
        ser.send("exec bash --noprofile --norc")
        bash_up = ser.wait_for(r"b+a+s+h+-+[0-9.]+\$+", T.ui, since=since)
        if bash_up:
            break
        log(f"    no bash prompt on the serial console yet (attempt {attempt + 1}/3)")
    if not bash_up:
        return terminal, asked, False
    time.sleep(1)
    ser.send("export PS1= PAGER=cat SYSTEMD_PAGER=cat SYSTEMD_PAGERSECURE=0 SYSTEMD_COLORS=0 TERM=dumb SIMOS_FETCH_SHOWN=1; stty -echo")
    time.sleep(2)
    rc, out = g.sh("id -un", T.cmd)
    return terminal, asked, (rc == 0 and first_line(out) == TEST_USER)


def phase_boot(args, res, outdir, T):
    disk = os.path.join(outdir, "simulationos-test.qcow2")
    if not os.path.exists(disk):
        raise Fail(f"no installed disk at {disk}; run the install phase first")

    # ============================================================ first boot
    log("Booting the installed disk ALONE (no ISO attached)")
    g = Guest(outdir, disk, None, "installed")
    sc = g.screen
    with open(os.path.join(outdir, "installed-qemu.cmd")) as fh:
        cmdline = fh.read()
    res.set("ISO detached", "media=cdrom" not in cmdline and ".iso" not in cmdline,
            "QEMU started with the qcow2 disk only (see installed-qemu.cmd)")
    try:
        prompts = unlock_disk(g, T, "boot1") if ENCRYPT else []
        # GRUB's menu is only on screen for a few seconds: capture fast, read later.
        grub_shots = []
        t0 = time.time()
        while time.time() - t0 < (25 if kvm_usable() else 90):
            grub_shots.append(sc.shot("installed-firmware"))
            time.sleep(1)
        grub_seen = False
        for path in grub_shots:
            if grub_seen or not sc.have_ocr:
                os.remove(path)
                continue
            out = subprocess.run(["tesseract", path, "stdout", "--psm", "6", "-l", "eng"], capture_output=True, text=True).stdout
            if "GRUB" in out and "SimulationOS" in out.replace(" ", ""):
                grub_seen = True
                os.replace(path, os.path.join(outdir, "installed-grub-menu.png"))
            else:
                os.remove(path)

        typed = greeter_login(g, T, "boot1")
        res.set("Installed SDDM", typed, "SDDM greeter displayed (no autologin)" if typed else "no greeter appeared")
        if not typed:
            raise Fail("the installed system did not reach the SDDM greeter")
        terminal, asked, serial_ok = desktop_shell(g, T, "boot1")
        res.set("Installed user login", terminal, f"{TEST_USER} logged in through SDDM; terminal prompt visible"
                if terminal else "no user session after entering the credentials")
        if not serial_ok:
            res.set("Installed Hyprland", terminal, "terminal opened in Hyprland, but no shell could be obtained for further checks")
            raise Fail("could not obtain a shell in the installed system")
        installed_checks(g, res, T, grub_seen, asked)
        if ENCRYPT:
            rc, out = g.sh("findmnt -rno SOURCE /; lsblk -rno TYPE \"$(findmnt -rno SOURCE / | sed 's/\\[.*//')\"; "
                           "cat /proc/cmdline")
            ls = lines(out)
            on_luks = len(ls) >= 2 and ls[0].startswith("/dev/mapper/") and ls[1] == "crypt"
            res.set("Disk encryption", on_luks and prompts[:1] and prompts[0].startswith("GRUB") and len(prompts) == 1,
                    f"passphrase asked by {' then '.join(prompts) or 'nothing'} ({len(prompts)} prompt(s)); "
                    f"root on {ls[0] if ls else '?'} ({ls[1] if len(ls) > 1 else '?'}); cmdline: "
                    + " ".join(w for w in (ls[2] if len(ls) > 2 else "").split() if "luks" in w or "crypt" in w))

        # ============================================ snapshot restore (Btrfs)
        # Break the system, go back to the first snapshot, and let the second
        # boot prove it: the damage is gone, /home is untouched, the old
        # system is kept. Through the root helper itself; the polkit verb in
        # front of it is covered by tests/test_admin.py.
        restore_n = None
        rc, out = g.sh("findmnt -no FSTYPE /.snapshots")
        if first_line(out) == "btrfs":
            rc, out = g.sh("snapper --jsonout -c root list | python3 -c 'import json,sys; "
                           "print([r[\"number\"] for r in json.load(sys.stdin)[\"root\"] if r[\"description\"]==\"Fresh install\"][0])'; "
                           "simos snapshots | head -3")
            restore_n = first_line(out) if first_line(out).isdigit() else None
            if restore_n:
                # Authenticate first (sudo needs the password here; "sudo
                # requires password" proves that), then break the system and
                # PROVE it is broken: "damage gone" after the restore means
                # nothing if the damage was never written.
                g.sh(f"printf '%s\\n' '{TEST_PASS}' | sudo -S -p '' -v")
                rc, out = g.sh("echo kept > ~/restore-test-keep; sudo -n sh -c 'echo broken > /etc/simos-restore-test'; "
                               "test -e /etc/simos-restore-test && echo DAMAGED")
                if "DAMAGED" not in (out or ""):
                    res.set("Snapshot restore", False, "could not break the system for the test: " + " | ".join(lines(out))[:300])
                    restore_n = None
            if restore_n:
                rc, out = g.sh(f"sudo -n /usr/lib/simulationos/snapshot-restore {restore_n}", 120)
                if rc != 0:
                    res.set("Snapshot restore", False, f"snapshot-restore {restore_n} failed: {(out or '')[-300:]}")
                    restore_n = None
            else:
                res.set("Snapshot restore", False, "no 'Fresh install' snapshot listed: " + " | ".join(lines(out))[:300])
        else:
            res.set("Snapshot restore", "NOT APPLICABLE", "root is not Btrfs: snapshots exist only on Btrfs installs")

        # ========================================================= second boot
        log("Rebooting the installed system")
        rc, boot1 = g.sh("cat /proc/sys/kernel/random/boot_id")
        since = g.serial.mark()
        g.serial.send("sudo -n systemctl reboot")
        # Stopping the session takes a while, and until it has, the old desktop
        # is still on screen. The firmware announces the new boot on the serial
        # console; only then is a greeter the new system's greeter.
        t_reboot = time.time()
        if not g.serial.wait_for(r"B+d+s+D+x+e+", T.shutdown * 3, since=since):
            log("    no firmware message after the reboot request; continuing")
        log(f"    shutdown for the reboot took {time.time() - t_reboot:.0f}s")
        time.sleep(5)
        if ENCRYPT:
            log("    unlocked: " + (" then ".join(unlock_disk(g, T, "boot2")) or "no passphrase prompt"))
        typed = greeter_login(g, T, "boot2")
        terminal, asked, serial_ok = (False, False, False)
        if typed:
            terminal, asked, serial_ok = desktop_shell(g, T, "boot2")
        ok2, ev = False, "the system did not come back to a usable session after reboot"
        if serial_ok:
            rc, out = g.sh("cat /proc/sys/kernel/random/boot_id; systemctl is-active graphical.target sddm.service NetworkManager.service; "
                           "pgrep -x Hyprland >/dev/null && echo HYPR; test -e /run/archiso && echo ARCHISO")
            ls = lines(out)
            ok2 = bool(ls) and ls[0] != first_line(boot1) and ls[1:4] == ["active"] * 3 and "HYPR" in ls and "ARCHISO" not in ls
            ev = "new boot id; graphical.target, SDDM, NetworkManager active; Hyprland session running" if ok2 else " | ".join(ls)
            if restore_n:
                g.sh(f"printf '%s\\n' '{TEST_PASS}' | sudo -S -p '' -v")    # a new boot: no sudo session yet
                rc, out = g.sh("test -e /etc/simos-restore-test && echo DAMAGE_LEFT; cat ~/restore-test-keep; findmnt -no SOURCE /; "
                               # The first snapshot is the installed system, without the installer (#91).
                               "for f in /usr/share/simulationos/calamares /usr/lib/simulationos/calamares-compat; do "
                               "test -e $f && echo INSTALLER_LEFT:$f; done; "
                               "sudo -n test -s /boot/grub/grub-btrfs.cfg && echo SNAPSHOT_MENU; "
                               "sudo -n sh -c 'mount -o ro,subvolid=5 $(findmnt -no SOURCE /.snapshots | sed \"s/\\[.*//\") /mnt "
                               "&& ls /mnt; umount /mnt'")
                o = out or ""
                ok_r = "DAMAGE_LEFT" not in o and "INSTALLER_LEFT" not in o and "kept" in o and "[/@]" in o and "@replaced-" in o and "SNAPSHOT_MENU" in o
                res.set("Snapshot restore", ok_r, f"went back to snapshot {restore_n} ('Fresh install'): the change made after it is "
                        "gone, no installer files came back, the file in /home is still there, root is the new @, "
                        "the old system is kept as @replaced-…, "
                        "the boot menu still lists the snapshots"
                        if ok_r else " | ".join(lines(o))[:400])
            # What, if anything, held up the shutdown of the previous boot.
            rc, out = g.sh("journalctl -b -1 --no-pager -o short-monotonic 2>&1 | grep -iE 'timed out|stop job|SIGKILL|Killing process|"
                           "Failed with result|Reached target.*(Shutdown|Reboot)|System is rebooting' | cut -c1-170 | tail -n 14")
            for ln in lines(out):
                log("    previous shutdown: " + ln)
        res.set("second reboot", ok2, ev)
        if restore_n and not serial_ok:
            res.set("Snapshot restore", False, f"after going back to snapshot {restore_n}, the system did not come back to a session")

        # ===================================== third boot: a snapshot, from GRUB
        # The way a person gets out of a broken update: pick a snapshot in the
        # boot menu. It is read-only; the initrd puts a RAM overlay on it so
        # the session works (simos-snapshot-overlay.service).
        if serial_ok and restore_n and ENCRYPT:
            # Its keys for GRUB's menu would land in GRUB's passphrase prompt.
            res.set("Snapshot boot", "NOT APPLICABLE", "not run on an encrypted disk yet; the unencrypted install test runs it")
        elif serial_ok and restore_n:
            serial_ok = snapshot_boot(g, T, res)
        elif serial_ok:
            res.set("Snapshot boot", "NOT APPLICABLE", "root is not Btrfs: snapshots exist only on Btrfs installs")

        # ============================================================ power off
        if serial_ok:
            g.sh(f"printf '%s\\n' '{TEST_PASS}' | sudo -S -p '' -v")
            # Typing 'systemctl poweroff' straight into the serial shell is not
            # reliable: the emulated UART drops or repeats characters, and a
            # mangled line sat unexecuted for minutes (CI run 37604190727), only
            # running when later input arrived. So the command goes through the
            # checksummed transfer like every other one, scheduled a moment
            # ahead so that the answer gets out before the guest goes down.
            rc, out = g.sh("sudo -n systemd-run --quiet --on-active=10 systemctl poweroff", 60)
            t_off = time.time()
            if rc != 0 and g.vm.alive():
                res.set("shutdown", False, f"the power-off could not be scheduled in the guest (rc={rc}): {first_line(out)}")
            else:
                off = g.vm.wait_exit(T.shutdown * 3)
                if not off:
                    try:
                        rc, out = g.sh("uptime -p; systemctl list-jobs --no-pager | head -n 8; "
                                       "journalctl -n 12 --no-pager -o short-monotonic | cut -c1-170", 30)
                        for ln in lines(out):
                            log("    guest: " + ln)
                    except Exception as e:
                        log(f"    the guest shell did not answer ({e})")
                took = f"{time.time() - t_off:.0f}s"
                res.set("shutdown", off, f"systemctl poweroff completed; the VM exited by itself after {took}"
                        if off else f"the VM was still running {took} after 'systemctl poweroff'")
    finally:
        try:
            sc.shot("installed-final")
        except Exception:
            pass
        g.close()


def installed_checks(g, res, T, grub_seen, sudo_asked):
    """Assertions on the running installed system, as the installed user."""
    sh = g.sh

    # sudo must require authentication BEFORE we authenticate.
    rc, out = sh("sudo -k; sudo -n true")
    refused = rc != 0
    rc, out = sh(f"printf '%s\\n' '{TEST_PASS}' | sudo -S -p '' -v && sudo -n id -u")
    res.set("sudo requires password", refused and first_line(out) == "0",
            f"'sudo -n true' refused without a password; works after entering it"
            + ("; password prompt seen in the terminal" if sudo_asked else ""))

    rc, out = sh("uname -r; cat /proc/cmdline; efibootmgr 2>/dev/null | grep -E '^BootCurrent|SimulationOS' | head -2")
    o = out or ""
    res.set("Installed linux-cachyos", "cachyos" in first_line(o) and "vmlinuz-linux-cachyos" in o, f"kernel {first_line(o)}")
    # On Btrfs the kernel path includes the root subvolume: BOOT_IMAGE=/@/boot/...
    res.set("Installed GRUB boot", bool(re.search(r"BOOT_IMAGE=(/@)?/boot/vmlinuz-linux-cachyos ", o)) and "root=UUID=" in o,
            ("GRUB menu seen on screen; " if grub_seen else "") + "kernel command line set by GRUB: "
            + (lines(o)[1] if len(lines(o)) > 1 else ""))
    rc, out = sh("findmnt -rno SOURCE,FSTYPE /; findmnt -rno SOURCE,FSTYPE /boot/efi; test -e /run/archiso && echo ARCHISO; "
                 "sudo -n lsinitcpio /boot/initramfs-linux-cachyos.img | grep -c archiso; "
                 "grep -rs archiso /etc/mkinitcpio.conf /etc/mkinitcpio.conf.d /etc/mkinitcpio.d | head -1")
    ls = lines(out)
    res.set("Installed initramfs", len(ls) >= 3 and re.match((r"/dev/mapper/\S+" if ENCRYPT else "/dev/vda2") + r"(\[/@\])? (ext4|btrfs)$", ls[0]) and "vfat" in ls[1] and "ARCHISO" not in ls and "0" in ls[2:3],
            f"root on {ls[0] if ls else '?'}, ESP {ls[1] if len(ls) > 1 else '?'}; no archiso in image or config; /run/archiso absent")
    rc, out = sh("systemctl is-system-running; systemctl get-default; systemctl --failed --no-legend --plain | awk '{print $1}'; "
                 "echo ---; systemctl --user --failed --no-legend --plain | awk '{print $1}'")
    sysp, _, userp = (out or "").partition("---")
    sl = lines(sysp)
    failed_units = sl[2:] + lines(userp)
    res.set("Installed systemd", len(sl) >= 2 and sl[0] in ("running", "degraded", "starting") and sl[1] == "graphical.target",
            f"state {sl[0] if sl else '?'}, default target {sl[1] if len(sl) > 1 else '?'}")
    why = ""
    if failed_units:
        rc, out = sh("for u in " + " ".join(failed_units[:3]) + "; do systemctl show -p Result,ExecMainStatus --value $u | tr '\\n' ' '; "
                     "{ journalctl -b -u $u --no-pager -o cat; journalctl -b --user -u $u --no-pager -o cat; } 2>/dev/null | tail -4; done")
        why = " :: " + " | ".join(lines(out))[:600]
    res.set("System health", not failed_units and sl[:1] == ["running"],
            "no failed system or user units" if not failed_units else "failed units: " + " ".join(failed_units) + why)
    rc, out = sh("systemctl is-active sddm.service; systemctl is-enabled sddm.service; "
                 "grep -rhsE '^User=.+' /etc/sddm.conf /etc/sddm.conf.d | head -1")
    ls = lines(out)
    res.set("Installed SDDM", ls[:2] == ["active", "enabled"] and len(ls) == 2,
            "sddm active and enabled; greeter shown; no autologin user configured")
    rc, out = sh(f"id {TEST_USER}; loginctl list-sessions --no-legend | grep -E '{TEST_USER}.*seat0' | head -1; "
                 f"stat -c '%U %a' /home/{TEST_USER}; uname -n")
    o = out or ""
    res.set("Installed user login", "wheel" in o and "seat0" in o and f"{TEST_USER} 700" in o and TEST_HOST in o,
            " | ".join(lines(o))[:300])

    hc = "export XDG_RUNTIME_DIR=/run/user/$(id -u); export HYPRLAND_INSTANCE_SIGNATURE=$(command ls -t $XDG_RUNTIME_DIR/hypr | head -1); "
    rc, out = sh(hc + "pgrep -x Hyprland >/dev/null && echo RUNNING; { hyprctl configerrors; hyprctl deprecated-config -j | grep -v '^\\[\\]$'; } | grep -c .; "
                 "hyprctl layers | grep -oE 'namespace: (waybar|wallpaper)' | sort -u | tr '\\n' ' '; echo; "
                 "pgrep -x -u $(id -u) 'waybar|swaybg|swaync|copyq|hyprpolkitagent' -l | awk '{print $2}' | sort -u | tr '\\n' ' '; echo; "
                 "hyprctl getoption input:kb_layout | head -1; grep -rl -E 'liveuser|/mnt/m\\.2' ~/.config 2>/dev/null | head -1")
    ls = lines(out)
    o = out or ""
    res.set("Installed Hyprland", "RUNNING" in ls[:1] and ls[1:2] == ["0"] and "namespace: waybar" in o and "namespace: wallpaper" in o
            and all(p in o for p in ("swaync", "swaybg", "copyq", "hyprpolkitagen")) and "liveuser" not in ls[-1],
            f"Hyprland running for {TEST_USER}, 0 config errors or deprecated options, bar + wallpaper drawn; components: {ls[3] if len(ls) > 3 else '?'}")

    rc, out = sh("systemctl is-enabled NetworkManager.service; systemctl is-active NetworkManager.service; nmcli -t -f STATE general; "
                 "nmcli -t -f DEVICE,STATE device | head -2 | tr '\\n' ' '; echo; getent hosts archlinux.org | head -1")
    ls = lines(out)
    res.set("Network", ls[:2] == ["enabled", "active"] and "connected" in (ls[2] if len(ls) > 2 else "") and "archlinux.org" in (out or ""),
            " | ".join(ls))
    rc, out = sh("systemctl --user is-active pipewire.service wireplumber.service pipewire-pulse.service | tr '\\n' ' '; echo; "
                 "wpctl status | grep -E 'PipeWire|Sinks|Dummy|Built-in|Speaker|Audio' | head -4 | tr '\\n' ' '")
    ls = lines(out)
    res.set("Audio", ls[:1] == ["active active active"] and "PipeWire" in (out or ""),
            "pipewire, wireplumber, pipewire-pulse active; " + (ls[1][:160] if len(ls) > 1 else ""))

    rc, out = sh("id liveuser 2>&1 | head -1; test -e /home/liveuser && echo HOME_LEFT; grep -c liveuser /etc/passwd /etc/group /etc/shadow 2>/dev/null")
    res.set("liveuser absent", "no such user" in (out or "") and "HOME_LEFT" not in (out or ""), first_line(out))
    rc, out = sh("grep -rhsE 'liveuser' /etc/sddm.conf /etc/sddm.conf.d /etc/systemd/system/getty@tty1.service.d 2>/dev/null | head -2; "
                 "test -e /etc/sddm.conf.d/20-simulationos-live-autologin.conf && echo LEFT")
    res.set("live autologin absent", not lines(out), "no liveuser autologin in SDDM or getty configuration")
    rc, out = sh("sudo -n sh -c \"grep -rhsE '^[^#]*NOPASSWD' /etc/sudoers /etc/sudoers.d; ls /etc/polkit-1/rules.d\"")
    res.set("NOPASSWD absent", rc == 0 and "NOPASSWD" not in (out or "") and "49-simulationos-live" not in (out or ""),
            "no NOPASSWD sudo rule and no live polkit rule")
    rc, out = sh("sudo -n passwd -S root")
    res.set("root locked", len((out or "").split()) > 1 and (out or "").split()[1] in ("L", "LK"), first_line(out))

    rc, out = sh("grep -E '^SigLevel' /etc/pacman.conf | head -1; sudo -n pacman -Sy 2>&1 | tail -2 | tr '\\n' ' '; echo; "
                 "pacman -Si linux-cachyos 2>/dev/null | grep -E '^(Repository|Version)' | tr -s ' ' | tr '\\n' ' '; echo; "
                 "pacman -Q cachyos-calamares 2>&1 | head -1; pacman -Qk 2>/dev/null | grep -v ' 0 missing' | head -5 | tr '\\n' ';'", T.cmd * 4)
    ls = lines(out)
    o = out or ""
    res.set("pacman", "Required" in ls[0] and "Repository : cachyos" in o and "was not found" in o,
            f"{ls[0]}; database sync ok; linux-cachyos resolvable from [cachyos]; installer package removed; "
            + ("missing files: " + ls[-1][:160] if "missing" in ls[-1] else "pacman -Qk clean"))

    # Installer choices must have persisted on the running system.
    rc, out = sh("timedatectl show -p Timezone --value; cat /etc/locale.conf | head -1; localectl status | grep -E 'Keymap|X11 Layout' | tr -s ' ' | tr '\\n' ' '")
    ls = lines(out)
    if len(ls) >= 2 and (ls[0] in ("UTC", "") or "LANG=" not in ls[1]):
        res.set("Timezone", False, f"running system reports timezone '{ls[0]}'")
    log("    installed settings: " + " | ".join(ls))


# ----------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="SimulationOS installation acceptance test")
    ap.add_argument("iso", nargs="?", help="ISO to test (default: newest out/simulationos-*.iso)")
    ap.add_argument("--phase", choices=("all", "install", "boot"), default="all")
    ap.add_argument("--out", default=os.path.join(os.environ.get("SIMOS_OUT_DIR", os.path.join(REPO, "out")), "install-test"))
    args = ap.parse_args()

    for tool in ("qemu-system-x86_64", "qemu-img", "tesseract"):
        if not shutil.which(tool):
            sys.exit(f"install-test: required tool not found: {tool}")
    if args.phase != "boot":
        if not args.iso:
            isos = sorted(glob.glob(os.path.join(os.path.dirname(args.out), "simulationos-*.iso")), key=os.path.getmtime)
            args.iso = isos[-1] if isos else None
        if not args.iso or not os.path.isfile(args.iso):
            sys.exit("install-test: no ISO given and none found in out/")

    outdir = args.out
    os.makedirs(outdir, exist_ok=True)
    res = Results(outdir)
    if args.phase == "boot" and os.path.exists(os.path.join(outdir, "results.json")):
        with open(os.path.join(outdir, "results.json")) as fh:
            res.data.update(json.load(fh).get("checks", {}))
    else:
        for old in glob.glob(os.path.join(outdir, "*.png")) + glob.glob(os.path.join(outdir, "*.log")):
            os.remove(old)

    T = Timeouts()
    log(f"Acceleration: {'KVM' if kvm_usable() else 'TCG emulation (slow; timeouts scaled)'}; results in {outdir}")
    stopped = ""
    try:
        if args.phase in ("all", "install"):
            phase_install(args, res, outdir, T)
        if args.phase in ("all", "boot"):
            phase_boot(args, res, outdir, T)
    except Fail as exc:
        stopped = str(exc)
        log(f"\033[31mSTOPPED: {stopped}\033[0m")
    except Exception as exc:                              # harness error: report, never hide
        stopped = f"harness error: {exc!r}"
        log(f"\033[31m{stopped}\033[0m")
        import traceback
        traceback.print_exc()
    res.save()

    scope = MATRIX
    if args.phase == "install":
        scope = MATRIX[:MATRIX.index("ISO detached")]
    elif args.phase == "boot":
        scope = MATRIX[MATRIX.index("ISO detached"):]
    print("\n== installation acceptance matrix")
    for key in MATRIX:
        val = res.data[key]
        colour = {"VERIFIED": "\033[32m", "FAILED": "\033[31m"}.get(val["status"], "\033[33m")
        print(f"  {colour}{val['status']:<10}\033[0m {key:<28} {val['evidence'][:150]}")
    bad = res.failed(scope)
    print()
    if bad or stopped:
        if stopped:
            print(f"stopped at: {stopped}")
        print("not verified: " + ", ".join(bad))
        print("\033[31mSIMULATIONOS INSTALLATION ACCEPTANCE FAILED\033[0m")
        sys.exit(1)
    print("\033[32mSIMULATIONOS INSTALLATION ACCEPTANCE PASSED\033[0m"
          + ("" if args.phase == "all" else f" (phase: {args.phase})"))


if __name__ == "__main__":
    main()
