# Simulation Core

The shared base of the SimulationOS desktop: a Python package that reads
the machine's state, and the `simos` command that is its stable contract.
Why it is built this way: [ADR 0022](adr/0022-simulation-core.md).

```
/usr/lib/simulationos/simos/   the package
    system.py                  CPU, memory + pressure, disks, power, temperature, GPUs, traffic, apps
    diagnose.py                health checks → findings with evidence
    admin.py                   the root verbs and their argument rules
    config.py                  the simos.conf schema: type, default, range of every key
    history.py                 what changed: pacman's log, SimulationOS backups, failed units
    network.py                 network radar: where the connection breaks
    boot.py                    boot timings, phase by phase
    focus.py                   focus profiles: parsed and validated
    workspaces.py              workspace layouts: save and restore
    scenarios.py               scenarios: a setup for a kind of work
    hyprevents.py              Hyprland's event socket: wait for changes instead of asking
    kdecolors.py               the theme as a KDE colour scheme and a qt6ct palette (Dolphin, Ark)
    i18n.py                    messages in the user's language: _() and ngettext() (docs/translating.md)
    regdom.py                  the Wi-Fi regulatory country: the file, and the country of a time zone
    snapshots.py               system snapshots (Snapper on Btrfs): what can I go back to?
/usr/local/bin/simos           the command
/usr/local/bin/simos-admin     the root helper, run through pkexec
/usr/share/polkit-1/actions/org.simulationos.admin.policy
/usr/local/bin/simos-center    the command center (first client)
tests/                         unit tests (python3 -m unittest, in tests/)
```

## Rules for every module

1. **Read, never change.** A module returns dataclasses. Changing the
   system is done by commands, with the user's consent, through argv lists
   (never a shell string). Root goes through `simos-admin` only.
2. **Never wake hardware to measure it.** A runtime-suspended GPU is
   reported as asleep. Anything with a cost (a subprocess, a disk walk) is
   skipped by `Sampler.sample(slow=False)`.
3. **Testable.** Every reader takes `root` (default `/`) so tests run on a
   generated tree; subprocess calls take an injectable `run`.
4. **Plain words, honest confidence.** Findings say what was observed;
   a cause is `verified` only when the evidence shows it directly.

## The command

```
simos system [--json] [--no-apps]
simos health [--json]
simos version [--json]
```

| Exit status | Meaning |
|---|---|
| 0 | ok |
| 1 | a problem was found (`health`) |
| 2 | usage error |
| 3 | not available on this machine |

Text output is for people and may change. **JSON output is the contract:**
fields are only ever added. If one ever has to be removed or renamed, `API`
in `simos/__init__.py` goes up and `simos version --json` reports it.

### `simos system --json`

| Field | Type | Meaning |
|---|---|---|
| `time` | number | Unix time of the reading |
| `uptime` | number | seconds since boot |
| `cpu.model`, `cpu.cores` | string, int | processor name, hardware threads |
| `cpu.percent` | number | busy share of all cores since the previous reading, 0-100 |
| `cpu.per_core` | number[] | the same per core |
| `cpu.frequency_mhz` | number | average current frequency |
| `cpu.load` | number[3] | load average 1/5/15 min |
| `cpu.pressure`, `memory.pressure`, `io_pressure` | Pressure | see below |
| `memory.total`, `.available`, `.used`, `.cached` | bytes | `used` = total − available: what apps really hold |
| `memory.used_percent` | number | |
| `memory.swap_total`, `.swap_used` | bytes | |
| `memory.zram` | bool | swap is compressed memory, not disk |
| `temperatures[]` | `{label, celsius, high, critical}` | the CPU package first |
| `disks[]` | `{mount, device, fstype, total, free, used_percent}` | real filesystems, one per device; `free` is what you can use |
| `power.on_ac` | bool or null | null: no mains supply reported |
| `power.batteries[]` | `{name, percent, status, health, watts, hours_left}` | `health`: full charge now vs. design, % |
| `power.profile` | string or null | power-profiles-daemon profile |
| `gpus[]` | `{card, vendor, driver, awake, percent, memory_used, memory_total, celsius}` | values null when they could not be read without waking the GPU |
| `network` | `{iface: {rx, tx}}` | bytes per second, loopback excluded |
| `apps[]` | `{name, pid, pids, memory, percent, command, kind}` | see below |

