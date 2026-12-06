# SimulationOS system map

What actually runs on an installed SimulationOS, how it starts, how the
parts talk to each other, and what it costs. Written from the repository and
from a running system (2026-12-05, release candidate 2026.12.06), not from
intentions. Where something was not verified it says so.

Use this with [architecture.md](architecture.md) (why the image is built
the way it is) and the [roadmap](roadmap.md) (where it is going).

## 1. Layers

```
 ┌───────────────────────────── the user ─────────────────────────────────┐
 │ Keys (hyprland.lua) · bar (Waybar) · panel (swaync) · Super+D / Tab / A │
 ├──────────────────────── simos-* commands ──────────────────────────────┤
 │ small, single-purpose; bash or Python; /usr/local/bin       (ADR 0019) │
 │ shared code: /usr/lib/simulationos/{common.sh, calc.py, layer_ui.py,   │
 │              settings/}                                                │
 ├──────────────────────── settings and state ────────────────────────────┤
 │ /etc/xdg/simulationos/simos.conf  ← defaults, one KEY=value per line   │
 │ ~/.config/simulationos/simos.conf ← yours, wins          (ADR 0021)    │
 │ ~/.local/state/simulationos/      ← theme.json, mode, usage, backups   │
 │ $XDG_RUNTIME_DIR/simulationos/    ← pids, focus timer, island, counts  │
 ├──────────────────────── upstream components ───────────────────────────┤
 │ Hyprland 0.57 (Lua config) · Waybar · swaync · wofi · kitty · Dolphin  │
 │ hypridle · hyprlock · hyprsunset · swaybg · CopyQ · PipeWire           │
 │ NetworkManager · BlueZ · power-profiles-daemon · systemd · pacman      │
 ├──────────────────────── base system ───────────────────────────────────┤
 │ Arch Linux + CachyOS kernel · GRUB · SDDM · ext4 (ADR 0011)            │
 └────────────────────────────────────────────────────────────────────────┘
```

There is no SimulationOS daemon. Each feature is a command that runs when it
is asked to, or a small watcher that blocks on an event (see section 4).

## 2. From power-on to desktop

| Step | What | Where it is configured |
|---|---|---|
| Firmware → GRUB | menu with the SimulationOS theme, 3 s timeout | `/etc/default/grub` (written by Calamares `grubcfg` and `apply-to-system.sh`), `usr/share/grub/themes/simulationos` |
| Kernel, initramfs | `linux-cachyos`, mkinitcpio | ADR 0002 |
| systemd → `graphical.target` | NetworkManager, bluetooth, power-profiles-daemon, SDDM, charge-limit and GPU fallback units | `etc/systemd/system`, `customize_airootfs` / `setup-root` |
| SDDM | Maldives theme, Wayland session `hyprland.desktop` | ADR 0005 |
| Hyprland | reads `~/.config/hypr/hyprland.lua` → `theme.lua`, `animations.lua`, `monitors.lua`, `user.lua` (last, wins) | ADR 0004, 0010 |
| `simos-session` | exported environment to systemd/D-Bus first, then starts everything below | `usr/local/bin/simos-session` |

`simos-session` starts, in order: wallpaper (swaybg), Waybar, swaync (as the
`swaync.service` user unit; starting it directly collided with D-Bus
activation), the polkit agent (user unit), blueman-applet, CopyQ, hypridle,
hyprsunset, and the watchers `simos-battery`, `simos-memory`,
`simos-layout`, `simos-prayer remind`, then `simos-mode restore`,
`simos-welcome` (first login only) and, 25 s later, `simos-doctor --notify`.

Measured on the reference laptop (`systemd-analyze`, one boot): firmware
6.4 s, loader 28.1 s, kernel 1.2 s, initrd 1.3 s, userspace to
`graphical.target` 2.8 s.

