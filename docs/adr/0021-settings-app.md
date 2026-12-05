# ADR 0021 - A Settings app over `simos.conf`

**Status:** accepted · 2026-12-05

## Context
Every SimulationOS option was reachable, but in pieces: wofi menus for the
theme, wallpaper and animations, `simos.conf` for behaviour, `user.lua` for
Hyprland, and no way at all to set a display's resolution or scale without
writing Lua. People expect one Settings window, as on GNOME, KDE, macOS,
Windows and phones, where they can see the current value, change it and see
the result at once.

## Decision
`simos-settings`: a GTK 4 + libadwaita app in Python
(`/usr/lib/simulationos/settings`), using the same stack already on the
system for blueman and swaync.

- **Declarative.** `pages.py` lists every page, group and row; a row is
  a title plus a getter and a setter. The window (`app.py`) knows no
  particular setting. Adding one is one line.
- **No new storage.** Settings writes the same `KEY=value` lines to
  `~/.config/simulationos/simos.conf` that `simos_set` does, and runs the
  existing commands (`simos-theme`, `simos-wallpaper`, `simos-anim`,
  `simos-battery`, `simos-mode`, `simos-nightlight`…). The menus, keys and
  Settings can never disagree.
- **Hyprland options from `simos.conf`.** `hyprland.lua` maps keys
  (`GAPS_IN`, `ROUNDING`, `NATURAL_SCROLL`, …) to `hl.config` in
  `SimOS.OPTIONS` and applies them at start and on `SimOS.apply_settings()`,
  which Settings calls through `hyprctl eval`. `user.lua` still loads last
  and wins.
- **Displays** go to `~/.config/hypr/monitors.lua`, one line per output,
  and revert after 15 seconds unless confirmed.
- **Safe by construction.** Every change runs in the background; a failure
  becomes a message and the control goes back to the old value. One broken
  row shows "Not available" instead of hiding its page.

## Consequences
- Three packages become explicit: `python-gobject`, `gtk4`, `libadwaita`
  (already pulled in on the live system).
- The validator checks that every `KEY` the app or `SimOS.OPTIONS` uses has
  a default in `/etc/xdg/simulationos/simos.conf`, and every command it runs
  ships.
- The wofi menus stay as fast keyboard paths; Settings is the visible one.
