# Research: the SimulationOS desktop capabilities

For each capability on the [roadmap](../roadmap.md): the problem, how mature
systems solve it, the trade-offs, and what SimulationOS will and will not do.
Conclusions only; follow the links for the primary sources. Every link was
checked to resolve on 2026-12-05. Where a statement rests on community
reports rather than official documentation, it says so.

---

## 1. Command center (system state at a glance)

**Problem.** "Why is my laptop slow / hot / loud?" Today the answer means
knowing `btop`, `free`, `df`, `nmcli`, `systemctl --failed` and
`journalctl`, and knowing which number matters.

**How others do it.**
- macOS Activity Monitor puts *memory pressure* first rather than "memory
  used": a graph that stays green while the system copes, turning yellow
  and red as it compresses and swaps. Apple's own guide tells users to look
  at that graph, not at free memory.
  [Apple: View memory usage in Activity Monitor](https://support.apple.com/guide/activity-monitor/view-memory-usage-actmntr1004/mac)
- Linux has the same signal natively: Pressure Stall Information reports
  the share of time tasks were stalled on CPU, memory or I/O over 10, 60
  and 300 s, and supports triggers that wake a process only when a
  threshold is crossed.
  [Kernel docs: PSI](https://docs.kernel.org/accounting/psi.html)

**Decision.**
- Lead with *pressure* (is the machine coping?) and plain verdicts, then
  the familiar numbers, then processes grouped by app, then detail on
  request (progressive disclosure).
- Read `/proc`, `/sys` and `/proc/pressure` directly; no monitoring daemon.
  Update only while the window is visible.
- Never wake hardware to measure it: query the NVIDIA GPU only when its PCI
  runtime status is already `active`.

**Avoid.** Dashboards of every available number; graphs as decoration;
"memory used 90 %" warnings on a machine that is fine (Linux uses free
memory for cache).

## 2. Diagnostics

**Problem.** Something is wrong, and the user has a symptom, not a cause.

**How others do it.** Our own `simos-doctor` already checks the system
read-only and prints a fix for each problem; it is the base. NetworkManager
separates *connectivity states* precisely: `none`, `portal` (captive portal),
`limited`, `full`, `unknown`, and can re-test on demand with
`nmcli networking connectivity check`.
[nmcli(1)](https://man.archlinux.org/man/nmcli.1.en)

**Decision.** Deterministic checks, each producing a finding with: what was
observed, the evidence (the command and its output), how sure we are
(*observed* / *likely cause* / *verified*), what to do, what that will
change, and whether it needs an administrator. No AI, no guessing presented
as fact. `simos-doctor` keeps its CLI and becomes a front end of the same
checks.

## 3. System Time Machine (snapshots)

**Problem.** An update or a change breaks the system; the user wants
yesterday's system back.

**How others do it.**
- **Snapper + snap-pac** (openSUSE's model, packaged for Arch): pacman hooks
  take a *pre* and *post* Btrfs snapshot around every package transaction;
  snapshots can be compared and rolled back.
  [ArchWiki: Snapper](https://wiki.archlinux.org/title/Snapper) ·
  [snap-pac(8)](https://man.archlinux.org/man/snap-pac.8.en)
- **grub-btrfs** adds snapshots to the GRUB menu so a broken system can be
  booted from a snapshot (per the ArchWiki Snapper page).
- **Timeshift** supports Btrfs snapshots (with an `@`/`@home` subvolume
  layout) or rsync copies on any Linux filesystem, and is explicit that it
  protects *system* files, not documents, pictures or music.
  [Timeshift](https://github.com/linuxmint/timeshift)

**Trade-offs.** Real, cheap, atomic snapshots need Btrfs. SimulationOS
installs ext4 today (ADR 0011), on purpose: ADR 0011 says Btrfs only with a
full rollback lifecycle (snapshots, boot entries, retention, restore,
tests). An rsync copy on ext4 is slow, large and not atomic.

**Decision.** Use Snapper + snap-pac + grub-btrfs on Btrfs; write no snapshot
engine of our own. The SimulationOS part is the experience: a clear history,
plain descriptions, storage use, retention, a tested restore and boot
entries. On ext4, keep and surface what already works (`simos-update undo`:
reinstall the previous package versions from the cache) and say plainly
that full snapshots need Btrfs. Changing the installer's default filesystem
affects user data and bootability: it needs the maintainer's explicit
approval (ADR 0023, status *open*).

**Avoid.** Calling a snapshot a backup. Snapshots of `/` never protect
`/home` unless that was configured and tested.

## 4. What changed? (system history)

**Problem.** "It worked yesterday." The facts exist (`/var/log/pacman.log`,
the journal, our own backups of replaced configuration) but nobody reads
them.

**Decision.** Read what the system already records: pacman's log (installs,
upgrades, removals, with versions), Snapper's snapshots where present, the
backups `apply-to-system.sh` and `simos-theme` keep, failed units in the
journal. Show each event with its source and whether it can be undone
(`simos-update undo`, snapshot rollback, restore a config backup). No new
monitoring, and say what is *not* tracked (files edited by hand outside
these tools).

## 5. Network radar

**Problem.** "The internet doesn't work" has a dozen causes: Wi-Fi off, no
IP address, no gateway, DNS failing, captive portal, VPN, the remote site.

**How others do it.** NetworkManager already knows the connectivity state
and can re-check it; `nmcli monitor` reports changes as they happen.
[nmcli(1)](https://man.archlinux.org/man/nmcli.1.en)

**Decision.** Walk the chain in order (link → address → gateway → DNS →
internet → portal) and stop at the first broken step with a plain sentence
and the evidence. Show interfaces, addresses, gateway, DNS servers, VPNs,
latency and traffic; raw detail on request. Local device discovery only on
request, explaining what it does; no scanning of other hosts by default.

## 6. Application permissions (sandbox manager)

**Problem.** Users cannot see what an app may access.

**How others do it.** Flatpak apps declare *static* permissions when they are
built (filesystem, devices, sockets, D-Bus names), changeable with
`flatpak override` (Flatseal's model); *dynamic* permissions granted at run
time through portals live in the permission store
(`flatpak permission-show`).
[Flatpak: Sandbox Permissions](https://docs.flatpak.org/en/latest/sandbox-permissions.html) ·
[flatpak-permission-show(1)](https://man.archlinux.org/man/flatpak-permission-show.1.en)

**Decision.** Show and edit Flatpak permissions through those two existing
mechanisms. Native (pacman) apps are labelled honestly as *not sandboxed*.
No invented permission layer and no claim that the system is sandboxed.

## 7. Workspaces, focus, scenarios

**Problem.** Setting up the same windows for the same kind of work every
day; being interrupted while focused.

**Building blocks already present.** Hyprland's Lua config can name
workspaces, place apps with window rules and react to events
(`hl.on(...)`); `simos-mode` already switches desktop modes; the focus
timer (`simos-focus`) already manages Do Not Disturb and restores it.

**Decision.** A scenario is a small, readable file: named workspaces, the
apps to start on each, the desktop mode, focus settings. *Apply* shows what
will change and only starts what is installed; *Leave* restores what it
changed and never closes your windows. Saving the current arrangement
writes the same file. Nothing installs packages or changes system settings
without asking.

**Avoid.** Restoring windows by guessing; closing user windows; silent
package installs.
