# ADR 0023 - System snapshots with Snapper on Btrfs

**Status:** accepted · 2026-12-06 (maintainer's approval) · supersedes the
provisional ADR 0011 for new installs

## Problem
An update or a change can leave the system broken. Today `simos-update undo`
reinstalls the previous package versions from the cache (works on ext4, but
only for packages, and only if the system still boots to a terminal). Users
expect a "go back to yesterday" that also covers configuration and works
from the boot menu. See [research §3](../research/desktop-features.md#3-system-time-machine-snapshots).

## Requirements
1. Automatic snapshots before and after every package transaction, plus
   manual ones with a description.
2. Boot into a snapshot from GRUB when the system no longer starts.
3. Restore that is tested in CI, not only implemented.
4. Retention limits, visible storage use, failure on low space without
   deleting user data.
5. Never presented as a backup of personal files.

## Options
| Option | Assessment |
|---|---|
| **Snapper + snap-pac + grub-btrfs on Btrfs** | mature, packaged for Arch, pre/post pairs per pacman transaction, boot entries; needs Btrfs with a subvolume layout |
| Timeshift (Btrfs mode) | also mature; requires an Ubuntu-style `@`/`@home` layout; overlaps Snapper; GTK 3 UI we would not use |
| Timeshift (rsync mode) on ext4 | works on the current filesystem, but copies files (slow, large, not atomic) |
| Our own snapshot engine | no: duplicates mature tools |

## Decision
- New installs: Btrfs with subvolumes `@` (root), `@home`, `@snapshots`,
  `@log`, `@cache` (package cache, excluded) and `@tmp`; Snapper config for
  `/` only; snap-pac and grub-btrfs installed and enabled; number cleanup
  keeps the last 20 snapshots (about 10 pre/post pairs); manual snapshots
  and the first one ("Fresh install") are never cleaned up.
- SimulationOS adds the experience on top: the history view, plain
  descriptions, storage use, restore with a clear confirmation, and the
  CI test (install → snapshot → break → boot the snapshot → roll back).
- ext4 stays supported (existing installs, users who choose it); there,
  the UI shows `simos-update undo` and explains that snapshots need Btrfs.
  Existing ext4 installs are never converted.
- The installer offers ext4 explicitly; the default switches to Btrfs only
  once the CI restore test passes.

## Implementation
| Piece | Where |
|---|---|
| Subvolumes, mount options (`compress=zstd:1`) | `calamares/modules/mount.conf` |
| Snapper config written as a file, not `create-config` (which would nest `.snapshots` in `@` and lose every snapshot on restore); first snapshot after GRUB, so it holds `grub.cfg`; ext4: the packages are removed | `calamares/scripts/simulationos-snapshots` |
| Booting a read-only snapshot: grub-btrfs's own overlay hook is busybox-only, and SimulationOS uses the systemd initramfs, where it never runs. A systemd initrd unit puts a tmpfs overlay on `/sysroot` instead | `/usr/lib/initcpio/install/simulationos-snapshot-overlay`, `/usr/lib/simulationos/initrd/` |
| Restore: `@` renamed to `@replaced-DATE`, a writable snapshot of N becomes `@`; GRUB and fstab find root by the name. Undoes itself if the copy fails | `/usr/lib/simulationos/snapshot-restore`, behind `simos-admin snapshot-restore N` (polkit `auth_admin`, every time) |
| What a person sees | `simos snapshots` (`simos/snapshots.py`) |
| The test the default depends on | `scripts/install-test.py`: "Snapshots" (layout, config, first snapshot, GRUB menu, initrd unit) and "Snapshot restore" (break, restore, reboot: damage gone, `/home` intact, old system kept) |

Not done yet: a Settings page for the list and restore; booting a snapshot
from the GRUB menu is not yet driven by the automated test (the menu is
generated and checked; the overlay unit is in the image).

## Consequences
- Supersedes the provisional part of ADR 0011 once implemented.
- Encryption (LUKS, issue #7) must be tested with the new layout.
- Snapshots use disk space: the UI must show how much and allow cleanup.

## Sources
- ArchWiki, Snapper: https://wiki.archlinux.org/title/Snapper
- snap-pac(8): https://man.archlinux.org/man/snap-pac.8.en
- Timeshift: https://github.com/linuxmint/timeshift