**Pressure** (`{resource, some10, some60, some300, full10, full60, full300,
available}`): the share of the last 10/60/300 seconds in which at least one
task (`some`) or every task (`full`) waited for the resource, in percent,
from the kernel's PSI ([docs](https://docs.kernel.org/accounting/psi.html)).
It answers "is the machine coping?" better than "how much is used".

**Apps** are what a person thinks of as one program: the process they
started and everything it started (a browser's tabs, a terminal's shell),
your processes only. `kind` is `app`, `desktop` (the compositor, bar, panel
and SimulationOS helpers, as one entry) or `service` (your systemd units:
sound, portals, D-Bus, as one entry). Only `app` entries may be offered for
ending. `memory` is private memory (RssAnon + RssShmem).

### `simos health --json`

```json
{"verdict": "ok|warning|problem", "summary": "one sentence",
 "findings": [Finding, ...]}
```

A **Finding**:

| Field | Meaning |
|---|---|
| `id` | stable identifier, e.g. `memory-pressure`, `disk-full:/` |
| `severity` | `info`, `warning` or `problem` |
| `title` | one plain sentence |
| `detail` | why it matters |
| `confidence` | `observed` (a fact, no cause claimed) · `likely` (a probable cause from indirect evidence) · `verified` (the evidence shows the cause) |
| `evidence[]` | what was read, and its value |
| `cause` | the probable or verified cause, or null |
| `actions[]` | `{label, command (argv), changes, needs_admin}` |

Checks and their thresholds are named constants in `diagnose.py`:

| Check | Source | Notes |
|---|---|---|
| memory, CPU, disk stalls | PSI | pressure, not "how much is used" |
| disk space | `statvfs` | % and an absolute minimum |
| temperature | hwmon | against the chip's own limit |
| battery wear | power_supply | information, not an alarm |
| your settings | `simos.conf` + schema | lines that have no effect |
| network | `simos network` | the first broken step, with its fix |
| GPU driver | `/sys/bus/pci` | a display controller with no driver bound |
| failed services | `systemctl --failed` (system and user) | restart: user units directly, system units through `simos-admin` |
| crashes | `coredumpctl list --json=short` (3 days) | a warning when one program crashed 3+ times |
| critical boot messages | `journalctl -b -p 0..2` | auth messages (a mistyped password) excluded; `err` level is too often harmless to report |

The last three run commands, so the Command Center runs them every 15th
refresh (`slow_findings()`), not every 2 s. `simos-doctor` shows all of these
first (same CLI: `--quiet`, `--notify`), then its own checks of the
SimulationOS configuration (Hyprland config, the desktop's daemons, audio,
GPU power management, updates, fonts).

## Network radar: `simos network`

```
simos network [--json] [--recheck] [--devices]     exit 1 when a step is broken
```

Walks the chain in order and **stops at the first broken step**, with a
plain sentence and its evidence:

| Step | Checked with | Broken means |
|---|---|---|
| `link` | `nmcli device` (and `nmcli radio wifi`) | Wi-Fi off, cable unplugged, or not connected |
| `address` | `ip -j addr` | connected, but DHCP gave no address |
| `gateway` | `ip -j route`, one `ping` to the router | no default route (a router that ignores ping is *not* a failure) |
| `dns` | `/etc/resolv.conf`, `getent ahosts archlinux.org` | no DNS server, or it does not answer |
| `internet` | NetworkManager's connectivity check ([nmcli(1)](https://man.archlinux.org/man/nmcli.1.en): none / portal / limited / full / unknown) | the network works, nothing beyond it does |
| `portal` | the same check | a sign-in page is in the way; the fix opens it |

