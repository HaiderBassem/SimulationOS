# ADR 0020 - A notification center instead of popups only

**Status:** accepted · 2026-12-05 · supersedes the `mako` choice in ADR 0004

## Context
With `mako`, a notification was a popup and nothing else: once it timed out
it was gone from the screen, a critical one stayed until clicked, and the
history was a text menu. Quick settings were spread over the bar as separate
icons (stay awake, night light, power profile, brightness, media, Do Not
Disturb), next to a window title that repeated the window's own.

GNOME, macOS, Windows, Android and iOS all solve this the same way: one
indicator in the bar opens a panel with the notifications you have not
dismissed, Do Not Disturb, the most used toggles and sliders, and media.

## Decision
`swaync` (SwayNotificationCenter, Arch `extra`) replaces `mako`:

- the bell in the bar shows the count and Do Not Disturb; click (or Super+I)
  opens the panel, Super+Shift+I dismisses everything;
- the panel holds quick settings (`simos-quick`: Wi-Fi, Bluetooth, night
  light, light mode, stay awake, power saver; screenshot, record, settings),
  volume (per app) and brightness sliders, media, Do Not Disturb and the notifications;
- the bar keeps state plus each icon's main action, and loses the duplicates
  (media, brightness, the three toggles, the separate DND icon); the focused
  window's icon and title stay, as in the macOS menu bar;
- key OSDs (`simos_osd`) stay transient: they replace each other, show during
  Do Not Disturb and never enter the panel.

## Consequences
Every notification can be seen again and dismissed one by one or all at once.
The panel is themed by `simos-theme` like the bar. `swaync` pulls in GTK 4
and libadwaita (already on the image through other apps). `validate-profile.sh`
checks that every command the panel runs is shipped.
