# ADR 0022 - Simulation Core: a shared library and one command, not a daemon

**Status:** accepted · 2026-12-05

## Problem
The desktop is a set of small `simos-*` commands (ADR 0019). That keeps it
light and easy to read, but the next features (command center, diagnostics,
network radar, snapshots, system history, workspaces, scenarios) all need the
same things: read the machine's state, read and validate settings, run a
privileged step safely, report errors the same way. Written separately, each
would parse `/proc`, `simos.conf` and `nmcli` output its own way, and each
would invent its own way to become root. That is how desktops become a pile
of scripts that disagree.

## Requirements
1. One place that knows how to read each kind of system state, with typed
   results and tests.
2. A stable contract that the bar, shell scripts, Settings, the command
   center and CI can all use.
3. No new resident memory or CPU at rest (section 4 of
   [system-map.md](../system-map.md): the desktop idles at 0.2 % of a core).
4. Privileged operations only through a small, enumerated, validated
   interface, never a shell built from user input.
5. Works with what is already on the image; no new runtime, no build step in
   the ISO.
6. Every existing command keeps working while features move over.

## Options considered

| Option | For | Against |
|---|---|---|
| **A. A resident daemon** with a D-Bus API (the model of GNOME Settings Daemon, KDE's KDED, COSMIC's settings daemon) | one cache of state, push updates, a natural place for policy | a process at rest for every user; a lifecycle to supervise; D-Bus API design and versioning before a single feature ships; most of our reads are cheap enough to do on demand |
| **B. A shared library + one CLI**, short-lived, event subscriptions only where something must react | zero cost at rest; trivially testable; scripts and apps share code; same shape as `nmcli`, `hyprctl`, `systemctl` | no shared cache (each caller reads fresh, acceptable at our read costs); watchers that must react need their own small process |
| **C. Keep separate scripts** | nothing to build | the problem above |
| **D. Rewrite in Rust or Go** | speed, types | a toolchain in the build, a second language next to Python/bash, and nothing we measured is CPU-bound |

How others do it, and what we take from it:
- **macOS** keeps state in system daemons, but its user-facing tools
  (Activity Monitor, `scutil`, `networksetup`, `tmutil`) are thin front ends
  over them, and the command-line tools are the stable contract for
  scripting. We take the "every capability has a CLI" half.
- **NetworkManager** is the model of option B done well on Linux: `nmcli`
  with a terse machine-readable mode (`-t`) is the contract that scripts,
  applets and tests share; the GUI is one client among several.
- **systemd** tools (`systemctl`, `journalctl`, `loginctl`) all offer JSON
  output, which is what we adopt for every `simos` verb.
- **polkit** is how GNOME, KDE and COSMIC let a desktop ask for one specific
  privileged action instead of running as root; we use it the same way.

## Decision
**Option B.**

```
/usr/lib/simulationos/simos/        the Python package ("Simulation Core")
    system.py      CPU, memory + pressure (PSI), disks, power, GPU, processes
    net.py         interfaces, addresses, routes, DNS, connectivity, latency
    diagnose.py    deterministic checks → findings with evidence
    history.py     what changed: pacman log, theme/settings backups
    ...            one module per capability, added with its feature
/usr/local/bin/simos                one command: simos <area> <verb> [--json]
/usr/local/bin/simos-admin          root helper, run only through pkexec
/usr/share/polkit-1/actions/org.simulationos.admin.policy
```

- **Contract.** `simos <area> <verb> --json` prints one JSON document;
  without `--json`, readable text. Exit status 0 = ok, 1 = the answer is
  "there is a problem", 2 = usage, 3 = not available on this machine (no
  battery, no NVIDIA, not Btrfs). Field names are documented in
  [docs/core.md](../core.md) and are only ever added to, never renamed.
- **Reading.** Modules read the kernel's own interfaces (`/proc`, `/sys`,
  `/proc/pressure`) and the tools that own the data (`nmcli`, `systemctl`,
  `pacman`, `hyprctl`, `flatpak`), and return dataclasses. They never change
  anything.
- **Not waking hardware.** Reading must not change the machine's state. The
  NVIDIA GPU is only queried when its PCI runtime status is already
  `active`, because `nvidia-smi` wakes a sleeping dGPU (seconds of
  latency, battery drain).
- **Privilege.** `simos-admin VERB ARGS` runs as root through `pkexec`, with
  one polkit action per verb so the password dialog says what will happen.
  Verbs are an allow-list; every argument is validated against a pattern or
  an enumerated set; nothing is passed to a shell. Each call is logged to the
  journal (`SYSLOG_IDENTIFIER=simos-admin`). The desktop never runs as root.
- **Reacting.** Where something must react (the bar, the island, warnings),
  it blocks on the event source: Hyprland's socket 2, `nmcli monitor`, PSI
  triggers (`/proc/pressure/*`), inotify. No new polling loops.
- **Settings.** `simos.conf` stays the format. A schema in the package
  (key, type, default, range) becomes the single source for defaults,
  validation (CI and at load) and Settings' ranges, replacing the ad-hoc
  checks in `validate-profile.sh` over time.
- **Errors and logs.** Commands print what went wrong and what to do; detail
  goes to the journal under the command's identifier. No log files of our
  own, and no personal data (file names, SSIDs, addresses) in logs.

## Consequences
- **Performance:** nothing new runs at rest. A `simos` call costs a Python
  start (~25 ms, measured) plus the reads; the command center keeps one process while
  its window is open and stops updating when hidden.
- **Security:** one audited entry point for root, visible in the polkit
  policy; the rest is unprivileged and read-only by default.
- **Maintenance:** state is parsed once, with unit tests against recorded
  `/proc` and tool outputs (`tests/`), run in CI. Bash commands can move to
  `simos` calls one at a time; nothing is rewritten for its own sake.
- **Migration:** if a feature later needs a shared cache or push updates
  that one process cannot give (for example several clients watching the
  same expensive probe), a small user service can expose the same modules
  over D-Bus without changing their code or the CLI contract.

## Sources
- NetworkManager, `nmcli(1)`: terse output and `nmcli networking
  connectivity check` - https://man.archlinux.org/man/nmcli.1.en
- Linux kernel, PSI - Pressure Stall Information:
  https://docs.kernel.org/accounting/psi.html
- polkit(8), actions and authorization: https://man.archlinux.org/man/polkit.8
- Apple, Activity Monitor memory pressure:
  https://support.apple.com/guide/activity-monitor/view-memory-usage-actmntr1004/mac
