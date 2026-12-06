"""Every page of SimulationOS Settings, in order.

To add a setting, add one row to a group. For a simos.conf value:

    Switch("Dim inactive windows", "Focus on the window you use",
           **desktop_bool("DIM_INACTIVE")),

(desktop_* also re-applies Hyprland at once; conf_* just saves; give get=/set=
for anything else.) A new KEY needs its line in the schema
(/usr/lib/simulationos/simos/config.py: type, default, range - Settings takes
them from there) and in /etc/xdg/simulationos/simos.conf; a desktop KEY also
in SimOS.OPTIONS in hyprland.lua. The validator checks they agree.
"""
import os
import sys

import widgets
from backend import (current_mode, conf_set, edit_file, output, run, spawn,
                     sunset_set, sunset_times, swaync_get, swaync_set, wifi_country_get,
                     wifi_country_options, wifi_country_set, CONFIG, USER_CONF)
from items import (Button, Choice, Custom, Group, Info, Page, Spin, Switch,
                   conf_bool, conf_num, conf_str, desktop_bool, desktop_num, limits, value)


def _has_battery():
    return any(n.startswith("BAT") for n in os.listdir("/sys/class/power_supply")) \
        if os.path.isdir("/sys/class/power_supply") else False


def _has_charge_limit():
    import glob
    return bool(glob.glob("/sys/class/power_supply/BAT*/charge_control_end_threshold"))


def _anim_speed():
    return output("simos-anim", "status", default="speed 1.4").split()[1]


def _nightlight_on():
    return '"class":"on"' in output("simos-nightlight", "status")


def _dnd():
    return output("swaync-client", "-D") == "true"


def _release():
    vals = {}
    try:
        with open("/etc/simulationos-release") as f:
            for line in f:
                k, _, v = line.strip().partition("=")
                vals[k] = v.strip('"')
    except OSError:
        pass
    return vals.get("DISTRIB_DESCRIPTION") or vals.get("DISTRIB_RELEASE") or "SimulationOS"


def _memory():
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return f"{int(line.split()[1]) / 1048576:.1f} GB"
    except OSError:
        pass
    return "?"


def _cpu():
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return "?"


def _gpus():
    # The DRM drivers in use; lspci would wake a sleeping NVIDIA GPU.
    import glob
    names = []
    for d in sorted(glob.glob("/sys/class/drm/card[0-9]")):
        try:
            names.append(os.path.basename(os.readlink(d + "/device/driver")))
        except OSError:
            pass
    return ", ".join(dict.fromkeys(names)) or "?"


def _hyprland():
    import json
    try:
        return "Hyprland " + json.loads(output("hyprctl", "version", "-j", default="{}")).get("version", "?")
    except ValueError:
        return "Hyprland"



def _focus_profiles():
    """A Start button per focus profile (simos-focus profile NAME)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    try:
        from simos import focus  # noqa: PLC0415
        profiles = focus.load()[0].values()
    except Exception:  # noqa: BLE001 - Settings must open even if the file is broken
        return []
    return [Button(p.name, p.about or f"{p.minutes} minutes", label="Start", keywords="focus profile " + p.id,
                   action=lambda i=p.id: run("simos-focus", "profile", i)) for p in profiles]


def edit_focus_profiles():
    """Copy the shipped profiles to the user's folder once, then open it."""
    import shutil  # noqa: PLC0415
    user = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                        "simulationos", "focus-profiles.conf")
    if not os.path.exists(user):
        os.makedirs(os.path.dirname(user), exist_ok=True)
        try:
            shutil.copy("/etc/xdg/simulationos/focus-profiles.conf", user)
        except OSError:
            pass
    edit_file(user)

