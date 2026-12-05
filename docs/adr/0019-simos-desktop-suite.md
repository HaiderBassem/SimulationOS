# ADR 0019 - The desktop is a set of small simos-* commands

**Status:** accepted · 2026-12-05

## Context
A Hyprland desktop is assembled from parts that know nothing of each other.
Laptop behaviour (battery, charge limit, idle, GPU), menus (Wi-Fi, Bluetooth,
notifications, settings) and the look have to be supplied by the distribution.

## Decision
Each concern is one command in `/usr/local/bin`, a shell or Python script
with no dependency beyond packages in `packages.x86_64`:
anim, battery, bluetooth, capture, clipboard, dev, doctor, gpu, idle, keys, layout,
lock, memory, menu, mode, nightlight, notifications, osd, powermenu, prayer, quick,
screenshot, session, theme, update, wallpaper, welcome, wifi.

They share `/usr/lib/simulationos/common.sh` and one KEY=value settings file
(`/etc/xdg/simulationos/simos.conf`, overridden per user). Root steps go
through `/usr/lib/simulationos/setup-root`, run visibly with `sudo`.
`simos-doctor` checks the whole system and says how to fix what it finds.
Every function has exactly one entry point and one bar icon.

## Consequences
Everything is readable and patchable in place, and `validate-profile.sh`
can check that every command a config starts is shipped. An installed machine
is updated from a checkout with `scripts/apply-to-system.sh`. The cost is
that the commands are distribution code SimulationOS must maintain.