`--recheck` makes NetworkManager test again instead of reporting its last
result. If its check is turned off (`unknown`), the internet step is
reported as not checked rather than guessed.

Also reported: devices, addresses, gateway and its latency, DNS servers,
Wi-Fi network, signal, band (2.4/5/6 GHz), channel and security (from
`nmcli device wifi list --rescan no`: no scan is started), active VPNs.

**What it sends:** one ping to your router, one name lookup, and
NetworkManager's own check (on Arch, `ping.archlinux.org`). Nothing else.
`--devices` lists the devices this computer already exchanged packets with,
from the kernel's neighbour table (`ip neigh`): **nothing is scanned**, so
silent devices are not listed. Active discovery is deliberately not built in.

`simos health` includes the radar's finding (with a fix per step: turn Wi-Fi
on, reconnect, open the sign-in page, check again). The Command Center shows
it under *Connection*, checked when it opens, when NetworkManager reports a
change (`nmcli monitor`, so no polling) and on Ctrl+R; `simos-center
--network` opens it expanded (search: "Why doesn't the internet work").

## Scenarios: `simos scenario`

```
simos scenario [list] [--json]
simos scenario apply NAME [--yes] [--json]   without --yes: only shows what it would do
simos scenario leave
```

A scenario (`/etc/xdg/simulationos/scenarios.conf`; a section in
`~/.config/simulationos/scenarios.conf` replaces one) names `windows`
(`WORKSPACE:APP`, the same app twice for two windows), `install` (packages
offered when one of those apps is missing: `sudo pacman -S --needed …` is
shown, never run), a `focus` profile and a desktop `mode`.

Applying turns the windows into a workspace layout and restores it (same
rules as `simos workspaces restore`: installed apps only, open windows left
alone, terminal apps in kitty), starts the focus profile and sets the mode,
and records in `$XDG_RUNTIME_DIR/simulationos/scenario.json` what it
changed. Leaving stops that focus session (which puts its own changes back)
and restores the mode from before; no window is closed. Applying another
scenario leaves the current one first.

Not in this version: an environment for a scenario's terminals.

## Workspace layouts: `simos workspaces`

```
simos workspaces [list]
simos workspaces save NAME
simos workspaces restore NAME [--dry-run] [--json]     exit 1 if something could not be restored
```

A layout is readable JSON in `~/.config/simulationos/workspaces/NAME.json`:
workspaces (id, name, monitor) and windows (the app's `.desktop` id, its
workspace and monitor, the title for reference). Windows of apps with no
installed `.desktop` file are listed under `not_saved`. The file never holds
a command.

Restoring (`plan()` then `run_plan()`):

| Case | What happens |
|---|---|
| a window of that app is already open | it counts for one saved window and is left where it is (never moved, never closed) |
| the app is installed | its own `Exec` line (field codes removed) runs through `hl.exec_cmd(cmd, { workspace = "N silent" })`, then up to 15 s are given for the window to appear; where it went is reported |
| the app is not installed | reported, nothing started |
| it opens no window in 15 s | reported |
| the workspace's monitor is not connected | the workspace goes to the focused monitor; reported |
| a workspace name | `hl.dsp.workspace.rename` now, and a `default_name` rule so it comes back if the workspace is created again; shown in the overview (the bar shows dots, by design) |
| a value that is not a workspace number, app id, monitor or plain name | skipped; nothing in the file reaches Hyprland unchecked |

Apps that keep one window per process (Firefox) may open the new window
where their running process is; that is reported, not hidden.

## Focus profiles: `simos focus`

```
simos focus [--json]        the profiles, and problems in the files
simos focus show NAME       one profile, validated, as key=value lines
```

Profiles are sections of `/etc/xdg/simulationos/focus-profiles.conf`; a
section with the same name in `~/.config/simulationos/focus-profiles.conf`
replaces it. Each can set `minutes` (1–600), `dnd` (on/off/keep), `mode`
(cosy/focus/game/glass/keep), `workspace` (1–10) and `open` (.desktop
names). A value out of range falls back to its default and is reported.

