# Using SimulationOS

Everything here is also on the desktop: **Super+/** shows every shortcut
(searchable), and **Super+A** is the menu for settings and actions. *Super* is
the Windows key.

- [The shortcuts to learn first](#the-shortcuts-to-learn-first)
- [The top bar](#the-top-bar)
- [Everyday tasks](#everyday-tasks)
- [Installing apps](#installing-apps)
- [Updates](#updates)
- [Graphics, NVIDIA and games](#graphics-nvidia-and-games)
- [Programming](#programming)
- [Laptops](#laptops)
- [Making it yours](#making-it-yours)
- [All shortcuts](#all-shortcuts)
- [When something is wrong](#when-something-is-wrong)

## The shortcuts to learn first

| Keys | Does |
|---|---|
| **Super+Return** | Terminal |
| **Super+D** | Search: apps, actions, settings, files, open windows, SSH hosts; `= 2*21` calculates, `:smile` finds emoji |
| **Super+Tab** | Overview: every workspace and window (or swipe up with three fingers) |
| **Super+S** | Settings: theme, colours, wallpaper, displays, keyboard, power… |
| **Super+A** | Menu: quick actions; type `= 2*21` to calculate, `? query` to search the web |
| **Super+Q** | Close the window |
| **Super+1 … 9** | Go to workspace 1 … 9 (Super+Shift+1 … 9 moves the window there) |
| **Super+Arrows** | Move between windows |
| **Super+V** | Float / tile the window |
| **Super+C** | Clipboard history |
| **Super+L** | Lock the screen |
| **Super+/** | Every shortcut |

Windows are **tiled**: each new window takes a share of the screen. Drag with
Super+left mouse to move a window, Super+right mouse to resize it.

## The top bar

**Left:** the desktop mode, the workspaces, and the focused window's app
icon and title (a browser shows the current tab). **Centre:** the island and
the clock (hover for the calendar). Prayer times and the Hijri date, if you
turned them on, are in Super+A → *Prayer times*, with a reminder before each
prayer.
**Right:** system load, then night light (only while it is on), sound,
Bluetooth, network and battery, then the bell. **Click** an icon for its main
action, **right-click** for the second one. Some icons only appear when they
have something to say.

| Icon | Click | Right-click |
|---|---|---|
| CPU, memory, temperature | command center | every process (btop) |
| Volume | mute (scroll: volume) | sound settings |
| Bluetooth | devices | Bluetooth manager |
| Network | Wi-Fi networks | connection settings |
| Battery | | charge to 100% once (for a trip) |
| Bell | the notification center | Do Not Disturb on / off |
| Updates (when there are some) | update now | undo the last update |
| NVIDIA (while the GPU is awake) | run an app on NVIDIA | |
| Containers (while dev mode holds some) | bring them back | dev mode menu |

### The island

The pill beside the clock shows what is happening now, and hides when nothing
is. Only the most important one shows:

| Shows | Click | Right-click | Scroll |
|---|---|---|---|
| **● 01:23** while recording the screen | stop and save | | |
| **Focus 18:42** during a focus session | stop | 5 more minutes | |
| **Asr in 8 min** from 15 minutes before a prayer (if prayer times are on) | today's times | | |
| **The song playing** | pause | next track | next / previous |

### The notification center

The bell (or **Super+I**) opens one panel for everything you would otherwise
hunt for, like the quick settings of GNOME, macOS or Windows:

- **Quick settings:** Wi-Fi, Bluetooth, light mode, night light, stay awake,
  power saver, screenshot, a focus session and Settings.
- **Volume** (also per app) and **brightness** sliders, and the music that is
  playing.
- **Notifications:** every notification stays here until you dismiss it.
  Click one to open it, its **×** to dismiss it, **Clear all** to dismiss
  everything (or **Super+Shift+I** without opening the panel).
- **Do Not Disturb:** popups stop, except critical ones (such as a low
  battery); notifications still collect in the panel.

The bell shows how many notifications are waiting, and turns red while Do Not
Disturb is on.

## Everyday tasks

| To | Do |
|---|---|
| Connect to Wi-Fi | network icon, or **Super+Shift+N** |
| Use every Wi-Fi channel your country allows | Settings → Advanced → Wi-Fi → *Country*. The installer sets it from your time zone; a country wireless-regdb does not list (Iraq, for one) stays on the world rules |
| Pair headphones | Bluetooth icon, or **Super+B** |
| Print | Ctrl+P in the app. Printers on your network and USB printers appear by themselves (no drivers to install); Settings → Advanced → *Printers* to add others or cancel a job. To stop the computer answering `name.local` on the network: `sudo systemctl disable --now avahi-daemon` (network printers are then added by address) |
| Take a screenshot | **Print** (screen), **Shift+Print** (area), **Super+Print** (window). Saved in ~/Pictures/Screenshots and copied. |
| Draw on a screenshot | **Super+Shift+S** |
| Copy text from an image or video | **Super+Shift+T**, then select the text on screen (OCR) |
| Record the screen | **Super+Shift+R** to start and stop. Saved in ~/Videos/Recordings. |
| Change the wallpaper | **Super+W** (next), **Super+Shift+W** (choose) |
| Change the colours | **Super+T**; "Match the wallpaper" derives a theme from it |
| Light or dark | *Light mode* in the notification center, or Super+T → *Appearance*; every theme has both |
| Work without interruptions for a while | **Super+Shift+F**: Do Not Disturb for 25 minutes (Settings → Notifications to change it), a countdown in the island, a chime at the end |
| Start a focus profile (deep work, coding, reading, meeting, presenting) | Super+D → "focus", or Settings → Notifications → *Focus profiles*; `simos-focus profile deep-work`. Each sets Do Not Disturb, the desktop mode, the length, and optionally a workspace and apps to open; stopping puts the mode and workspace back and closes nothing. Your own: *Edit the profiles* (`~/.config/simulationos/focus-profiles.conf`) |
| Find anything | **Super+D** and type: an app, a setting ("night light"), an action ("undo", "record"), a file, an open window, `= 1200*0.15`... |
| Open an SSH connection | **Super+D** → the host's name (or "ssh" for all): the hosts in `~/.ssh/config` open in kitty |
| See every window | **Super+Tab**: click one to go to it, drag it onto another workspace to move it, type to search |
| Open pictures, PDFs, videos, music, text, archives | double-click them: pictures open in imv (arrows: next / previous), PDFs in Zathura, videos and music in mpv (space: pause, arrows: seek, f: full screen), text in Mousepad, archives in Ark; Dolphin's right click → *Extract* too. Another app: right click → *Open With* |
| Copy photos from a phone or camera | plug it in over USB and allow file access on the phone: it appears in Dolphin's side bar |
| Focus without distractions | **Super+M** → *focus* (no notifications, other windows dimmed); *game* (no effects, full performance); *glass* (translucent); *cosy* (normal) |
| Night light | **Super+N**, or the notification center |
| Shut down, restart, log out | **Super+X** |
| Find out why the internet does not work | Super+D → "internet", or Ctrl+Shift+Esc → *Connection*: each step (Wi-Fi, address, router, DNS, internet, sign-in page) with the first broken one and its fix; in a terminal: `simos network` |
| Set up for a kind of work (Backend, Frontend, Writing, System administration) | Super+D → "Scenario": it shows what it will start and change, then applies it if you choose *Apply*; missing apps are listed with the command to install them. Super+D → "Leave the scenario" puts the focus session and the mode back and closes nothing. Your own: `~/.config/simulationos/scenarios.conf`; in a terminal: `simos scenario` |
| Keep an arrangement of apps and workspaces | Super+D → "Save the workspace layout" (give it a name); later Super+D → "Restore a workspace layout". Apps that are missing are started on their workspace without taking focus; windows you already have open are never closed or moved. In a terminal: `simos workspaces save NAME`, `simos workspaces restore NAME --dry-run` to see first |
| Change the icons, the mouse pointer or the interface font | Settings → Appearance → *Icons, pointer and text* (apps and the desktop change at once; Papirus keeps following light and dark) |
| Dolphin's colours | they follow the theme and light/dark by themselves (`simos-theme kde` writes them again if an app changed them) |
| Go back to the previous theme | Settings → Appearance → *Undo*, or Super+D → "undo theme"; in a terminal: `simos-theme undo` (the last 5 changes are kept) |
| See what changed (an update, a SimulationOS change, a failed service), and undo an update | Super+D → "What changed", or Ctrl+Shift+Esc → *Recent changes*; in a terminal: `simos history` |
| See why the computer is slow, close a frozen app | **Ctrl+Shift+Esc**: the command center. A verdict first ("Everything is running smoothly", or what needs attention with the evidence and a fix), then processor, memory, storage, battery, graphics and network, then the apps using them most, each with **End** (it asks first) |
| Files | **Super+E** |
| Web browser (your default; Firefox to start with) | **Super+Shift+B**, or the keyboard's browser key |
| A terminal that drops down | **Super+`** |

## Installing apps

SimulationOS is Arch Linux underneath, so the full Arch repositories are
available:

```bash
pacman -Ss telegram          # search
sudo pacman -S telegram-desktop
sudo pacman -Rns telegram-desktop   # remove, with what it pulled in
```

Apps appear in **Super+D** straight away. The
[Arch package search](https://archlinux.org/packages/) lists everything.

Included: Firefox, kitty (terminal), Dolphin (files), CopyQ (clipboard), btop
(system monitor), Neovim, yazi, fastfetch, Docker with Compose, lazygit,
lazydocker, GitHub CLI.

## Updates

The bar shows an icon when updates are waiting; click it (or run
`simos-update`). It:

- shows Arch news first when an update needs a manual step;
- refuses to update the kernel without its NVIDIA driver (which would leave you
  without graphics after the restart);
- on a Btrfs install, names the snapshot taken just before the packages
  changed, so going back is one command (`simos snapshots restore N`);
- then checks the firmware (BIOS/UEFI, SSD, dock, ... published on the
  [LVFS](https://fwupd.org) by their makers) and installs an update only after
  you say yes. Nothing about your machine is sent, and nothing is shared on
  your network;
- tells you when a restart is needed.

Something broke after an update? `simos-update undo` puts the previous package
versions back.

## Going back in time: system snapshots

Installed on Btrfs (the installer's default), SimulationOS keeps snapshots of
the system: before and after every update or package change, plus a first one
of the fresh install, and any you take yourself.

| You want to | Do |
|---|---|
| See what you can go back to | `simos snapshots` |
| Take one before trying something | `simos snapshots create "before the new kernel"` (kept until you delete it) |
| Go back, the system still starts | `simos snapshots restore N`: it says what will happen; add `--yes` and restart |
| Go back, the system no longer starts | in the boot menu, *SimulationOS snapshots* → pick one. It starts with a layer in RAM over the snapshot, so you can look around; anything you change there is gone at the next restart. To keep it: `simos snapshots restore N --yes` |

What going back changes: the programs, their settings in `/etc`, and the kernel
in `/boot`. What it never touches: your files in `/home`, the logs, the package
cache. The system as it was is kept (`@replaced-DATE` on the disk), nothing is
deleted.

**Snapshots are not a backup.** They live on the same disk: if the disk dies,
they go with it. Your own files need a copy on another disk.

Old update snapshots are removed by themselves (the last 20, about 10 updates;
fewer when the disk gets full). Yours and the first one are kept.

On an ext4 install there are no snapshots (`simos snapshots` says so);
`simos-update undo` is the way back there. An existing install is never
converted.

## Graphics, NVIDIA and games

- **Laptops with Intel/AMD + NVIDIA:** the desktop runs on the integrated GPU
  and the NVIDIA GPU stays powered off, which saves a lot of battery. Run an app on
  NVIDIA with **Super+Shift+D**, or `simos-gpu run <app>`. `simos-gpu` shows
  the GPU's state.
- **The NVIDIA driver** (open kernel modules) is installed for GTX 16 / RTX 20
  and newer. Older GeForce cards use the open-source `nouveau` driver
  automatically.
- **Games:** the *Games* step of Super+A → *Welcome & setup* installs Steam, GameMode
  and MangoHud. In Steam, set a game's launch options to
  `simos-gpu run %command%` to run it on NVIDIA. **Super+M → game** turns off
  every effect for the most frames per second.

## Programming

Git, Docker with Compose, lazygit, lazydocker, GitHub CLI, base-devel, direnv
and just are included. The *Programming* step of Super+A → *Welcome & setup* adds Go
(with gopls, delve, golangci-lint), Node.js (npm, pnpm, Bun), Python (uv),
kubectl, k9s, and [mise](https://mise.jdx.dev) for per-project versions
(`mise use go@1.24 node@22`).

**Dev mode** (`simos-dev`, or Super+A → *Dev mode*): Docker containers left
running cost memory and battery. Dev mode stops or pauses them, grouped by
project, and later starts exactly those again.

The shell is [fish](https://fishshell.com): suggestions as you type (→ to
accept), `z <folder>` jumps to folders you visit often, **Ctrl+R** searches
your history, **Ctrl+T** finds files. Prefer bash? `chsh -s /bin/bash`.

## Laptops

- **Battery charge limit:** charging stops at 80% by default, which keeps the
  battery healthy for years. Change it in Super+A → *Welcome & setup*
  (the *Battery* step) or with `simos-battery limit on|off`; right-click the
  battery icon to charge to 100% just once.
- The power profile follows the charger: *balanced* when plugged in,
  *power-saver* on battery (game mode uses *performance*). You get a notice at
  20% and 10%.
- After a few minutes idle, the screen dims, then locks, then the laptop sleeps
  (on battery only).
- **Super+Space** switches keyboard language. Each window remembers its own.

## Making it yours

**Settings** (Super+S, the gear in the notification center, or *Settings* in
the app list) is the easy way. Everything applies the moment you change it:

| Page | What you can change |
|---|---|
| Appearance | light or dark; a theme (or your own accent colours, kept readable automatically; or one from the wallpaper); the wallpaper (add your own); animation speed |
| Desktop | gaps, border, rounded corners, blur, dimming; the desktop mode |
| Displays | resolution, refresh rate and scale of each screen; kept only if you confirm within 15 seconds |
| Mouse & keyboard | pointer speed, focus follows mouse, natural scrolling, tap to click, key repeat, keyboard languages |
| Notifications | Do Not Disturb, how long popups stay |
| Night light | on now, warmth, when it turns on and off |
| Power & battery | charge limit, battery warnings, power saver on battery, idle dimming and sleep, memory warning |
| Sound | maximum volume, volume step, recording sound, the mixer |
| Prayer times | on/off, calculation method, Asr, reminder |
| Advanced | open any of your configuration files; health check, updates, setup again |

Type anywhere in Settings to search (for example *dark*, *gaps*, *battery*).
`simos-settings PAGE` opens a page directly (`simos-settings displays`).

Every choice is a line in a file you own, so you can also edit by hand:

| File | For |
|---|---|
| `~/.config/hypr/animations.lua` | animation speed (one `SPEED` number), and each animation's duration, curve and style. `simos-anim` (Super+A → *Animations*) sets the speed from a menu, opens the file and applies it when you close it, or resets it. Never overwritten by updates. |
| `~/.config/hypr/user.lua` | your Hyprland settings: keys, monitors, touchpad, window rules. Loaded last, so it always wins, and SimulationOS updates never touch it. |
| `~/.config/simulationos/simos.conf` | what Settings saves: desktop look and input, charge limit, low-battery levels, night light, prayer times, idle times. The defaults, with comments, are in `/etc/xdg/simulationos/simos.conf`. |
| `~/.config/hypr/monitors.lua` | displays, written by Settings → Displays; edit freely |
| `~/.config/fish/config.fish` | your shell |

Example `user.lua`:

```lua
-- Two monitors, the external one on the left.
hl.monitor({ output = "HDMI-A-1", mode = "1920x1080@144", position = "0x0" })
hl.monitor({ output = "eDP-1", mode = "preferred", position = "1920x0" })
-- Faster pointer, and traditional (non-natural) touchpad scrolling.
hl.config({ input = { sensitivity = 0.3, touchpad = { natural_scroll = false } } })
```

**Super+R** reloads the configuration.

## All shortcuts

Press **Super+/** on the desktop for the complete, searchable list, generated
from the configuration itself, so it is always correct.

| Windows | |
|---|---|
| Super+Q | close |
| Super+F | fullscreen |
| Super+V | float / tile |
| Super+J | flip the split direction |
| Super+O | pin a floating window on every workspace |
| Super+Tab | overview: every workspace and window |
| Alt+Tab | previous window |
| Super+Shift+Arrows | move the window |

| Desktop | |
|---|---|
| Super+S | Settings |
| Super+M | desktop mode (cosy / focus / game / glass) |
| Super+T | theme |
| Super+W / Super+Shift+W | next / choose wallpaper |
| Super+N | night light |
| Super+Shift+F | focus session start / stop |
| Super+I | notification center |
| Super+Shift+I | dismiss every notification |
| Super+R | reload configuration |
| Super+Shift+E | log out immediately |

| Capture | |
|---|---|
| Print / Shift+Print / Super+Print | screenshot: screen / area / window |
| Super+Shift+S | screenshot an area and draw on it |
| Super+Shift+T | copy text from the screen |
| Super+Shift+P | pick a colour from the screen |
| Super+Shift+R | start / stop recording |

Run any `simos-*` command with `--help` (or `-h`) to see what it does and
which arguments it accepts. Asking for help never does anything else: for
example, `simos-screenshot --help` lists the capture modes without taking a
screenshot.

## When something is wrong

Run **`simos-doctor`** in a terminal. It checks the desktop's configuration,
services, sound and Bluetooth, graphics, power, storage, updates and keyboard
languages, and for each problem says how to fix it.

Still stuck? [Ask in Discussions](https://github.com/HaiderBassem/SimulationOS/discussions),
or [open a bug report](https://github.com/HaiderBassem/SimulationOS/issues/new?template=bug_report.yml)
with the output of `simos-doctor`.