**Open finding (#39):** 28.1 s in the boot loader with a 3 s menu timeout.
`simos boot` shows every boot the journal has:

| Boot | loader | Note |
|---|---|---|
| Fri 4 Dec 01:38 | 4.1 s | |
| Fri 4 Dec 20:21 | 6.5 s | |
| Sat 5 Dec 22:27 | **28.1 s** | first boot after the NVIDIA kernel module was installed (4 Dec 22:50); the initramfs was rebuilt on 5 Dec 16:10 and is **133.5 MiB** |

With GRUB, systemd's "loader" figure comes from the firmware's ACPI
performance table: from the start of the boot loader until the kernel
takes over, so it includes the menu countdown, any time the menu waited for
a key, and reading the kernel and initramfs through the firmware. Two
explanations remain: a key was pressed in the menu on that boot, or GRUB
reads the much larger initramfs slowly. What is inside the initramfs needs
root to list (`sudo lsinitcpio -a /boot/initramfs-linux-cachyos.img`), and
the next untouched boots will tell the two apart. Nothing is changed until
then: the initramfs decides whether the system boots.

## 3. How the parts talk

| Channel | Used for | Notes |
|---|---|---|
| `hyprctl` (Hyprland socket 1) | dispatches, `eval` of Lua, reading clients/workspaces/monitors as JSON | Lua binds report a numeric arg; search binds by description |
| Hyprland socket 2 (events) | `simos-layout` (per-window keyboard layout) | the only event subscriber today |
| Waybar signals `RTMIN+N` | a script tells the bar to re-read a module: 8 battery, 9 night light, 11 desktop mode, 13 updates, 14 dev mode | `simos_waybar_refresh N` in `common.sh` |
| D-Bus | notifications (`notify-send` → swaync), `swaync-client`, MPRIS (`playerctl`), portals, polkit | |
| systemd user units | swaync, polkit agent, the focus timer's end (`systemd-run --user` transient timer) | |
| Files | `simos.conf`, `theme.json`, `$XDG_RUNTIME_DIR/simulationos/*` | every state file is plain text or JSON |
| Privilege | `sudo` in a visible terminal (updates, `apply-to-system.sh`), `pkexec` (the installer launcher), root systemd units (charge limit, GPU fallback) | the desktop itself never runs as root; there is no general privileged helper yet (ADR 0022) |

## 4. What runs all the time, and what it costs

Measured at rest on the reference laptop (i7-11800H, Intel UHD + GTX 1650
Mobile, 16 GB), 2026-12-05. PSS = proportional set size (shared pages split
between the processes that share them).

| Process | PSS | Why it runs |
|---|---|---|
| Hyprland | 133 MiB | the compositor |
| swaync | 136 MiB | notification popups and the panel (GTK 4) |
| copyq | 60 MiB | clipboard history |
| waybar | 41 MiB | the bar |
| hyprpolkitagent | 30 MiB | password prompts for admin actions |
| xdg-desktop-portal-hyprland | 23 MiB | screen sharing, file pickers |
| simos-island | 10 MiB | the island (Python; waits for events, see below) |
| swaybg, hypridle, hyprsunset | 6 MiB together | wallpaper, idle, night light |

CPU: Waybar, swaync and the island together used **0.20 % of one core**
over 30 idle seconds. Memory pressure (`/proc/pressure/memory`) was 0.

Observations worth acting on (tracked in the roadmap):

- swaync is as large as the compositor. It is still the right tool (ADR
  0020), but nothing else should add a resident GTK process lightly.
- The island waits for events (#40): inotify on the runtime files (recording,
  focus) and the settings folders (prayer times), `playerctl --follow` for
  music, and a timer only while a clock is shown or until the next prayer
  window. Measured with `/proc/PID/sched` (voluntary switches): **0
  wake-ups in 10 s at rest**, 1 per second while a countdown is shown
  (before: 4 per second, always).

## 5. Configuration ownership

| File | Owner | Changed by |
|---|---|---|
| `/etc/xdg/simulationos/simos.conf` | the image | releases only |
| `~/.config/simulationos/simos.conf` | the user | Settings, `simos_set`, by hand |
| `~/.config/hypr/hyprland.lua`, `theme.lua` | the image (skel), rewritten by `apply-to-system.sh` and `simos-theme` | updates, themes |
| `~/.config/hypr/user.lua`, `animations.lua`, `monitors.lua` | the user | the user, Settings (`monitors.lua`) |
| `~/.config/waybar/*`, `swaync/*`, `wofi/*`, `kitty/*` | the image; recoloured by `simos-theme` | themes |
| `/etc/default/grub`, GRUB theme | the image | installer, `apply-to-system.sh` |

The rule that keeps this safe: a file is either the image's (replaced on
update, the old copy kept in `~/.local/state/simulationos/backup-*`) or the
user's (never overwritten). Mixed files are a defect.

## 6. Tests that exist

| Layer | What | Where |
|---|---|---|
| Unit | Simulation Core readers and health checks, calculator, island, on generated `/proc` and `/sys` trees | `tests/`; CI *Static validation* |
| Static | profile, packages, permissions, every bar module has a section, GRUB theme slices, installer and apply script agree, shell and Python syntax, doc links | `scripts/validate-profile.sh`, `scripts/check-doc-links.py`; CI *Static validation* |
| Build | the ISO builds | CI *Build ISO* |
| Boot | the ISO boots in QEMU (UEFI) | CI *Boot test* |
| Live desktop | the session reaches the desktop; no config errors or deprecations; overview and search open and close | `scripts/live-health.sh`; CI *Runtime acceptance* |
| Install | Calamares installs to a disk and the installed system boots to the desktop | `scripts/install-test.py`; CI *Runtime acceptance* |

What is missing: unit tests for search, the overview and Settings (they
import GTK at load time), tests of the shell commands' behaviour, multi-monitor tests, suspend/resume tests, and any
hardware beyond the reference laptop and QEMU. See the roadmap.

## 7. Tested hardware

| Machine | Status |
|---|---|
| QEMU/KVM, UEFI, virtio GPU | every CI run |
| Laptop: i7-11800H, Intel UHD (TigerLake-H) + NVIDIA GTX 1650 Mobile (TU117M), single internal display | daily use by the maintainer |
| QEMU/KVM, two virtio GPUs, two displays | every CI run (`scripts/multihead-test.py`) |
| Anything else | **untested**; reports welcome (issue #11) |

### Two displays

What CI checks on every run, booting the live ISO with a second display
(a second virtio GPU, as on laptops whose HDMI port belongs to the other GPU):

| Check | Result (2026-12-06, ISO +g0a1ca42) |
|---|---|
| Hyprland sees both, side by side | Virtual-1 at 0,0 and Virtual-2 at 1280,0, 1280x800 each |
| Bar and wallpaper on each | both |
| Second display draws | screenshot `display-2.png` in the CI artifact |
| Search and overview open on the focused display | both on Virtual-2 when it is focused |
| Settings → Displays changes the second display | scale 1 → 1.25 on Virtual-2 only, kept in `monitors.lua` |

Not covered by CI, to check by hand on real hardware (report in issue #11):

- [ ] plug in and unplug a display while logged in: the bar and wallpaper follow, windows move to the remaining display;
- [ ] close the lid with an external display connected: the desktop continues on the external one, no suspend;
- [ ] two displays at different scales (laptop 1.25, external 1): text sharp on both, the pointer crosses at the right place;
- [ ] Settings → Displays on the external display: resolution and scale apply, and survive a restart.