`simos-focus profile NAME` reads `simos focus show NAME` line by line (no
`eval`, values checked again) and records what it changed in the focus
state file: Do Not Disturb before, the profile, the mode before, the
workspace before. Stopping, or the end of the session, puts back exactly
those; apps it opened stay open.

## Boot time: `simos boot`

```
simos boot [--json]
```

Each boot the journal has, phase by phase (firmware, boot loader, kernel,
initrd, userspace), from systemd's own record of it (the "Startup finished"
message), the menu countdown (`GRUB_TIMEOUT`), and the size of the kernel
and initramfs images the boot loader reads. When the boot loader phase took
more than 5 s beyond the countdown, it says the two likely reasons (a key
press in the menu, or slow reading of a large initramfs) without picking
one. Read-only.

## What changed: `simos history`

```
simos history [--days=N] [--json]     the last N days (30), newest first
```

Read from what the system already records; nothing new is monitored:

| Source | Event | Undo offered |
|---|---|---|
| `/var/log/pacman.log` | one per transaction: updated / installed / removed, every package with old → new version, the pacman command; *did not finish* when the log has no `transaction completed` | updates: `simos-update undo` (previous versions from the cache); installs: the `pacman -Rns` line; removals: the `pacman -S` line |
| `/var/backups/simulationos/STAMP` | SimulationOS system files updated (`apply-to-system.sh`), with how many files were backed up | the latest: `apply-to-system.sh --rollback`; older: where the files are kept |
| `~/.local/state/simulationos/backup-STAMP` | your desktop configuration updated (`apply-to-system.sh --user`) | where the files are kept |
| `systemctl --failed` (system and user) | a service that is failed now, with when it failed (`StateChangeTimestamp`) | restart it in the Command Center once fixed |

JSON: `{"days", "events": [{time, source, title, details[], undo, undo_command[], complete}], "not_tracked"}`.

**Not tracked**, and said so wherever history is shown: files edited by hand,
programs installed without pacman (Flatpak, AppImage, pip, npm), changes
made in Settings. System snapshots join the history once ADR 0023 is
decided.

The Command Center shows the last six changes of the past 14 days under
*Recent changes*; `simos-center --history` (search: "What changed") opens it
there.

## Settings: `simos config`

```
simos config check [--json]    is your simos.conf valid? (exit 1 if not)
simos config get KEY           one setting as commands see it
simos config list [--json]     every setting: value, default, range, meaning
```

`simos.conf` stays `KEY=value` lines: the system defaults in
`/etc/xdg/simulationos/simos.conf`, your changes in
`~/.config/simulationos/simos.conf`. The schema in `simos/config.py` is the
single source for each key's type (`bool` 1/0, `int`, `float`, `choice`,
`text`), default, range and description.

- **A wrong value never breaks a command.** The value used is yours if it is
  valid, else the system's if valid, else the schema default. Python reads
  through `config.get()` / `config.effective()`; shell commands through
  `simos_get`, which checks the same rules against `simos.conf.schema`, a
  copy generated from the schema. (The shell checks numbers with a fraction
  for their form only: bash has no floating point.)
- **It is reported.** `simos config check`, and a warning in `simos health`
  and the Command Center ("A setting you changed has no effect"), give the
  file, the line, what was expected and the value used instead. Unknown keys
  are reported with a suggestion ("did you mean GAPS_IN?").
- **Settings** takes defaults and ranges from the schema, and shows the
  value that is really in effect.
- **Checked in CI:** the shipped file has the schema's keys and defaults; the
  shell schema is up to date; `hyprland.lua`'s defaults match; every key a
  command reads exists; Python and the shell agree on every key for valid
  and invalid input (`tests/test_config.py`).

## Privilege: `simos-admin`

The desktop never runs as root. When it must change the system, it runs
`pkexec /usr/local/bin/simos-admin VERB ARGS` (`simos.admin.command()`):

