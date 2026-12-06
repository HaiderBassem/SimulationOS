# SimulationOS roadmap

Where SimulationOS is going, in phases, and how far each capability has
really got. Live tracking is on GitHub: the
[SimulationOS Roadmap project](https://github.com/users/HaiderBassem/projects/4)
(column *Maturity*) and one milestone per phase. This page is the summary;
the issues hold the acceptance criteria.

## Principles

1. **One product.** Every feature is reached the same ways (a key, search on
   Super+D, Super+A, Settings or the bar), looks the same (GTK 4 /
   libadwaita, the theme's colours) and reads state through the same code
   (Simulation Core, [ADR 0022](adr/0022-simulation-core.md)).
2. **Nothing runs that is not needed.** No daemon for what a command can do;
   react to events instead of polling; never wake hardware to measure it.
   The desktop idles at 0.2 % of one core ([system map §4](system-map.md#4-what-runs-all-the-time-and-what-it-costs));
   keep it there.
3. **Simple first, everything available.** Plain words and a verdict first;
   the numbers, the commands and the files one click further.
4. **Evidence over claims.** A finding shows what was observed; a feature is
   *Production Ready* only when it was tested on real hardware; untested
   hardware is listed as untested.
5. **Safe by construction.** The desktop never runs as root; privileged steps
   go through one validated helper; anything that touches user data or
   whether the machine boots waits for the maintainer's approval.
6. **Reuse mature tools.** Snapper, NetworkManager, Flatpak, systemd,
   pacman: SimulationOS adds the experience, not another engine.
7. **No AI features** in this programme. Diagnostics are deterministic.

## Maturity scale

`Not Started` → `Under Investigation` → `Designed` → `Implemented` →
`Integration Tested` (works with the rest, automated tests) → `System
Tested` (on the real desktop / ISO in CI and on hardware) → `Production
Ready` (all of the above, documented, measured, with defined failure
behaviour).

## Status

| Capability | Phase | Maturity | Issue |
|---|---|---|---|
| Discovery: system map, baseline, research | 1 | Done | [system-map.md](system-map.md), [research](research/desktop-features.md) |
| Simulation Core (`simos` library and CLI) | 2 | Implemented: `system`, `health`; more modules come with their features | #25 |
| `simos-admin` + polkit | 2 | Integration Tested (unit tests incl. injection; live-ISO check) | #26 |
| `simos.conf` schema | 2 | Integration Tested (shell/Python agreement tests, CI consistency checks) | #27 |
| Unit tests in CI | 2 | Integration Tested (207 tests, `validate.yml`; run with `-W error::ResourceWarning`) | #28 |
| Search / quick actions (Super+D) | 3 | System Tested (#24 CI); categories, descriptions and SSH hosts Integration Tested (0.3 ms median per keystroke for local sources) | #24, #30 |
| Overview (Super+Tab) | 3 | System Tested (#24 CI) | #24 |
| Command center | 3 | Implemented; tested on the reference laptop, live-ISO check in CI | #29 |
| Appearance studio | 3 | Integration Tested: staged and checked theme changes, undo (last 5), colour preview in the gallery, icon theme, pointer and interface font | #31 |
| Workspaces: named, saved, restored | 3 | Integration Tested: save and restore (one and two monitors from recorded data, dry run on the reference laptop); a two-head live test is #41 | #32 |
| Diagnostics with evidence | 4 | Integration Tested: pressure, disk, temperature, battery, settings, network chain, GPU driver, failed units, crashes, critical boot messages; `simos-doctor` is a front end (its configuration checks stay in bash) | #33 |
| System snapshots (Btrfs, the installer's default) | 4 | Integration Tested; in a VM on every CI run: install, restore a snapshot, boot one from GRUB (48/48 checks). Not yet on real hardware; existing ext4 installs are not converted ([ADR 0023](adr/0023-system-snapshots.md)) | #8, #84 |
| Package undo on any filesystem (`simos-update undo`) | 4 | Production Ready | — |
| What changed? | 4 | Integration Tested (`simos history`, Command Center, search) | #34 |
| Network radar | 5 | Integration Tested (each failure simulated in tests; live-ISO JSON check) | #35 |
| Focus sessions (Super+Shift+F) | 5 | System Tested on the reference laptop | #24 |
| Focus profiles | 5 | Integration Tested (session start/stop against recorded stubs) | #36 |
| App permissions (Flatpak) | 5 | Designed | #37 |
| Scenarios | 5 | Integration Tested (apply and leave against recording stubs; plans checked on the reference laptop); terminal environment not yet | #38 |
| Boot loader time | 6 | Under Investigation: cause found and fixed in #82 (on NVIDIA machines the initramfs carried nouveau's GSP firmware: 140 MB, now 15 MB); waiting for boots on the reference laptop to confirm the time | #39 |
| Printing (CUPS, driverless, Avahi) | 6 | Integration Tested in a lab (a virtual IPP printer found and printed to); not yet a real printer | #81 |
| Wi-Fi country from the time zone | 6 | Integration Tested (unit tests; installer step); measured on the reference laptop (Iraq: world domain, no boot error) | #73 |
| Updates in one step (packages, firmware, the snapshot to go back to) | 6 | Integration Tested (the real script against fakes); firmware not yet on real hardware | #87 |
| Disk encryption in the installer | 6 | Integration Tested in a VM on every CI run (*Erase disk* + Btrfs + UEFI: install, one passphrase prompt in GRUB, restore a snapshot, reboot); not yet on real hardware, nor with *Install alongside* or manual partitioning | #59, #7 |
| Backups to a USB drive | 6 | Designed, **needs decision** (encryption) | #83 |
| Event-driven island | 6 | Integration Tested (0 wake-ups at rest, measured; was 4/s) | #40 |
| Multi-monitor | 6 | Integration Tested in a VM on every CI run (two displays: bar, wallpaper, search, overview, Settings); hot-plug, the lid and mixed scales need real hardware ([checklist](system-map.md#two-displays)) | #41 |

## Order of work

Phase 2 first: everything after it reads state through Simulation Core, so
building features before it would mean parsing `/proc` five times. Within
Phase 3 the command center comes first: it is the first real client of the
core and proves the contract.

## Deliberately not doing

- **An AI assistant or AI diagnostics** (out of scope for this programme).
- **A snapshot engine of our own** (Snapper exists; [research §3](research/desktop-features.md#3-system-time-machine-snapshots)).
- **A permission system of our own** (Flatpak's exists; native apps are
  labelled as not sandboxed).
- **Phone link (KDE Connect)** for now: it brings in a large part of the KDE
  frameworks; revisit when a lighter option exists.
- **A wallpaper that follows the time of day** for now: the artwork would
  enlarge the ISO.
- **Network scanning by default**: device discovery only on request.
