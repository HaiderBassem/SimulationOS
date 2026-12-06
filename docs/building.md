# Building and developing SimulationOS

This repository is an **archiso profile**: the build recipe that `mkarchiso`
turns into `out/simulationos-<version>-x86_64.iso`. This guide is for
people who change SimulationOS. To *use* it, see [install.md](install.md) and
[using.md](using.md).

- [Quick start](#quick-start)
- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Repository structure](#repository-structure)
- [Workflow](#workflow)
- [Boot and installation flow](#boot-and-installation-flow)
- [How changes are tested](#how-changes-are-tested)
- [Releasing](#releasing)
- [Known limitations](#known-limitations)

## Quick start

```bash
git clone https://github.com/HaiderBassem/SimulationOS && cd SimulationOS
./scripts/validate-profile.sh     # seconds, runs anywhere
(cd tests && python3 -m unittest) # unit tests, a fraction of a second
./build.sh                        # the ISO, natively on Arch or in a container
./scripts/test-iso.sh             # boot it in QEMU
```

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

Full design rationale: [`architecture.md`](architecture.md).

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
│   │   │     hypr/ waybar/ swaync/ kitty/ wofi/ gtk-*/ starship.toml
│   │   ├── fish/conf.d/simulationos.fish              the shell, for every user
│   │   ├── xdg/simulationos/simos.conf                desktop settings (defaults)
│   │   ├── modprobe.d/ udev/ profile.d/               NVIDIA power + hybrid graphics
│   │   ├── sysctl.d/ systemd/zram-generator.conf      memory: zram the size of RAM
│   │   └── systemd/{system,user}/                     explicit service enablement
│   └── usr/
│       ├── local/bin/            simulationos-install, the simos-* desktop commands
│       ├── lib/simulationos/     common.sh, setup-root, charge limit, GPU fallback,
│       │                         settings/ (the Settings app: pages.py lists every setting)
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
│   ├── check-doc-links.py        every Markdown link and anchor resolves
│   ├── make-sbom.py              SBOM (SPDX 2.3) of the built image; spdx-ids.txt pins the licence list
│   ├── release-assets.sh         ISO -> release files (split, verify, SHA256SUMS)
│   ├── release-notes.sh          the release notes
│   ├── mirror-sourceforge.sh     upload the single-file ISO to SourceForge
│   ├── replace-notes-section.py  add the mirror link to published notes
│   └── make-branding.py          regenerate the logos and the fastfetch logo
│
├── .github/
│   ├── workflows/
│   │   ├── validate.yml          L1 static validation (seconds, no container)
│   │   ├── iso.yml               L2/L3 clean build + artefact inspection
│   │   ├── boot.yml              L4 QEMU boot, UEFI and BIOS
│   │   ├── acceptance.yml        L4b/L5 live health + full install test
│   │   ├── release.yml           tag -> tested, signed, published release
│   │   ├── mirror.yml            single-file ISO on SourceForge
│   │   ├── weekly.yml            the full pipeline on main every Monday
│   │   ├── codeql.yml            security analysis (Python, workflows)
│   │   └── labeler.yml           PR labels by changed area
│   ├── ISSUE_TEMPLATE/           bug, feature, hardware report forms
│   └── PULL_REQUEST_TEMPLATE.md
│
├── CHANGELOG.md  CONTRIBUTING.md  SECURITY.md  SUPPORT.md  CODE_OF_CONDUCT.md
│
└── docs/
    ├── install.md                installing, step by step (users)
    ├── using.md                  shortcuts, menus, everyday tasks (users)
    ├── building.md               this guide
    ├── architecture.md           design rationale
    ├── adr/                      decision records
    └── research/sources.md       primary-source findings
```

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

It also runs ShellCheck exactly as CI does: the files listed by
`scripts/shell-files.sh`, at warning level, with the version CI pins. If
ShellCheck is not installed, it uses the official image of that version
through docker, so passing locally means passing in CI.

### Unit tests

```bash
cd tests && python3 -m unittest -v
```

`tests/` covers Simulation Core ([docs/core.md](core.md)), the calculator and
the island. The readers run against generated `/proc` and `/sys` trees (a
battery of each kind, a sleeping NVIDIA card, a process tree), never the
machine you run them on, so they pass the same way in CI. A new module comes
with its tests, including a machine that lacks the hardware or tool.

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
simulationos-<version>-x86_64.iso.spdx.json     SBOM: every package, version, licence (SPDX 2.3)
simulationos-<version>-x86_64.iso.packages.txt  the same list, plain text
build-info.json      commit, archiso version, builder image (by digest), checksum, duration, package count
build.log
```

**The version** is the build date plus the commit, e.g.
`2026.12.06+g1a2b3c4` (`.dirty` added when there are uncommitted changes).
Only a release is named with the date alone, so a build can never be
mistaken for the release of the same day.

**Reproducible builds.** `SOURCE_DATE_EPOCH` fixes every timestamp mkarchiso
writes, the ISO's UUID and label, and the version in its name. CI sets it to
the commit time; a release sets it to the tag's date. To rebuild a release,
check out its tag and give both its date and its version:

```bash
git checkout v2026.12.05
SOURCE_DATE_EPOCH=$(date -u -d "2026-12-05 12:00" +%s) SIMOS_RELEASE_VERSION=2026.12.05 ./build.sh
```

**Faster downloads.** A first build downloads about 2 GB of packages. In a
container the builder uses the Arch image's mirrorlist (the global CDN), which
can be far slower than a mirror near you. Give it your own list:

```bash
SIMOS_MIRRORLIST=/etc/pacman.d/mirrorlist ./build.sh    # the mirrors this Arch machine uses
```

It is mounted read-only for `[core]`, `[extra]` and `[multilib]`; `[cachyos]`
keeps the servers pinned in `pacman.conf`. Packages are verified against the
keyring either way, so a mirror changes only the speed. Downloaded packages
stay in `.cache/pacman` for the next build.

### Clean

```bash
./scripts/clean-build.sh            # remove work/ and out/
./scripts/clean-build.sh --keep-iso # remove work/ only
```

### Test in a VM

QEMU with KVM, no libvirt needed. On Arch:

```bash
sudo pacman -S --needed qemu-desktop edk2-ovmf   # QEMU with a window, and UEFI firmware
```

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
`out/install-test/`. CI runs this for every pull request (`acceptance.yml`).

### Adding a setting

Every `simos.conf` key is defined once, in the schema
`airootfs/usr/lib/simulationos/simos/config.py`: its type, default, range
(or choices, or pattern) and a description. Then:

1. Add the key to the schema:
   ```python
   _k("DIM_INACTIVE", "bool", "0", "Dim windows you are not using"),
   ```
2. Add the same default, with a comment, to
   `airootfs/etc/xdg/simulationos/simos.conf`.
3. Regenerate the shell's copy of the schema:
   ```bash
   python3 -B -c 'import sys; sys.path.insert(0, "airootfs/usr/lib/simulationos"); from simos import config; print(config.tsv(), end="")' \
       > airootfs/usr/lib/simulationos/simos.conf.schema
   ```
4. Add one row in the right group of
   `airootfs/usr/lib/simulationos/settings/pages.py`. Defaults and ranges
   come from the schema:
   ```python
   Switch("Dim inactive windows", "The window you use stands out", **desktop_bool("DIM_INACTIVE")),
   Spin("Rounded corners", "Radius in pixels", **desktop_num("ROUNDING")),
   ```
5. A Hyprland option also needs its line in `SimOS.OPTIONS` in
   `hyprland.lua`, with the same default.

`conf_*` rows save the key; `desktop_*` rows also re-apply Hyprland at once.
Anything else uses `get=` and `set=`, and `Choice`, `Spin`, `Button`, `Info`
or `Custom` (`widgets.py`). Commands read keys with `simos_get KEY DEFAULT`
(shell) or `config.get(KEY)` (Python). Either way, an invalid value in your
file falls back to the default instead of breaking the command, and
`simos config check` says what is wrong.

The validator checks that the schema, the shipped file, the shell schema and
`hyprland.lua` agree, and that every key a command reads is in the schema.
`tests/test_config.py` checks that the shell and Python read every key the
same way. Search, error toasts and undo-on-failure come for free in
Settings. Try it from the checkout without installing:

```bash
SIMOS_SETTINGS_DIR=airootfs/usr/lib/simulationos/settings airootfs/usr/local/bin/simos-settings
```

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

## How changes are tested

Every pull request goes through the same pipeline, and a release is published
only if it passes again on the tagged commit:

| Level | Workflow | What it proves |
|---|---|---|
| L1 | `validate.yml` | Unit tests pass. The profile is consistent: every command the desktop starts is shipped, boot entries name the shipped kernel, permissions, installer order, no personal paths, shell/Python/YAML/JSON syntax, ShellCheck, actionlint. The validator must also *reject* injected regressions. |
| L2 | `iso.yml` | The ISO builds from scratch in a clean Arch container. |
| L3 | `iso.yml` | The artefact contains the right kernel, both bootloaders, branded menus and the installer's source image. |
| L4 | `boot.yml` | The ISO boots in QEMU with UEFI **and** BIOS firmware. |
| L4b | `acceptance.yml` | The live desktop is healthy (SDDM, Hyprland without config errors or deprecations, network, sound, portals, installer loads; Simulation Core reports the real machine; search, overview and the command center open); the image contracts hold (de-live, initramfs, Hyprland verifier). |
| L5 | `acceptance.yml` | The graphical installer is driven like a person would (keyboard, mouse, OCR), installs to a blank disk, and the installed disk then boots **on its own**, twice, to a logged-in desktop. Screenshots of every step are kept as evidence. |

Also on every pull request: CodeQL security analysis of the Python tools and
the workflows, actionlint, a documentation link check, and a rehearsal of
the release tooling (SBOM licence parser, ISO split and join, checksums,
release notes) with a fake ISO. The SBOM of every built ISO is validated with
the official SPDX tools.

**Weekly** (`weekly.yml`): the whole pipeline runs on `main` every Monday,
because Arch Linux is rolling and an unchanged profile can break when
upstream changes. A failure opens an issue labelled `ci`. Dependabot updates
the actions weekly too.

**Hardware.** The desktop is used daily on an MSI GF63 laptop (Intel UHD +
GTX 1650, hybrid graphics). Other machines are tracked through
[hardware reports](https://github.com/HaiderBassem/SimulationOS/issues?q=label%3Ahardware);
please add yours.

**Not covered by CI:** Secure Boot (unsupported), disk encryption, the GRUB
theme on real firmware, Wi-Fi/Bluetooth/suspend on real hardware.

## Releasing

1. Move the `[Unreleased]` entries in `CHANGELOG.md` under a new
   `## [YYYY.MM.DD]` heading and merge that to `main`.
2. Tag and push:
   ```bash
   git tag -a v2026.12.05 -m "SimulationOS 2026.12.05" && git push origin v2026.12.05
   ```
3. `release.yml` builds that exact version (the ISO is named after the tag),
   runs the full pipeline on it, and only then publishes, in the protected
   `release` environment:
   - the ISO, split into parts when it exceeds GitHub's 2 GiB file limit
     (the parts are joined back and checked against the ISO's SHA-256 before
     anything is uploaded);
   - `SHA256SUMS` covering every asset;
   - the SBOM (`.spdx.json`) and package list (`.packages.txt`);
   - signed SLSA build provenance and an SBOM attestation (Sigstore), which
     anyone can check with `gh attestation verify`;
   - release notes from the changelog, with exact download and join
     commands for Linux, macOS and Windows, plus the merged pull requests;
   then downloads what it published and compares it with what it built.

   The asset, notes and mirror logic lives in `scripts/release-assets.sh`,
   `scripts/release-notes.sh` and `scripts/mirror-sourceforge.sh`, so it is
   shellchecked and rehearsed on every
   pull request.

**Single-file downloads.** The ISO is larger than GitHub's per-file limit.
Like most distributions, SimulationOS also publishes it as one file on
SourceForge. After each release `mirror.yml` downloads the published parts,
joins them, checks the result against `SHA256SUMS`, uploads it over rsync+ssh
(SourceForge's host keys are pinned in `.github/sourceforge_known_hosts`), and
adds the single-file link to the top of the release's Download section. Run it
for an existing release with `gh workflow run mirror.yml -f tag=v2026.12.05`.

Set up once:

1. Create a SourceForge account and a project; note its *unix name* (the
   `example` in `sourceforge.net/projects/example`).
2. Generate a key pair just for this: `ssh-keygen -t ed25519 -N '' -C simulationos-mirror -f sf_mirror`.
3. Add `sf_mirror.pub` to the account: SourceForge → Account Settings →
   SSH Settings.
4. Store the private key in the `sourceforge` environment (deployments from
   `main` and `v*` tags only), then delete it locally:
   `gh secret set SOURCEFORGE_SSH_KEY --env sourceforge < sf_mirror && rm sf_mirror`.
5. Set the variables: `gh variable set SOURCEFORGE_PROJECT --body <unix name>`
   and `gh variable set SOURCEFORGE_USER --body <user name>`.

Without `SOURCEFORGE_PROJECT` the mirror is skipped.

Tags with a suffix (`v2026.12.05-rc1`) become pre-releases. Release tags are
protected and cannot be moved or deleted.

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