| Verb | Does | Arguments |
|---|---|---|
| `restart-unit UNIT` | `systemctl restart -- UNIT` | a unit name (`[A-Za-z0-9][A-Za-z0-9:_.@-]*` + `.service/.socket/.timer/.path/.mount`) that **has failed**; a running unit is refused |
| `clean-package-cache KEEP` | `paccache -r -k KEEP` | one digit, 1-5 |
| `enable-trim` | `systemctl enable --now fstrim.timer` | none |
| `enable-time-sync` | `timedatectl set-ntp true` | none |
| `snapshot-restore N` | `/usr/lib/simulationos/snapshot-restore N`: renames `@` to `@replaced-DATE`, makes a writable copy of snapshot N the new `@` (from the next boot) | a snapshot number, 1-999999, that exists with Snapper's `info.xml`; polkit asks every time (`auth_admin`, not kept) |
| `wifi-country CC` | `/usr/lib/simulationos/wifi-country CC`: writes `/etc/conf.d/wireless-regdom`, then `iw reg set CC` | two capital letters or `00`; the helper also refuses a code wireless-regdb does not list |

How the boundary holds:

- **One polkit action per verb.** pkexec picks the action whose
  `org.freedesktop.policykit.exec.argv1` annotation equals the verb
  ([pkexec(1)](https://man.archlinux.org/man/pkexec.1)), so the password
  dialog says what will happen ("Restart a system service that stopped
  working"). All actions are `auth_admin_keep` for the active session and
  `no` otherwise. An unknown verb falls back to the generic pkexec action and
  is then refused by the helper.
- **Allow-list and validation before anything runs.** `simos/admin.py`
  turns argv into a plan or raises `Refused`; the plan is a list of argv
  lists with absolute paths, run with `subprocess` without a shell, with
  `PATH=/usr/bin`, `cwd=/` and no stdin.
- **No environment influence.** The helper starts with
  `#!/usr/bin/python3 -I` (isolated: no `PYTHON*` variables, no user site,
  not the script's directory) and imports Simulation Core only from the
  fixed, root-owned `/usr/lib/simulationos`. The validator enforces the
  interpreter line.
- **Logged.** Every call goes to the journal (`journalctl -t simos-admin`)
  with the verb, the validated arguments and the calling uid. Refused input
  is not written to the log (an unknown verb is logged as `?`).
- **Exit status:** 0 done, 1 the command failed, 2 refused, 3 a tool is not
  installed; pkexec itself returns 126 (dialog dismissed) or 127 (not
  authorised).

Tests (`tests/test_admin.py`) feed the planner shell metacharacters,
options disguised as units, paths, Unicode look-alikes, wrong counts and
unknown verbs, and check that nothing ran; they also check that every verb
has exactly one polkit action. Weakening any rule (the unit pattern, the
"has failed" check, the KEEP range, `--` before the unit) makes them fail.

Adding a verb: a planner in `admin.py`, its entry in `VERBS`, an action in
the policy with the verb as `exec.argv1`, refusal tests, and a row in this
table. A verb does one specific thing; "run this command as root" is never a
verb.

## Adding a module

1. `simos/<area>.py`: dataclasses and functions taking `root` (and `run`
   for subprocesses); no side effects.
2. `tests/test_<area>.py` with generated inputs, including a machine that
   lacks the hardware or tool (it must report "not available", not crash).
3. A verb in `/usr/local/bin/simos` with `--json`, and its fields in this
   page.
4. If it needs root: a verb in `simos-admin` (above), never `sudo` from code.

## Costs (reference laptop, 2026-12-05)

| Operation | Cost |
|---|---|
| `simos system` (one-shot, includes a 0.25 s sampling interval) | 0.66 s wall, 0.25 s CPU |
| One refresh in the command center (your ~90 processes) | 17.5 ms |
| Command center while hidden (on another workspace) | no CPU measurable in 60 s (it waits for Hyprland's workspace events instead of checking every 2 s; was 40 ms per minute, 0.07 %) |
| Python start + imports | ~25 ms |
