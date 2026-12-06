# Changelog

All notable changes to SimulationOS. Releases are named by date (CalVer,
`YYYY.MM.DD`); the release workflow puts each version's section at the top of
its GitHub Release. Format: [Keep a Changelog](https://keepachangelog.com).

## [Unreleased]

### The desktop
- **The first-login setup speaks Arabic** (#13) when Arabic is your
  language: every question, answer and notification. SimulationOS's own
  messages now use GNU gettext, so any language can be added by translating
  one file (docs/translating.md); the other commands and Settings follow.
- **The live system's desktop is ready 4 s sooner** (#75): 4.2 s instead of
  8.3 s to the desktop in a VM. pacman's keyring is still filled at every
  live boot, now alongside the desktop instead of before it; SimulationOS's
  own tools wait for it before installing anything.
- **Wi-Fi follows your country's rules** (#73): the installer sets the
  regulatory country from the time zone you pick, so the 5 GHz channels and
  transmit power your country allows are used, not the world domain's
  minimum. Settings → Advanced → Wi-Fi → *Country* changes it (asks for
  your password). `apply-to-system.sh` sets it on an existing system where
  none is set. Every boot also stops logging `set-wireless-regdom failed`.
  A time zone whose country wireless-regdb does not list (Iraq, UTC) sets
  the world domain explicitly: no gain there, but no error either.
- **Printing, without drivers.** CUPS is installed. Network printers
  (IPP Everywhere, AirPrint) and USB printers that speak IPP-over-USB show
  up in every print dialog by themselves; Settings → Advanced → *Printers*
  (system-config-printer) adds others and manages jobs. To find printers,
  avahi-daemon now runs: the computer answers `name.local` and service
  queries on the local network (it announces no hardware details and shares
  no printers or files). Ghostscript is included because printers that only
  accept raster need it. `apply-to-system.sh` installs and enables it.
- **Go back in time** (Btrfs installs, now the installer's default):
  SimulationOS keeps snapshots of the system, before and after every update
  and of the fresh install, plus any you take (`simos snapshots create`).
  `simos snapshots restore N` makes one the system from the next restart;
  when the system no longer starts, pick a snapshot in the boot menu.
  Your files in `/home` are never rolled back, and the system as it was is
  kept. The installer test now breaks an installed system, goes back, and
  checks the damage is gone and `/home` intact. ext4 stays available and
  existing installs are not converted. Snapshots are not a backup: they are
  on the same disk.
- **Firmware updates in the same step as the system's**: `simos-update`
  (the bar's update icon) checks the BIOS/UEFI, SSD and dock firmware their
  makers publish on the LVFS, shows what it found and installs it only after
  you say yes. fwupd's local-network sharing (passim) is masked. After an
  update on a Btrfs install it names the snapshot taken before it.
- **Super+Shift+B** (or the keyboard's browser key) opens the web browser:
  your default, Firefox to start with. Before, the only way to start it
  was to type its name in Search.
- **Videos, music and text open on double-click**: mpv and Mousepad are
  installed and set as defaults (before, nothing opened them). Firefox and
  Mousepad spell-check in English.
- **Dolphin is the file manager** (Super+E), in place of Thunar, and Ark
  opens archives. It wears the theme: its colours follow the theme, your
  accent and light or dark, and change while it is open. It shows picture
  and video thumbnails, and phones and cameras over USB (MTP). Qt apps get
  the theme's colours through qt6ct; KDE's own Plasma integration was not
  used, as it would pull in KWin and the Plasma workspace (~150 MB) for one
  file manager. Thunar, Xarchiver and Tumbler are no longer installed;
  `apply-to-system.sh` lists them for removal on an existing system.
- **Command center** (Ctrl+Shift+Esc, a click on the bar's CPU, memory or
  temperature, or *Command Center* in search) — is the computer coping? A
  verdict in plain words first, then what needs attention with the evidence
  and what to do, the vital signs (with *pressure*: how long apps waited for
  the processor or memory, not only how much is used), and the apps using
  the machine most, each with End (asks first; force only if it hangs). The
  desktop and your background services are listed but never offered for
  ending. Updates only while you can see it; a sleeping NVIDIA GPU is never
  woken to measure it.
- **Scenarios**: Backend, Frontend, Writing and System administration
  (Super+D → "Scenario"). One step opens the apps where they belong, starts
  a focus profile and sets the desktop mode, after showing you what it will
  do; "Leave the scenario" puts it all back and closes nothing.
- **Workspace layouts**: save which app is on which workspace (Super+D →
  "Save the workspace layout") and bring it back later. Missing apps open
  on their workspace without taking focus; your open windows are never
  closed or moved; anything that could not be restored is listed.
- **Focus profiles**: Deep work, Coding, Reading, Meeting and Presenting
  (Super+D → "focus", or Settings → Notifications). Each one sets Do Not
  Disturb, the desktop mode and the length, and can switch workspace and
  open apps; stopping it puts the mode and workspace back and never closes
  anything. Make your own with *Edit the profiles*.
- **`simos boot`** shows how long each recent boot took, phase by phase,
  and what the boot loader time includes.
- **Icons, pointer and interface font** in Settings → Appearance. A
  pointer you pick is used by Hyprland and the apps alike, also after the
  next login; an icon theme you pick is no longer replaced when you switch
  between light and dark.
- **Themes can be undone**: Settings → Appearance → *Undo* puts the
  previous colours back (the last 5 changes are kept). A theme is now
  checked before it is used: if any recoloured file would be broken,
  nothing changes.
- **The island in the bar no longer wakes up when nothing changes** (it
  checked four things every second; now it waits for them to change). It
  updates the moment a recording, focus session or song starts.
- **Search does more** (Super+D): every action has a category and a
  one-line description you can search ("undo", "record", "internet"), and
  the SSH hosts in your `~/.ssh/config` open in a terminal. Results take
  under a millisecond per keystroke.
- **More health checks** in the Command Center, `simos health` and
  `simos-doctor`: programs that keep crashing (with the crash report one
  click away), critical messages since boot, a graphics card with no
  driver. `simos-doctor` now shows the same findings as the Command Center.
- **Why doesn't the internet work?** The Command Center checks the
  connection step by step (Wi-Fi or cable, address, router, DNS, internet,
  sign-in page), stops at the first broken step and offers the fix: turn
  Wi-Fi on, reconnect, open the hotel/airport sign-in page. It updates when
  the network changes, without polling, and never scans your network.
  Also `simos network`.
- **What changed?** The Command Center lists recent changes (package
  updates, installs and removals with versions, SimulationOS updates,
  failed services), each with how to undo it, e.g. *Undo…* for an update.
  `simos history` shows 30 days; it also says what it cannot see (files
  edited by hand, Flatpak/pip installs).
- **A typo in your settings file no longer breaks anything**: commands use
  the default instead, and the Command Center (and `simos config check`)
  tells you which line has no effect and why. Settings, the commands and the
  desktop now take every setting's default and range from one schema.
- **Fixes that need an administrator ask in a password dialog that says
  what will happen** ("Restart a system service that stopped working"),
  instead of opening a terminal with sudo. The Command Center reports the
  result (done, cancelled, did not work). Behind it is `simos-admin`: a
  short list of allowed actions, each argument checked, nothing passed to a
  shell, every use in the journal ([docs/core.md](docs/core.md#privilege-simos-admin)).
- **Simulation Core** (`simos system`, `simos health`, `--json`): one
  tested place that reads the machine's state, used by the command center
  and next by diagnostics, network radar and system history
  ([docs/core.md](docs/core.md)).
- **Search** (Super+D) — one box for everything, like Spotlight: apps, open
  windows, the actions of Super+A, every row of Settings ("night light"),
  files in your home folder, sums (`= 1200*0.15`, Enter copies the answer),
  emoji (`:heart`) and the web (`?`). The best section comes first, and the
  apps you open most rise to the top. Replaces the wofi app list there.
- **Overview** (Super+Tab, or three fingers up) — every workspace as a live
  miniature, this workspace's windows large: click one to go to it, drag it
  onto a workspace to move it (or onto *New*), x to close, type to search
  every window. Previous window moves to Alt+Tab.
- **The island** — the pill beside the clock shows what is happening now:
  recording (click to stop), a focus session's countdown, a prayer from 15
  minutes before, the song playing (click, scroll). Hidden when nothing is.
- **Focus sessions** (Super+Shift+F, the *Focus* tile, Settings) — Do Not
  Disturb for 25 minutes (or your length), put back as it was afterwards,
  with a chime and a notification at the end. The Focus tile replaces Record
  in the notification center (Super+Shift+R or the island still record).
- **Lock screen** — a greeting, the notifications waiting and the next
  prayer, and play / previous / next under the song.
- **Pictures, PDFs and archives** open on a double-click: imv (arrows go
  through the folder), Zathura and Xarchiver, in the theme's colours, plus
  *Extract here* in Thunar. About 4 MB in all.

### Fixed
- **The doctor no longer warns about crashes that have stopped.** A program
  that crashed three times in three days was a warning for those three days,
  even after an update had fixed it. Now it is a warning only if it crashed
  in the last 24 hours and the copy running now started before the last
  crash; otherwise the doctor says how long it has run without crashing.
- **Going back to "Fresh install" no longer brings the installer back**
  (#91). The first snapshot was taken just before the installer removed its
  own files, so they were in it. They are now removed first.
- **"Encrypt system" now installs, and asks for the passphrase once**
  (#59). The installer offered it, but no encrypted installation had ever
  been tested: it failed at the last step (the final check expected the
  root by UUID, while an encrypted root is named by its unlocked device),
  and the key file that spares the second passphrase prompt was never
  created. Now: one prompt, in GRUB, before the menu. CI installs and boots
  an encrypted system on every run. The passphrase is read with a US
  keyboard layout (see the install guide).
- **"Turn them on" turned prayer times off** in the first-login setup
  (since v2026.12.06): the step looked for its old wording. Every setup
  question now acts on what was chosen, not on the words shown, and typed
  text that matches no answer counts as skipping. If you said yes, turn
  them on in Settings → Prayer times.
- **The boot menu shows its background.** GRUB rejected the theme's
  background image ("jpeg: sampling method not supported": its colours were
  sampled 1x2, which GRUB's decoder does not read) and drew a plain menu
  instead, on every install since the theme was added. Re-encoded as a
  standard 4:2:0 JPEG; the profile check now refuses images GRUB cannot
  decode. Existing systems get it from `apply-to-system.sh`.
- **A 15 MB initramfs instead of 140 MB on machines with an NVIDIA GPU**
  (#39). mkinitcpio's kms hook put nouveau and 101 MiB of its GSP firmware
  in the initramfs although nouveau is blacklisted and never loads; the boot
  loader read all of it on every boot. On such machines the initramfs is now
  built without kms (the integrated GPU's driver loads a moment later, from
  the root filesystem). `apply-to-system.sh` rebuilds the initramfs once.
- `simos-doctor` no longer reports a working network as broken when the
  router drops one DNS answer: the lookup is tried twice before saying so.
- `simos-doctor` no longer tells you to log out to let the NVIDIA GPU power
  off when the desktop already runs on the integrated GPU (logging out did
  not help). Apps opening the NVIDIA GPU at start is a known problem, #76.
  "Powers off when idle" now says whether it is off right now.
- Builds that are not releases carry their commit in the name
  (`simulationos-2026.12.06+g1a2b3c4-x86_64.iso`). Before, a build of `main`
  could have exactly the name of a published release with other contents.
- Booting is 10 seconds faster on desktops, virtual machines and laptops
  whose battery has no charge limit: the charge-limit service no longer
  waits for a battery that is not there, and never holds up the desktop.
- The live medium no longer shows a red "[FAILED] ... sr0 to Loopback Block
  Device" when booted from a DVD or a virtual machine's CD drive (a
  systemd 262 rule meant for another kind of disk image).
- Apps opened from Search (Super+D) no longer inherit its GTK 4 layer
  library and software-rendering setting. Firefox, a GTK 3 app, crashed
  before its first window when opened from there.
- The Command Center costs nothing while it is on another workspace: it
  waits for Hyprland to say its workspace is shown instead of asking every
  2 seconds (40 ms of CPU a minute before, none measurable now).
- `--help` and `-h` work on every `simos-*` command and only print what the
  command does. Before, most commands ignored the flag and ran:
  `simos-wifi --help` opened the Wi-Fi picker, `simos-session --help` began
  starting the session again, and `simos-lock --help` showed hyprlock's
  options instead of its own.

### The ISO
- About 400 MiB smaller (3.0 to 2.6 GB), with nothing taken out of the system: the live
  boot image no longer carries graphics drivers and firmware (212 MiB, stored
  twice), and five unused copies of the JetBrains Mono font are left out.

## [2026.12.06]

A Settings app, a notification center, light mode, and a tidier bar.

### The desktop
- **Settings** — one app for everything (Super+S, the gear in the
  notification center, or *Settings* in the app list): light or dark, themes
  shown as colour swatches, your own accent colours (the rest of the palette
  is derived and kept readable), wallpapers as thumbnails (add your own),
  animation speed, gaps, borders, rounded corners and blur, displays
  (resolution, refresh rate, scale, with a 15-second "keep these settings?"),
  pointer, touchpad and key repeat, notifications, night light schedule and
  warmth, battery and power, sound, prayer times, and every configuration
  file one click away. Changes apply at once; type to search. Everything is
  still a line in `simos.conf` you can edit by hand, and adding a setting is
  one line in `pages.py`.
- `simos-theme custom ACCENT [ACCENT2]` builds a theme from your colours.
- **Notification center** — the bell in the bar (or Super+I) opens one panel
  with every notification you have not dismissed (dismiss one, or *Clear
  all*), Do Not Disturb, quick settings (Wi-Fi, Bluetooth, night light, stay
  awake, power saver, screenshot, record), volume and brightness sliders and
  the music playing. Super+Shift+I dismisses everything. Replaces mako.
- **A tidier bar** — media, brightness and the separate toggles moved into
  the notification center; one place for each function. The focused window
  shows its app icon and title, like the macOS menu bar. CPU, memory and
  temperature open the system monitor. Prayer times left the bar: they are
  in Super+A, and their reminders keep coming.
- **Animations you can tune** — a bit faster by default, and one small file,
  `~/.config/hypr/animations.lua`: a single `SPEED` knob plus each
  animation's duration, curve and style. Super+A → *Animations* has presets
  (snappy, fast, normal, relaxed, off), opens the file in your editor and
  applies it when you close it; mistakes are reported by name.
- **Light mode** — every theme now comes in light and dark: one tile in the
  notification center (or Super+T → Appearance) recolours the bar, panel,
  menus, terminal and lock screen, and switches GTK/Qt apps too.

### Fixed
- **Night light could not be switched** after turning it off once:
  hyprsunset keeps reporting the warm temperature, so the toggle always
  tried to turn it off again.
- **Brightness slider** now follows the brightness keys live.
- **Light mode terminal colours** — deeper colours on white, so coloured
  output stays readable.
- **"You are using 1 deprecated config option"** no longer appears at login:
  the drop-down terminal (Super+`) starts from a `workspace.created`
  handler instead of the deprecated `on_created_empty` rule. The health
  check (`simos-doctor`) and the CI tests now fail on any deprecated option.
- **A clearer boot menu** — four entries (SimulationOS, Advanced options,
  memory test, firmware settings) instead of a fifth, cut-off one and a
  confusing "UEFI OS (EFI BootNext)" entry that started the same menu again;
  room for six (with Windows, say) and a slim scrollbar beyond that; a
  rounded highlight on the chosen entry; the editor (e) in a monospaced font
  on a dark panel. Installed systems and `apply-to-system.sh` now write the
  same boot settings.
- **Notification center service** no longer ends "failed" on a fresh
  install, and the bell no longer leaves a background listener behind at
  every bar reload.

## [2026.12.05]

The first SimulationOS release: the complete desktop, NVIDIA support, and
one name from the boot menu to the desktop.

### The desktop
- **One cosy look everywhere** — bar, menus, notifications, lock screen,
  terminal, shell, login and boot screens share one palette. Super+T switches
  the whole theme at once, or derives one from your wallpaper.
- **New wallpapers** — *cabin* (default) and *singularity*.
- **One menu for everything** — Super+D apps, Super+A settings and actions,
  `= 2^10` maths, `? query` web search, Super+/ every shortcut.
- **Wi-Fi, Bluetooth and notification history** are menus on their bar icons.
- **First-login welcome** — wallpaper, theme, keyboard languages, prayer
  times, battery, games, programming tools, updates; every step skippable and
  repeatable from Super+A.
- **Dev mode** — stop or pause Docker containers to get memory and battery
  back, and bring exactly those back later.
- **Memory guardian** — warns before memory runs out and names the app to
  close; compressed swap in RAM the size of your RAM.
- **Laptops** — battery charge limit (80% by default), charger and low-battery
  notices, power profiles, idle dim/lock/suspend, night light, and each window
  remembers its keyboard layout.
- **Safe updates** — `simos-update` shows Arch news first, guards kernel and
  driver updates, and can undo the last update.
- **Prayer times and Hijri date** in the bar, computed offline (optional).
- **`simos-doctor`** checks the whole system and says how to fix what it finds.

### Apps and shell
- **fish** is the default shell, with starship, zoxide, fzf, atuin, bat, eza,
  ripgrep and fd; a new terminal is ready in about 40 ms.
- Firefox, CopyQ, Docker with Compose, lazygit, lazydocker, GitHub CLI,
  base-devel. Go, Node.js, Bun, Python (uv) and Kubernetes tools are one step
  away in the welcome.

### Hardware
- **NVIDIA** — the open driver is included. On hybrid laptops the desktop runs
  on the integrated GPU and the NVIDIA GPU powers off until a game asks for it.
  Older GeForce cards get nouveau automatically; machines without NVIDIA do
  not keep the driver after installation.
- Intel video acceleration (`intel-media-driver`).

### System
- **SimulationOS everywhere** — the boot menus (BIOS, UEFI and the installed
  system's GRUB theme), installer and system identity carry one name.
- **Faster** — zstd-compressed live image, no watchdog timers, shell
  integrations cached.
- Fixed: the build failed because `p7zip` left the Arch repositories
  (replaced by `7zip`).

### Installation
- **Dual boot:** the boot menu lists Windows and other installed systems
  (os-prober).
- A step-by-step [install guide](docs/install.md) and a [user guide](docs/using.md).

### For contributors
- Contribution guide, issue forms (bug, feature, hardware report), pull
  request template, code of conduct, security policy.
- Release pipeline: every tagged release is built, boot-tested and
  install-tested before it is published, with checksums for every file, an
  SBOM (SPDX 2.3), signed build provenance and SBOM attestations, and
  per-platform download instructions.
- Reproducible builds: the version and timestamps come from
  `SOURCE_DATE_EPOCH` (the tag's date for a release).
- The full pipeline runs every week on `main` and opens an issue on failure.
- `scripts/apply-to-system.sh` updates an installed machine from a checkout.

[Unreleased]: https://github.com/HaiderBassem/SimulationOS/compare/v2026.12.06...HEAD
[2026.12.06]: https://github.com/HaiderBassem/SimulationOS/compare/v2026.12.05...v2026.12.06
[2026.12.05]: https://github.com/HaiderBassem/SimulationOS/releases/tag/v2026.12.05
