# ADR 0023 - System snapshots with Snapper on Btrfs

**Status:** open · 2026-12-05 · needs the maintainer's approval before the
installer changes (it affects user data and bootability)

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

## Proposed decision
- New installs: Btrfs with subvolumes `@` (root), `@home`, `@log`, `@pkg`
  (package cache, excluded) and `@snapshots`; Snapper config for `/` only;
  snap-pac and grub-btrfs installed and enabled; retention 10 pre/post
  pairs and 5 manual snapshots by default.
- SimulationOS adds the experience on top: the history view, plain
  descriptions, storage use, restore with a clear confirmation, and the
  CI test (install → snapshot → break → boot the snapshot → roll back).
- ext4 stays supported (existing installs, users who choose it); there,
  the UI shows `simos-update undo` and explains that snapshots need Btrfs.
  Existing ext4 installs are never converted.
- The installer offers ext4 explicitly; the default switches to Btrfs only
  once the CI restore test passes.

## Consequences
- Supersedes the provisional part of ADR 0011 once implemented.
- Encryption (LUKS, issue #7) must be tested with the new layout.
- Snapshots use disk space: the UI must show how much and allow cleanup.

## Sources
- ArchWiki, Snapper: https://wiki.archlinux.org/title/Snapper
- snap-pac(8): https://man.archlinux.org/man/snap-pac.8.en
- Timeshift: https://github.com/linuxmint/timeshift
