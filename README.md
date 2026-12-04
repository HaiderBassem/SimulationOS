# SimulationOS

[![Release](https://img.shields.io/github/v/release/HaiderBassem/SimulationOS?label=release&color=7fdcff)](https://github.com/HaiderBassem/SimulationOS/releases/latest)
[![ISO build](https://github.com/HaiderBassem/SimulationOS/actions/workflows/iso.yml/badge.svg?branch=main)](https://github.com/HaiderBassem/SimulationOS/actions/workflows/iso.yml)
[![Validate](https://github.com/HaiderBassem/SimulationOS/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/HaiderBassem/SimulationOS/actions/workflows/validate.yml)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-b4befe)](LICENSE)

An Arch-based Linux distribution built around Hyprland: a calm, dark desktop
that is fast, complete out of the box, and works on laptops with NVIDIA
graphics. Shipped as a live ISO with a graphical installer.

SimulationOS is an **archiso profile**: this repository is not an operating
system you run, it is the build recipe that `mkarchiso` turns into

```
out/simulationos-<YYYY.MM.DD>-x86_64.iso
```

**[Download the latest release](https://github.com/HaiderBassem/SimulationOS/releases/latest)**
· [Changelog](CHANGELOG.md)
· [Contributing](CONTRIBUTING.md)
· [Discussions](https://github.com/HaiderBassem/SimulationOS/discussions)
· [Report a bug](https://github.com/HaiderBassem/SimulationOS/issues/new/choose)

See [Known limitations](#known-limitations) for what is not done yet, and
[Verification status](#verification-status) for what has actually been tested
versus only statically checked.

## Install

1. Download the ISO from the [latest release](https://github.com/HaiderBassem/SimulationOS/releases/latest)
   and check it against `SHA256SUMS` (large ISOs come in parts; the release
   notes show the one command that joins them).
2. Write it to a USB stick (4 GB or more) with Fedora Media Writer, Ventoy or `dd`.
3. Boot from the stick (UEFI recommended, Secure Boot off) and click
   **Install SimulationOS** in the top bar.

Requirements: x86_64, 2 GB RAM (8 GB recommended), 15 GB disk.

---

## The desktop

| | |
|---|---|
| **Look** | One palette everywhere (bar, menus, notifications, lock screen, terminal, shell, boot menu), 18 px corners, frosted glass. Wallpapers: *cabin* (default) and *singularity*. Super+T switches the whole theme, or derives one from the wallpaper. |
| **Shell** | fish for every user, with starship, zoxide (`z`), fzf (Ctrl+T, Alt+C), atuin (Ctrl+R), bat, eza, ripgrep, fd. A new terminal is ready in ~40 ms. |
| **Apps** | Firefox, kitty, Thunar, CopyQ (Super+C), btop, Neovim, yazi, lazygit, lazydocker, Docker with Compose. Programming languages are one step away in the welcome. |
| **Menus** | Super+D apps · Super+A settings and actions, `= 2^10` maths, `? query` web search · Super+/ every shortcut, searchable. Wi-Fi, Bluetooth and notification history are menus on their bar icons. |
| **Laptops** | Battery charge limit (80% by default), low-battery and charger notices, power profiles, idle dim/lock/suspend, night light, per-window keyboard layout. |
| **NVIDIA** | The open driver is included. On hybrid laptops the desktop runs on the integrated GPU and the NVIDIA GPU stays powered off until a game asks for it (Super+Shift+D). Older GeForce cards get nouveau automatically. |
| **Memory** | Compressed swap in RAM (zram, the size of RAM); a guardian that warns before memory runs out and names the app to close. *Dev mode* stops or pauses Docker containers and brings them back. |
| **Updates** | `simos-update` (or the bar icon): Arch news first, a kernel/driver guard, and one-click undo of the last update. |
| **Prayer times** | Optional prayer times and Hijri date in the bar, computed offline, with reminders. |
| **First login** | A short welcome: wallpaper, theme, keyboard languages, prayer times, battery, games, programming tools, updates. Every step can be skipped and re-run from Super+A. |
| **Health** | `simos-doctor` checks the whole system and says how to fix what it finds. |

---

## Architecture

```
Arch Linux                 base distribution, [core] [extra] [multilib]
    |
ArchISO                    profile format, initramfs hooks, ISO assembly
    |
CachyOS repositories       only for what is exclusive to them
    |
linux-cachyos              the kernel SimulationOS ships
    |
SimulationOS live layer    airootfs/ overlay: identity, live user, services
    |
Hyprland                   Wayland session, started by SDDM
    |
SimulationOS desktop       simos-* commands, one palette, fish
    |
Calamares                  graphical installer, SimulationOS configuration
```

Three sources are deliberately kept distinct:

| Layer | Role |
|---|---|
| **ArchISO** | The architectural baseline. Boot modes, `profiledef.sh` semantics, initramfs hooks and the `/etc/skel` mechanism follow upstream exactly. |
| **CachyOS** | A *component supplier*, not a template. Used for `linux-cachyos` and its prebuilt `linux-cachyos-nvidia-open` module, `cachyos-calamares`, `ckbcomp`, `mkinitcpio-openswap` and the keyring/mirrorlist — nothing else. |
| **SimulationOS** | Identity, live session design, desktop configuration and installer configuration. |

Arch repositories are listed **before** `[cachyos]` in `pacman.conf`, so a
package that exists in both comes from Arch. SimulationOS does not adopt the
CachyOS optimised package set.

Full design rationale: [`docs/architecture.md`](docs/architecture.md).

---

## Prerequisites

Building an ISO requires an **Arch Linux x86_64** host running as root:

| Requirement | Why |
|---|---|
| Linux, `x86_64` | `mkarchiso` is Linux-only; a non-x86_64 host would pacstrap the wrong architecture. |
| `archiso` | Provides `mkarchiso`. |
| `cachyos-keyring`, key `F3B607488DB35A47` trusted | `pacstrap` verifies CachyOS package signatures against the **build host** keyring. Signature checking is never disabled. |
| ~20 GB free disk | Work directory plus the ISO. |
| Network access | Package downloads. |

Provision the CachyOS key on the build host (the official CachyOS procedure):

```bash
sudo pacman-key --recv-keys F3B607488DB35A47 --keyserver keyserver.ubuntu.com
sudo pacman-key --lsign-key F3B607488DB35A47
sudo pacman -Sy --config ./pacman.conf cachyos-keyring cachyos-mirrorlist
sudo pacman -S archiso
```

`scripts/build-iso.sh` checks every one of these and refuses to start with an
exact remediation message rather than failing halfway through a build.

### Not building on Arch?

You do not need to do anything special. `./build.sh` detects the host and runs
the build inside an x86_64 Arch container automatically:

```bash
./build.sh
```

It prints exactly what it decided before doing any work:

```
==> Host:    Darwin arm64
==> Target:  linux x86_64
==> Builder: container
```

The container is pinned to `--platform linux/amd64`, so an arm64 host can
never silently produce an arm64 ISO. On such a host the builder runs under
emulation: correct, but **much** slower than a native x86_64 machine. Prefer
real x86_64 hardware or a VM for routine builds.

---

## Repository structure

```
SimulationOS/
├── build.sh                      THE build entry point
├── profiledef.sh                 archiso manifest (ISO name, boot modes, permissions)
├── packages.x86_64               everything installed into the ISO
├── pacman.conf                   BUILD HOST repo config (explicit CachyOS Server=)
├── bootstrap_packages.x86_64     minimal set for the bootstrap build mode
│
├── airootfs/                     overlay copied into the ISO root
│   ├── etc/
│   │   ├── os-release, issue, motd, hostname, hosts   identity
│   │   ├── passwd, shadow, group, gshadow             the liveuser account
│   │   ├── pacman.conf                                live/installed repo config
│   │   ├── sddm.conf.d/                               greeter + live autologin
│   │   ├── sudoers.d/, polkit-1/rules.d/              live-only privilege policy
│   │   ├── skel/.config/                              the desktop, via /etc/skel:
│   │   │     hypr/ waybar/ mako/ kitty/ wofi/ gtk-*/ starship.toml
│   │   ├── fish/conf.d/simulationos.fish              the shell, for every user
│   │   ├── xdg/simulationos/simos.conf                desktop settings (defaults)
│   │   ├── modprobe.d/ udev/ profile.d/               NVIDIA power + hybrid graphics
│   │   ├── sysctl.d/ systemd/zram-generator.conf      memory: zram the size of RAM
│   │   └── systemd/{system,user}/                     explicit service enablement
│   └── usr/
│       ├── local/bin/            simulationos-install, the simos-* desktop commands
│       ├── lib/simulationos/     common.sh, setup-root, charge limit, GPU fallback
│       └── share/
│           ├── applications/     "Install SimulationOS" launcher
│           ├── backgrounds/simulationos/   cabin (default), singularity
│           ├── grub/themes/simulationos/   the installed system's boot menu
│           ├── pixmaps/
│           └── simulationos/calamares/   the whole installer configuration
│
├── efiboot/                      systemd-boot entries (UEFI)
├── syslinux/                     syslinux menu (BIOS) + PXE
├── grub/loopback.cfg             boot this ISO from an existing GRUB
│
├── scripts/
│   ├── validate-profile.sh       static consistency checks
│   ├── build-iso.sh              environment checks + mkarchiso + checksum
│   ├── clean-build.sh            remove work/ and out/
│   ├── calamares-compat.sh       build step: make sure the installer can load its libraries
│   ├── inspect-iso.sh            L3 artefact inspection
│   ├── boot-test.sh              L4 headless boot (UEFI + BIOS)
│   ├── live-health.sh            L4b live desktop health (renders, no config errors, installer loads)
│   ├── deloop-test.sh            L4b image contracts (de-live, initramfs, Hyprland verifier)
│   ├── install-test.py           L5 real graphical install + boot of the installed disk
│   ├── test-iso.sh               boot it in QEMU yourself (UEFI or BIOS)
│   ├── apply-to-system.sh        update an installed machine from this checkout
│   └── make-branding.py          regenerate the logos and the fastfetch logo
│
├── .github/
│   ├── workflows/
│   │   ├── validate.yml          L1 static validation (seconds, no container)
│   │   ├── iso.yml               L2/L3 clean build + artefact inspection
│   │   ├── boot.yml              L4 QEMU boot, UEFI and BIOS
│   │   ├── acceptance.yml        L4b/L5 live health + full install test
│   │   ├── release.yml           tag -> tested, published release
│   │   ├── codeql.yml            security analysis (Python, workflows)
│   │   └── labeler.yml           PR labels by changed area
│   ├── ISSUE_TEMPLATE/           bug, feature, hardware report forms
│   └── PULL_REQUEST_TEMPLATE.md
│
└── docs/
    ├── architecture.md           design rationale
    ├── adr/                      19 decision records
    └── research/sources.md       primary-source findings
```

---

## Workflow

### Validate

Runs anywhere, including macOS — it never needs `pacman`:

```bash
./scripts/validate-profile.sh
```

It fails the build on things that would otherwise only surface at boot:
boot entries naming a kernel the profile does not install, Hyprland launching
binaries nobody ships, developer-specific paths, dangling systemd symlinks,
missing Calamares module configs, a `deloop` script that stopped removing the
archiso initramfs hook, shell syntax errors, and more.

### Build

```bash
./build.sh
```

This is the **only** build entry point — developers, CI and releases all use
it, so a local build and a CI build cannot drift. It runs natively on Arch
x86_64 and in a container everywhere else.

```bash
./build.sh --validate    # static checks only
./build.sh --clean       # wipe work/ and out/ first
./build.sh --no-cache    # ignore the local package cache
./build.sh --help
```

Produces, in `out/`:

```
simulationos-<version>-x86_64.iso
simulationos-<version>-x86_64.iso.sha256
build-info.json      commit, archiso version, checksum, duration
build.log
```

### Clean

```bash
./scripts/clean-build.sh            # remove work/ and out/
./scripts/clean-build.sh --keep-iso # remove work/ only
```

### Test in a VM

```bash
./scripts/test-iso.sh                 # UEFI (OVMF)
./scripts/test-iso.sh --bios          # legacy BIOS / syslinux
./scripts/test-iso.sh --install       # attach a blank 30G disk and install
./scripts/test-iso.sh --boot-disk     # boot ONLY that disk, no ISO
```

The last two are the manual acceptance test: install to the disk, then boot
the disk with no medium attached.

**Graphics in a VM.** Hyprland needs a virtual GPU. `test-iso.sh` uses
virtio-gpu (`virtio-vga-gl` with 3D on Linux, plain `virtio-vga` with software
rendering on macOS). With a plain VGA adapter (`-vga std`, or a hypervisor's
"standard VGA") Hyprland starts but has no renderer and the screen stays
black. In VirtualBox/VMware enable 3D acceleration; in virt-manager use
"Virtio" video.

### Update an installed machine

A machine installed from an older ISO is brought up to this checkout without
reinstalling:

```bash
sudo ./scripts/apply-to-system.sh        # packages, /usr, /etc, services, boot menu
./scripts/apply-to-system.sh --user      # your ~/.config, reloaded live
```

Every replaced file is backed up first; `sudo ./scripts/apply-to-system.sh
--rollback` restores them. Your own `hypr/user.lua`, `simos.conf` and fish
`config.fish` are never touched.

### Automated installation test

```bash
./scripts/install-test.py             # needs qemu, OVMF and tesseract
```

Drives the whole journey unattended, the way CachyOS tests its installer
(keyboard and mouse through QEMU, OCR to read the screen): boot the ISO, open
"Install SimulationOS" from the desktop, click through Calamares, install to a
blank disk (UEFI + GPT + ext4 + GRUB), power off, **boot the disk without the
ISO**, log in through SDDM, assert on the running system, reboot, and power
off. Screenshots of every step, logs and the result matrix land in
`out/install-test/`. CI runs this on every push (`acceptance.yml`).

---

## Boot and installation flow

**Live medium**

```
Firmware → syslinux (BIOS) / systemd-boot (UEFI)
         → linux-cachyos + archiso initramfs
         → SquashFS root (/run/archiso)
         → systemd → graphical.target
         → SDDM → autologin liveuser → Hyprland
```

**Installation**

```
Live session → "Install SimulationOS" (bar button / application menu)
  → simulationos-install: preflight (install source, libraries, display)
  → pkexec → Calamares
  → partition → mount → unpackfs (copy the live SquashFS)
  → machineid → fstab → locale → keyboard → localecfg
  → removeuser (liveuser)
  → simulationos-deloop (strip live config, install the kernel into /boot,
                         drop the archiso mkinitcpio config, pacman keyring,
                         remove the NVIDIA driver if there is no NVIDIA GPU)
  → initcpiocfg → initcpio (a NORMAL, non-archiso initramfs)
  → users → networkcfg → displaymanager → hwclock → services-systemd
  → packages (remove installer-only packages)
  → grubcfg → bootloader (GRUB on the target ESP)
  → simulationos-verify-target (refuse to report success for an unbootable
                                or still-live system)
  → umount → reboot into the installed system
```

Because the offline installer copies the live filesystem verbatim, the target
initially inherits every live concession. `simulationos-deloop` removes them:
SDDM autologin, tty autologin, NOPASSWD sudo (replaced by a password-prompting
`%wheel` rule), the permissive polkit rule, the archiso initramfs
configuration, archiso-only units, `/home/liveuser` — and it **locks the root
account**, which the live medium leaves passwordless. It runs *before* the
initramfs is generated; the reverse order would bake the live-medium hooks
into the installed system. It exits non-zero if a security- or boot-critical
step cannot be completed, which fails the installation visibly.

The supported ("golden") path is deliberately narrow:
**x86_64, UEFI, GPT, ext4, GRUB, offline install.**

---

## Known limitations

- **NVIDIA:** the open kernel driver supports Turing (GTX 16, RTX 20) and
  newer. Older GeForce cards run on `nouveau` (`simulationos-gpu-fallback`);
  the closed legacy driver is not offered.
- **Installer model:** offline only. The `unpackfs` module copies the live
  SquashFS; there is no online package selection.
- **Bootloaders:** the installed system always gets GRUB. No systemd-boot,
  rEFInd or Limine choice.
- **Filesystems:** the installer offers ext4 only until that path has a clean
  record; btrfs/xfs/f2fs are not offered.
- **Virtual machines need a virtual GPU** (virtio-gpu, or 3D acceleration
  enabled). This is a Hyprland requirement; see "Test in a VM".
- **Installer library compatibility:** `cachyos-calamares` can lag behind an
  Arch Boost update. The build detects this and stages the matching,
  signature-verified Boost libraries for the installer only
  (`scripts/calamares-compat.sh`).
- **No disk encryption flow** has been exercised, though the LUKS-capable
  Calamares modules and `cryptsetup` are present.
- **Secure Boot** is not supported.
- **Locale defaults** to `C.UTF-8` on the live medium; the installer sets the
  real locale for the target.
- **sshd is installed but not enabled** on the live medium, unlike upstream
  archiso. Start it manually after setting a password if you need it.
- The SquashFS is `zstd`-compressed (ADR 0018): a slightly larger ISO for a
  much faster live session and installation.

---

## Verification status

Everything below was done on a **macOS arm64** workstation, which cannot run
`mkarchiso`, `pacman` or an x86_64 QEMU guest. Nothing here claims a boot that
did not happen.

| Item | Status | Evidence |
|---|---|---|
| Upstream archiso/CachyOS/Calamares research | VERIFIED | primary sources, file+line, in `docs/research/sources.md` |
| Dependency resolution against real repos | VERIFIED | x86_64 Arch container: 144 requested -> **577 resolved**, exactly 6 from `[cachyos]` |
| Profile internal consistency | VERIFIED | `validate-profile.sh` passes |
| Validator actually catches regressions | VERIFIED | 11/11 fault injections caught |
| Shell syntax + shellcheck + YAML/JSON | VERIFIED | clean |
| **ISO builds end to end** | **VERIFIED** | `simulationos-2026.09.27-x86_64.iso`, 2,186,756,096 bytes, sha256 `caf09548…6f77e8`, archiso 90-1, mkarchiso 803 s |
| **`linux-cachyos` is the kernel in the artefact** | **VERIFIED** | ISO contains `arch/boot/x86_64/vmlinuz-linux-cachyos` + `initramfs-linux-cachyos.img` |
| **Both bootloaders present in the artefact** | **VERIFIED** | `boot/syslinux/isolinux.bin` (BIOS) and `EFI/BOOT/BOOTX64.EFI` + `loader/entries/01-simulationos-linux.conf` (UEFI) |
| **Boot menus branded, kernel references correct** | **VERIFIED** | menus extracted *from the ISO*: say SimulationOS, no "Arch Linux install medium", both point at `vmlinuz-linux-cachyos` |
| **Installer source path matches the ISO layout** | **VERIFIED** | `arch/x86_64/airootfs.sfs` present and equals the `unpackfs.conf` source |
| **ISO boots (UEFI)** | **VERIFIED** | QEMU+OVMF: systemd-boot menu -> kernel -> `SimulationOS Linux 7.2.7-1-cachyos (ttyS0)` / `simulationos login:` (that build's banner still carried the old release-stage suffix) |
| ISO boots (BIOS/syslinux) | NOT TESTED | `./scripts/boot-test.sh` with `SIMOS_BOOT_TEST_FIRMWARE=bios` |
| Hyprland live session | NOT TESTED | requires a boot |
| Calamares run / full install / installed-system boot | NOT TESTED | requires a boot |
| Hardware (real GPUs, Wi-Fi, laptops) | NOT TESTED | no hardware matrix yet |

### Desktop integration (December 2026)

The SimulationOS desktop (the `simos-*` commands, theme, fish, NVIDIA) was
developed and run daily on real hardware (MSI laptop, Intel UHD + GTX 1650,
Hyprland 0.57) before it was folded into this profile. For the profile itself:

| Item | Status | Evidence |
|---|---|---|
| Package set resolves | VERIFIED | `pacman -Sp` against current repos: 188 requested -> 848 resolved, 10 from `[cachyos]`, no conflicts. `p7zip` (gone from Arch) replaced by `7zip` |
| Profile consistency | VERIFIED | `validate-profile.sh` passes; 11/11 new fault injections caught (fish, GRUB theme, NVIDIA set, release-stage wording, permissions, wallpaper, Python/fish syntax) |
| Hyprland config of a new user | VERIFIED | `Hyprland --verify-config` on a fresh `/etc/skel` home: config ok (theme.lua and user.lua loaded) |
| Theme engine on skel files | VERIFIED | switch to another palette and back restores the shipped files byte-for-byte |
| First-login welcome | VERIFIED | full run with simulated answers; steps count correctly, keyboard keeps the installer's layout |
| fish start-up | VERIFIED | ~40 ms with cached integrations (was ~390 ms) |
| `apply-to-system.sh` | VERIFIED (files) | `SIMOS_DEST` test run: all 80 desktop files installed, modes as in the ISO; `--user` keeps `user.lua` and the active theme |
| ShellCheck of the new scripts | NOT RUN LOCALLY | runs in CI (`validate.yml`) |
| ISO build, live boot, install with this change | NOT TESTED | `sudo ./build.sh`, then `./scripts/install-test.py` |
| GRUB theme rendering | NOT TESTED | needs a boot of an installed disk |

The ISO was built on macOS arm64 through the containerised x86_64 builder and
booted under QEMU/TCG emulation. The UEFI boot reached a login prompt showing
the SimulationOS banner on the CachyOS kernel, which proves firmware ->
systemd-boot -> kernel -> initramfs -> systemd -> getty end to end.

It does **not** prove the graphical session: SDDM and Hyprland starting, the
installer running, or an installed system booting on its own are all still
untested. Kernel and systemd status output goes to tty0 rather than the serial
console, so those stages are reported as "n/a" rather than as failures.

The first real run should be:

```bash
./scripts/validate-profile.sh && sudo ./scripts/build-iso.sh
./scripts/test-iso.sh --install
./scripts/test-iso.sh --boot-disk
```

---

## Contributing and releases

- [CONTRIBUTING.md](CONTRIBUTING.md): how to propose, test and land a change.
- Every pull request is validated, built, boot-tested (UEFI and BIOS) and
  install-tested by CI before it can merge.
- Releases are cut by pushing a `vYYYY.MM.DD` tag. `release.yml` runs the
  same pipeline and publishes the ISO with `SHA256SUMS` and signed build
  provenance (`gh attestation verify`). See [CHANGELOG.md](CHANGELOG.md).
- Security problems: [SECURITY.md](SECURITY.md), reported privately.

## Upstream dependencies

| Project | Used for | Licence |
|---|---|---|
| [Arch Linux](https://archlinux.org) | Base system and repositories | various |
| [archiso](https://gitlab.archlinux.org/archlinux/archiso) | ISO build system, profile format | GPL-3.0 |
| [CachyOS](https://cachyos.org) | `linux-cachyos`, `cachyos-calamares`, keyring/mirrorlist | GPL-3.0 and others |
| [Hyprland](https://hypr.land) | Wayland compositor | BSD-3-Clause |
| [Calamares](https://calamares.io) | Installer framework | GPL-3.0 |

SimulationOS packages and configures these projects; it does not claim
authorship of them. `syslinux/splash.png` and the `livecd-sound` accessibility
helper are inherited from archiso and remain under their original terms.

---

## Licence

See [LICENSE](LICENSE).
