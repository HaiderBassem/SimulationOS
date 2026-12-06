<div align="center">

<img src="airootfs/usr/share/pixmaps/simulationos.svg" width="112" alt="SimulationOS logo">

# SimulationOS

**A calm, fast Linux desktop for programming, networking and gaming.**<br>
Arch Linux underneath, Hyprland on top, and every detail in between already set up.<br>
<sub>Made for fun, built with care.</sub>

[![Latest release](https://img.shields.io/github/v/release/HaiderBassem/SimulationOS?label=release&color=7fdcff)](https://github.com/HaiderBassem/SimulationOS/releases/latest)
[![ISO build](https://github.com/HaiderBassem/SimulationOS/actions/workflows/iso.yml/badge.svg?branch=main)](https://github.com/HaiderBassem/SimulationOS/actions/workflows/iso.yml)
[![Validate](https://github.com/HaiderBassem/SimulationOS/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/HaiderBassem/SimulationOS/actions/workflows/validate.yml)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-b4befe)](LICENSE)

**[Download](https://github.com/HaiderBassem/SimulationOS/releases/latest)** ·
[Install guide](docs/install.md) ·
[User guide](docs/using.md) ·
[Discussions](https://github.com/HaiderBassem/SimulationOS/discussions) ·
[Roadmap](https://github.com/users/HaiderBassem/projects/4)

<img src="docs/images/screenshot-desktop.png" width="860" alt="The SimulationOS desktop: a dark top bar with workspaces, clock and system status over a night-sky wallpaper">

</div>

## Why SimulationOS

- **Ready on first boot.** Wi-Fi, Bluetooth, sound, screenshots, screen
  recording, clipboard history, night light, notifications, updates: each one
  is an icon or a key, with no setup.
- **One calm look everywhere.** The boot menu, login, bar, menus, terminal and
  lock screen share one palette. Super+T switches the whole theme, or derives
  one from your wallpaper.
- **Fast.** Tiling Wayland desktop (Hyprland) on the CachyOS kernel, memory
  compressed in RAM, a terminal ready in about 40 ms.
- **Laptops done right.** NVIDIA hybrid graphics that keep the NVIDIA GPU off until
  a game needs it, an 80% battery charge limit, a power profile that follows
  the charger, and a keyboard language remembered per window.
- **Made for developers.** fish, Docker, Git tools and Neovim are included; Go,
  Node.js, Python and Kubernetes tools are one step away. *Dev mode* gets
  memory and battery back from idle containers.
- **Safe updates.** Arch news before updating, a guard against kernel updates
  without their NVIDIA driver, and one-command undo.
- **Tells you what's wrong.** The Command Center (Ctrl+Shift+Esc) answers
  "is the computer coping?" in plain words, with the evidence: memory and CPU
  pressure, apps that keep crashing, critical boot errors, a missing GPU
  driver, and where exactly an internet connection breaks (Wi-Fi, address,
  router, DNS or a sign-in page). It suggests a fix and never acts on its own.
- **Set up for the work at hand.** Focus profiles (deep work, coding,
  meeting...) silence notifications for a set time; scenarios open the apps
  for a kind of work on their workspaces; layouts are saved and restored.
  Leaving any of them puts back exactly what changed and closes nothing.
- **Friendly.** A short welcome at first login, one search for apps,
  settings, actions, files and SSH hosts (Super+D), every shortcut one
  keypress away (Super+/), and theme changes you can undo.

<table>
<tr>
<td width="33%"><img src="docs/images/screenshot-launcher.png" alt="The app launcher, searching for the installer"></td>
<td width="33%"><img src="docs/images/screenshot-installer.png" alt="The installer's partitioning step: erase the disk or partition manually"></td>
<td width="33%"><img src="docs/images/screenshot-first-login.png" alt="First login on the installed system: a terminal and the welcome dialog offering to set up the desktop"></td>
</tr>
<tr>
<td align="center"><sub>Super+D finds apps, settings and actions</sub></td>
<td align="center"><sub>A guided installer, from the live desktop</sub></td>
<td align="center"><sub>First login: a one-minute welcome</sub></td>
</tr>
</table>

<sub>Screenshots are taken automatically by CI while it installs SimulationOS in a virtual machine.</sub>

## Install

1. **Download** the ISO (in parts, because of GitHub's 2 GiB
   file limit) and `SHA256SUMS` from the
   [latest release](https://github.com/HaiderBassem/SimulationOS/releases/latest).
   The release notes show the two commands that join the parts and check
   the result.
2. **Write it to a USB stick** (8 GB) with
   [balenaEtcher](https://etcher.balena.io), Rufus (DD mode), Ventoy or `dd`.
3. **Boot from the stick** (Secure Boot off), try the live desktop, and click
   **Install SimulationOS** in the top bar.

The [install guide](docs/install.md) walks through every step, including
keeping Windows (dual boot), virtual machines and troubleshooting.

| | Minimum | Recommended |
|---|---|---|
| Processor | 64-bit Intel or AMD | |
| Memory | 2 GB | 8 GB |
| Disk | 15 GB | 50 GB, SSD |
| Graphics | Intel, AMD, NVIDIA | NVIDIA: GTX 16 / RTX 20 or newer for the included driver |

## First steps

| Keys | |
|---|---|
| **Super+Return** | terminal |
| **Super+D** | apps |
| **Super+S** | Settings: theme, colours, wallpaper, displays, keyboard, power |
| **Super+A** | quick actions; `= 2*21` calculates, `? query` searches the web |
| **Ctrl+Shift+Esc** | Command Center: is the computer coping, and what to do if not |
| **Super+1…9** | workspaces |
| **Super+Q** | close a window |
| **Super+/** | every shortcut |

*Super* is the Windows key. The [user guide](docs/using.md) covers everyday
tasks, installing apps, updates, NVIDIA and games, programming, laptops and
personal settings.

## What's included

| | |
|---|---|
| **Desktop** | Hyprland, Waybar, wofi, swaync (notification center), SimulationOS Settings (GTK 4), SDDM, hyprlock, hypridle, hyprsunset |
| **Apps** | Firefox, kitty, Dolphin, CopyQ, btop, Neovim, yazi, fastfetch |
| **Shell** | fish with starship, zoxide, fzf, atuin, bat, eza, ripgrep, fd |
| **Developers** | Git, GitHub CLI, lazygit, Docker + Compose, lazydocker, base-devel, direnv, just; optional Go, Node.js, Bun, Python (uv), kubectl, k9s, mise |
| **Graphics** | Mesa, Vulkan, Intel video acceleration, NVIDIA open driver with PRIME offload, nouveau fallback |
| **System** | `linux-cachyos`, PipeWire, NetworkManager, Bluetooth, power-profiles-daemon, zram, GRUB with dual boot |
| **Optional, from the welcome** | Steam, GameMode, MangoHud |

The complete list is [`packages.x86_64`](packages.x86_64). Everything else in
the Arch Linux repositories is one `sudo pacman -S` away.

## Quality

SimulationOS is a rolling release: a new ISO is published from `main` when
there is something worth installing fresh, and installed systems stay current
with `simos-update`.

Every pull request runs the full pipeline, and no release is published
unless all of it passes again for that exact version:

> static checks → ISO build → artefact inspection → boot in UEFI and BIOS →
> live desktop health → a real graphical installation to a blank disk →
> the installed disk booting on its own

Static checks (ShellCheck, actionlint, profile validation and the unit
tests) are required to merge into `main`. The whole pipeline also runs every
week on `main`, so upstream changes in rolling Arch Linux are caught before
anyone downloads a broken ISO.

Every release ships with:

- `SHA256SUMS` for every file;
- a **software bill of materials** (SPDX 2.3): every package in the image,
  its version and licence;
- signed [build provenance](https://docs.github.com/actions/security-for-github-actions/using-artifact-attestations):
  `gh attestation verify <iso> -R HaiderBassem/SimulationOS` proves the ISO
  was built by this repository's pipeline from the tagged commit;
- reproducible builds: the version and every timestamp come from the tag.

**Known limitations:** no Secure Boot yet; GRUB is the only boot loader.
Disk encryption (*Erase disk* → *Encrypt system*) is installed and booted in
a virtual machine on every CI run, but not yet tested on real hardware, nor
with *Install alongside* or manual partitioning
([#59](https://github.com/HaiderBassem/SimulationOS/issues/59)). The [roadmap](https://github.com/users/HaiderBassem/projects/4)
tracks these and more.

## Help and community

- **Something wrong?** Open the Command Center (Ctrl+Shift+Esc) or run
  `simos health` in a terminal; `simos-doctor` gives the full report. Then
  [Discussions](https://github.com/HaiderBassem/SimulationOS/discussions) for
  questions, or a [bug report](https://github.com/HaiderBassem/SimulationOS/issues/new?template=bug_report.yml).
- **Tried it on your computer?** A
  [hardware report](https://github.com/HaiderBassem/SimulationOS/issues/new?template=hardware_report.yml),
  working or not, helps everyone with the same machine.
- **Security issue?** Report it privately: [SECURITY.md](SECURITY.md).

## Contributing

Contributions are welcome, from typo fixes to new features. Start with
[CONTRIBUTING.md](CONTRIBUTING.md), then pick a
[good first issue](https://github.com/HaiderBassem/SimulationOS/issues?q=is%3Aopen+label%3A%22good+first+issue%22)
or something from the [roadmap](https://github.com/users/HaiderBassem/projects/4).

Build the ISO yourself on any Linux machine (Arch natively, anything else
through a container):

```bash
git clone https://github.com/HaiderBassem/SimulationOS && cd SimulationOS
./build.sh                 # → out/simulationos-<date>-x86_64.iso
./scripts/test-iso.sh      # boot it in QEMU
```

[docs/building.md](docs/building.md) explains the architecture, the build, the
tests and the release process; [docs/core.md](docs/core.md) documents `simos`,
the command-line core behind the Command Center. Design decisions are recorded
in [docs/adr](docs/adr).

## Built on

[Arch Linux](https://archlinux.org) · [archiso](https://gitlab.archlinux.org/archlinux/archiso) ·
[CachyOS](https://cachyos.org) (kernel and installer packages) ·
[Hyprland](https://hypr.land) · [Calamares](https://calamares.io)

SimulationOS packages and configures these projects and is grateful to them;
it does not claim authorship of them. SimulationOS is not affiliated with Arch
Linux, CachyOS or Hyprland.

## Licence

[GPL-3.0](LICENSE). The `livecd-sound` accessibility helper comes from
archiso and keeps its original terms.