PAGES = [
    Page("appearance", "Appearance", "preferences-desktop-appearance-symbolic", [
        Group("Style", [
            Custom("Light or dark", "Every theme comes in both", keywords="dark mode light mode",
                   build=widgets.appearance_switch),
            Switch("Match the wallpaper", "A new theme from every wallpaper you choose",
                   **conf_bool("THEME_FOLLOW_WALLPAPER",
                               after=lambda: run("simos-theme", "auto",
                                                 "on" if value("THEME_FOLLOW_WALLPAPER") else "off"))),
        ]),
        Group("Theme", [
            Custom("Theme", "Colours for the bar, menus, notifications, terminal and borders",
                   keywords="colour color palette accent", build=widgets.theme_gallery),
        ], description="Colours for the bar, menus, notifications, terminal and window borders"),
        Group("Custom", [
            Custom("Your own colours", "Pick an accent; the rest is derived and kept readable",
                   keywords="custom accent colour color picker", build=widgets.custom_colours),
        ]),
        Group("Wallpaper", [
            Custom("Wallpaper", "Add your own: drop images in ~/Pictures/Wallpapers",
                   keywords="background picture image", build=widgets.wallpaper_grid),
        ]),
        Group("Icons, pointer and text", [
            Custom("Icons", "The icon theme of apps and menus", keywords="icon theme papirus adwaita",
                   build=widgets.icon_theme_row),
            Custom("Pointer", "The mouse pointer's look", keywords="cursor mouse pointer theme",
                   build=widgets.cursor_row),
            Custom("Interface text", "The font of apps' menus, buttons and labels",
                   keywords="font typeface text size", build=widgets.font_row),
        ]),
        Group("Animations", [
            Choice("Speed", "How fast windows and workspaces move", keywords="animation fast slow",
                   get=_anim_speed, set=lambda v: run("simos-anim", "speed", v),
                   options=[("2.2", "Snappy"), ("1.4", "Fast"), ("1", "Normal"),
                            ("0.7", "Relaxed"), ("0", "Off")]),
            Button("Every animation, curve and style", "~/.config/hypr/animations.lua",
                   label="Edit", keywords="bezier curve", action=lambda: run("simos-anim", "edit")),
        ]),
    ]),

    Page("desktop", "Desktop", "preferences-desktop-symbolic", [
        Group("Windows", [
            Spin("Space between windows", "Pixels", keywords="gaps", **desktop_num("GAPS_IN")),
            Spin("Space around the screen edge", "Pixels", keywords="gaps outer",
                 **desktop_num("GAPS_OUT")),
            Spin("Border width", "Pixels around the active window", **desktop_num("BORDER_SIZE")),
            Spin("Rounded corners", "Radius in pixels; 0 = square", keywords="rounding radius",
                 **desktop_num("ROUNDING")),
            Switch("Blur behind translucent windows", "Frosted glass; off saves battery",
                   **desktop_bool("BLUR")),
            Switch("Dim inactive windows", "The window you use stands out", **desktop_bool("DIM_INACTIVE")),
        ]),
        Group("Desktop mode", [
            Choice("Mode", "Focus hides distractions, Game is fastest, Glass is see-through (Super+M)",
                   keywords="focus game glass cosy",
                   get=current_mode, set=lambda v: run("simos-mode", v),
                   options=[("cosy", "Cosy"), ("focus", "Focus"), ("game", "Game"), ("glass", "Glass")]),
            Switch("Remember the mode", "Back to the same mode after you log in",
                   **conf_bool("REMEMBER_MODE")),
        ]),
    ]),

    Page("displays", "Displays", "video-display-symbolic", [
        Group("Displays", [
            Custom("Displays", "Resolution, refresh rate and scale of each screen",
                   keywords="monitor screen resolution refresh hz scale hidpi projector",
                   build=widgets.displays),
        ], description="Saved in ~/.config/hypr/monitors.lua"),
    ]),

    Page("input", "Mouse & keyboard", "input-mouse-symbolic", [
        Group("Mouse and touchpad", [
            Spin("Pointer speed", "-1 slow … 1 fast", keywords="mouse sensitivity acceleration",
                 **desktop_num("POINTER_SPEED"), step=0.1, digits=1),
            Switch("Focus follows the mouse", "Off: click a window to focus it",
                   **desktop_bool("FOCUS_FOLLOWS_MOUSE")),
            Switch("Natural scrolling", "Content moves with your fingers", keywords="touchpad scroll direction",
                   **desktop_bool("NATURAL_SCROLL")),
            Switch("Tap to click", "Tap the touchpad instead of pressing it", keywords="touchpad",
                   **desktop_bool("TAP_TO_CLICK")),
        ]),
        Group("Keyboard", [
            Spin("Repeat rate", "Characters per second while a key is held",
                 **desktop_num("REPEAT_RATE")),
            Spin("Repeat delay", "Milliseconds before a held key repeats",
                 **desktop_num("REPEAT_DELAY"), step=50),
            Switch("Each window keeps its own language", "English in the terminal, Arabic in the chat…",
                   keywords="layout arabic per window", **conf_bool("LAYOUT_PER_WINDOW")),
            Button("Keyboard languages", "Add or remove layouts (Super+Space switches)",
                   label="Change…", keywords="layout arabic english",
                   action=lambda: spawn("simos-welcome", "setup")),
            Button("Keyboard shortcuts", "Every shortcut, searchable (Super+/)", label="Show",
                   keywords="keys bindings hotkeys", action=lambda: spawn("simos-keys")),
        ]),
    ]),

    Page("notifications", "Notifications", "preferences-system-notifications-symbolic", [
        Group("Notifications", [
            Switch("Do Not Disturb", "Only critical popups; the rest wait in the panel",
                   keywords="dnd silence", get=_dnd,
                   set=lambda v: run("simos-notifications", "dnd", "on" if v else "off")),
            Spin("Show popups for", "Seconds (important ones stay until dismissed)",
                 keywords="timeout duration", get=lambda: swaync_get("timeout", 6),
                 set=lambda v: swaync_set("timeout", int(v)), low=2, high=30),
            Button("Notification center", "Every notification, quick settings (Super+I)",
                   label="Open", action=lambda: spawn("simos-notifications")),
        ]),
        Group("Focus timer", [
            Spin("Session length", "Minutes of Do Not Disturb, with a countdown in the bar",
                 keywords="pomodoro timer concentrate", **conf_num("FOCUS_MINUTES"), step=5),
            Button("Focus now", "Also Super+Shift+F, or the Focus tile", label="Start",
                   keywords="pomodoro timer", action=lambda: run("simos-focus", "start")),
        ]),
        Group("Focus profiles", _focus_profiles() + [
            Button("Edit the profiles", "Your own copy in ~/.config/simulationos/focus-profiles.conf",
                   label="Edit", keywords="focus profile customise",
                   action=lambda: edit_focus_profiles()),
        ]),
    ]),

    Page("nightlight", "Night light", "night-light-symbolic", [
        Group("Night light", [
            Switch("Night light now", "Warmer colours, easier on the eyes (Super+N)",
                   keywords="blue light warm", get=_nightlight_on,
                   set=lambda v: run("simos-nightlight", "on" if v else "off")),
            Spin("Warmth", "Kelvin: lower is warmer", keywords="temperature",
                 get=lambda: value("NIGHT_TEMP"),
                 set=lambda v: (conf_set("NIGHT_TEMP", int(v)), sunset_set(temperature=int(v))),
                 **limits("NIGHT_TEMP"), step=100),
            Choice("Turns on at", "Every evening", keywords="schedule",
                   get=lambda: sunset_times()[1], set=lambda v: sunset_set(night=v),
                   options=[(f"{h}:{m:02d}", f"{h}:{m:02d}") for h in range(16, 24) for m in (0, 30)]),
            Choice("Turns off at", "Every morning", keywords="schedule",
                   get=lambda: sunset_times()[0], set=lambda v: sunset_set(day=v),
                   options=[(f"{h}:{m:02d}", f"{h}:{m:02d}") for h in range(4, 12) for m in (0, 30)]),
        ]),
    ]),

    Page("power", "Power & battery", "battery-symbolic", [
        Group("Battery", [
            Spin("Charge limit", "Stop charging at this %; 80 keeps the battery healthy for years",
                 keywords="battery health", visible=_has_charge_limit,
                 get=lambda: value("CHARGE_LIMIT"),
                 set=lambda v: run("simos-battery", "limit", str(int(v))), **limits("CHARGE_LIMIT"), step=5),
            Spin("Low battery warning", "%", **conf_num("BATTERY_LOW"), visible=_has_battery),
            Spin("Critical warning", "%", **conf_num("BATTERY_CRITICAL"), visible=_has_battery),
            Switch("Power saver on battery", "Balanced when plugged in", keywords="power profile",
                   **conf_bool("AUTO_POWER_PROFILE"), visible=_has_battery),
        ]),
        Group("When idle", [
            Spin("Dim the screen to", "% before it locks", keywords="idle brightness",
                 **conf_num("IDLE_DIM_TO"), step=5),
            Switch("Sleep when plugged in too", "Off: only on battery", keywords="suspend",
                   **conf_bool("IDLE_SUSPEND_ON_AC")),
            Switch("Pause music when locking", **conf_bool("PAUSE_MEDIA_ON_LOCK")),
        ]),
        Group("Memory", [
            Spin("Warn when memory is this low", "% left; 0 = never", keywords="ram",
                 **conf_num("MEMORY_WARN")),
        ]),
    ]),

    Page("sound", "Sound", "audio-volume-high-symbolic", [
        Group("Sound", [
            Choice("Maximum volume", "Above 100% can distort", keywords="loud boost",
                   **conf_str("VOLUME_LIMIT"), options=[("1.0", "100%"), ("1.5", "150%")]),
            Spin("Volume key step", "% per press", **conf_num("OSD_STEP")),
            Switch("Record sound with the screen", "Screen recordings include audio",
                   **conf_bool("RECORD_AUDIO")),
            Button("Devices and apps", "Outputs, inputs, per-app volume", label="Open mixer",
                   keywords="speaker headphones microphone", action=lambda: spawn("pavucontrol")),
        ]),
    ]),

    Page("prayer", "Prayer times", "x-office-calendar-symbolic", [
        Group("Prayer times", [
            Choice("Prayer times", "Reminders, and today's times in Super+A",
                   keywords="salah adhan hijri", **conf_str("PRAYER_TIMES"),
                   options=[("auto", "Automatic (by time zone)"), ("1", "On"), ("0", "Off")]),
            Choice("Calculation method", **conf_str("PRAYER_METHOD"),
                   options=[("auto", "Automatic (by country)")] + [(m, m) for m in
                            ("MWL", "ISNA", "Egypt", "Makkah", "Karachi", "Tehran", "Jafari",
                             "Kuwait", "Qatar", "Dubai", "Turkey", "Singapore")]),
            Choice("Asr", **conf_str("PRAYER_ASR"),
                   options=[("auto", "Automatic"), ("shafi", "Shafi'i, Maliki, Hanbali"), ("hanafi", "Hanafi")]),
            Spin("Remind me before", "Minutes; 0 = only at the time", **conf_num("PRAYER_REMIND")),
            Switch("Notifications", **conf_bool("PRAYER_NOTIFY")),
            Button("Today's times", label="Show", action=lambda: spawn("simos-prayer", "show")),
        ]),
    ]),

    Page("advanced", "Advanced", "applications-engineering-symbolic", [
        Group("Your files", [
            Button(t, p.replace(os.path.expanduser("~"), "~"), label="Edit", keywords="config file",
                   action=lambda p=p: edit_file(p))
            for t, p in [
                ("All SimulationOS settings", USER_CONF),
                ("Hyprland: your own settings, wins over all", os.path.join(CONFIG, "hypr", "user.lua")),
                ("Animations", os.path.join(CONFIG, "hypr", "animations.lua")),
                ("Displays", os.path.join(CONFIG, "hypr", "monitors.lua")),
                ("Bar: modules", os.path.join(CONFIG, "waybar", "config.jsonc")),
                ("Bar: look", os.path.join(CONFIG, "waybar", "style.css")),
                ("Notification center", os.path.join(CONFIG, "swaync", "config.json")),
                ("Terminal", os.path.join(CONFIG, "kitty", "kitty.conf")),
                ("Shell (fish)", os.path.join(CONFIG, "fish", "config.fish")),
            ]
        ], description="Defaults with comments: /etc/xdg/simulationos/simos.conf. "
                       "Updates never overwrite these files."),
        Group("Wi-Fi", [
            Choice("Country", "Which country's rules Wi-Fi follows: its channels and power. "
                              "Set from your time zone when SimulationOS was installed",
                   keywords="wifi wireless regulatory region domain 5 GHz channels regdom",
                   get=wifi_country_get, set=wifi_country_set, options=wifi_country_options),
        ]),
        Group("System", [
            Button("Health check", "Finds problems and says how to fix them", label="Run",
                   keywords="doctor diagnose",
                   action=lambda: spawn("kitty", "--class", "simos-doctor", "--title", "SimulationOS doctor",
                                        "-e", "bash", "-c", 'simos-doctor; echo; read -rsn1 -p "Press any key to close"')),
            Button("Printers", "Printers on your network and over USB appear by themselves; "
                               "add others, see and cancel print jobs here", label="Open",
                   keywords="print printer cups scanner queue", action=lambda: spawn("system-config-printer")),
            Button("Updates", "Safe update with Arch news and undo", label="Update",
                   keywords="upgrade pacman", action=lambda: spawn("simos-update")),
            Button("Welcome & setup", "The first-login setup, again", label="Start",
                   action=lambda: spawn("simos-welcome", "setup")),
        ]),
    ]),

    Page("about", "About", "help-about-symbolic", [
        Group("This computer", [
            Info("System", value=_release),
            Info("Kernel", value=lambda: os.uname().release),
            Info("Processor", value=_cpu),
            Info("Memory", value=_memory),
            Info("Graphics drivers", value=_gpus),
            Info("Desktop", value=_hyprland),
        ]),
        Group("Help", [
            Button("User guide", "Everyday tasks, shortcuts, troubleshooting", label="Open",
                   action=lambda: spawn("xdg-open", "https://github.com/HaiderBassem/SimulationOS/blob/main/docs/using.md")),
            Button("Report a problem", label="Open", keywords="bug issue",
                   action=lambda: spawn("xdg-open", "https://github.com/HaiderBassem/SimulationOS/issues/new/choose")),
        ]),
    ]),
]
