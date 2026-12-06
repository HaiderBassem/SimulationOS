-- ┌──────────────────────────────────────────────────────────────────────────┐
-- │ SimulationOS - Hyprland configuration                                    │
-- │                                                                          │
-- │ Hyprland >= 0.55 is configured in Lua (~/.config/hypr/hyprland.lua).     │
-- │ Deliberately small and flat so it can be debugged. Every command         │
-- │ referenced here is provided by a package in packages.x86_64:             │
-- │   kitty wofi dolphin waybar swaync swaybg hyprlock hyprpolkitagent        │
-- │   grim slurp wl-clipboard copyq brightnessctl pavucontrol blueman        │
-- │   hypridle hyprsunset hyprpicker playerctl wf-recorder satty tesseract   │
-- │   simos-* helpers (airootfs/usr/local/bin)                               │
-- │                                                                          │
-- │ Every bind has a description: Super+/ shows them all, searchable.        │
-- │                                                                          │
-- │ Loaded after this file, in order:                                        │
-- │   theme.lua       colours, written by simos-theme (Super+T)              │
-- │   animations.lua  speed and curves, yours to edit (simos-anim)           │
-- │   monitors.lua    displays, written by Settings (Super+S)                │
-- │   simos-setup.lua choices from the welcome (keyboard languages)          │
-- │   user.lua        yours: anything set there wins                         │
-- │ Check this file with:  Hyprland --verify-config                          │
-- └──────────────────────────────────────────────────────────────────────────┘

local mainMod     = "SUPER"
local terminal    = "kitty"
local launcher    = "simos-search"   -- apps, settings, files, sums, emoji, the web
local fileManager = "dolphin"

-- ─────────────────────────────────────────────────────────────────── monitors
-- Let Hyprland pick the preferred mode for every output.
hl.monitor({
    output   = "",
    mode     = "preferred",
    position = "auto",
    scale    = 1,
})

-- ──────────────────────────────────────────────────────────────── environment
hl.env("XDG_CURRENT_DESKTOP", "Hyprland")
hl.env("XDG_SESSION_TYPE", "wayland")
hl.env("XDG_SESSION_DESKTOP", "Hyprland")
hl.env("QT_QPA_PLATFORM", "wayland;xcb")
hl.env("QT_WAYLAND_DISABLE_WINDOWDECORATION", "1")
hl.env("QT_AUTO_SCREEN_SCALE_FACTOR", "1")
hl.env("QT_QPA_PLATFORMTHEME", "qt6ct")   -- Qt apps in the theme's colours (simos-theme writes them)
hl.env("GDK_BACKEND", "wayland,x11")
hl.env("SDL_VIDEODRIVER", "wayland")
hl.env("CLUTTER_BACKEND", "wayland")
hl.env("MOZ_ENABLE_WAYLAND", "1")
hl.env("ELECTRON_OZONE_PLATFORM_HINT", "auto")
hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")

-- ────────────────────────────────────────────────────────────────── autostart
-- One ordered script instead of a list of exec commands: Hyprland runs
-- separate commands concurrently, and the session environment must reach
-- D-Bus/systemd BEFORE anything that depends on it starts. See simos-session.
hl.on("hyprland.start", function()
    hl.exec_cmd("simos-session")
end)

-- ─────────────────────────────────────────────────────────────────── keyboard
-- Use the keyboard chosen in the installer. Calamares records it in
-- /etc/default/keyboard (XKBLAYOUT="de" ...); without this the session would
-- always be "us" no matter what was selected. Falls back to "us" when the
-- file does not exist (the live medium).
local keyboard = { layout = "us", variant = "", model = "", options = "" }
do
    local file = io.open("/etc/default/keyboard", "r")
    if file then
        for line in file:lines() do
            local key, value = line:match('^XKB(%u+)="?([^"]*)"?')
            if key and value ~= "" then
                keyboard[key:lower()] = value
            end
        end
        file:close()
    end
end

-- ────────────────────────────────────────────────────────────────── appearance
hl.config({
    general = {
        -- gaps_in, gaps_out, border_size, and below rounding, blur, pointer
        -- and touchpad options: Settings (Super+S), see "Settings app" below.
        -- The "classic" theme; theme.lua (simos-theme) replaces these.
        col = {
            active_border   = { colors = { "rgba(7fdcffdd)", "rgba(b4befedd)" }, angle = 45 },
            inactive_border = "rgba(7fdcff24)",
        },
        layout           = "dwindle",
        resize_on_border = true,
    },

    decoration = {
        blur = {
            size    = 3,
            passes  = 1,
        },
        shadow = {
            enabled      = true,
            range        = 12,
            render_power = 3,
            color        = "rgba(00000055)",
        },
    },

    animations = {
        enabled = true,
    },

    dwindle = {
        preserve_split = true,
    },

    -- No upstream "what's new" / donation pop-ups on first start.
    ecosystem = {
        no_update_news  = true,
        no_donation_nag = true,
    },

    misc = {
        -- SimulationOS ships its own wallpapers; no upstream mascot/logo.
        disable_hyprland_logo    = true,
        disable_splash_rendering = true,
        force_default_wallpaper  = 0,
        font_family              = "Fira Sans",
        -- The screen wakes up from idle on any key or mouse movement.
        key_press_enables_dpms   = true,
        mouse_move_enables_dpms  = true,
        -- A GUI app started from a terminal takes the terminal's place
        -- instead of opening beside an idle terminal.
        enable_swallow           = true,
        swallow_regex            = "^(kitty)$",
        swallow_exception_regex  = "^(wev|nvim|vim|less|man)",
    },

    -- Software cursors keep the pointer visible in VMs and on drivers with
    -- broken hardware cursor planes.
    cursor = {
        no_hardware_cursors = 1,
    },

    input = {
        kb_layout    = keyboard.layout,
        kb_variant   = keyboard.variant,
        kb_model     = keyboard.model,
        kb_options   = keyboard.options,
        touchpad = {
            tap_and_drag            = true,   -- tap, then slide to drag
            disable_while_typing    = true,
            -- Click with two fingers = right click, three = middle click,
            -- anywhere on the pad (instead of hunting for the corner).
            clickfinger_behavior    = true,
            middle_button_emulation = false,
        },
    },

    -- Workspace swipes that feel physical: follow the fingers, snap back if
    -- you change your mind (less than 30% of the way), never wobble between
    -- vertical and horizontal, and swiping past the last one makes a new one.
    gestures = {
        workspace_swipe_distance         = 700,
        workspace_swipe_cancel_ratio     = 0.3,
        workspace_swipe_min_speed_to_force = 25,
        workspace_swipe_create_new       = true,
        workspace_swipe_direction_lock   = true,
        workspace_swipe_forever          = false,
    },
})

-- Animations live in animations.lua (loaded below): one SPEED knob and a
-- table of durations and curves. simos-anim (Super+A → Animations) edits it.

-- ─────────────────────────────────────────────────────────── touchpad gestures
-- Kept in step with the "Touchpad" list in simos-keys (Super+/).
local function launch(cmd) return function() hl.dispatch(hl.dsp.exec_cmd(cmd)) end end

hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })                -- switch workspace
hl.gesture({ fingers = 3, direction = "up",   action = launch("simos-overview") })           -- overview
hl.gesture({ fingers = 3, direction = "down", action = "special", workspace_name = "dropdown" })     -- terminal
hl.gesture({ fingers = 3, direction = "pinchout", action = "cursor_zoom", zoom_level = 2, mode = "mult" }) -- magnify
hl.gesture({ fingers = 3, direction = "pinchin",  action = "cursor_zoom", zoom_level = 0.5, mode = "mult" })
hl.gesture({ fingers = 4, direction = "up",   action = "fullscreen", mode = "maximize" })    -- maximise
hl.gesture({ fingers = 4, direction = "down", action = "float" })                            -- float / tile
hl.gesture({ fingers = 4, direction = "horizontal", action = "move" })                       -- drag window
hl.gesture({ fingers = 3, direction = "down", mods = "ALT", action = "close" })              -- close (needs Alt)

-- ─────────────────────────────────────────────────────────────────── keybinds
-- bind(keys, action, description[, options]): the description is what
-- Super+/ (simos-keys) shows, so every bind documents itself.
local function bind(keys, dispatcher, description, opts)
    opts = opts or {}
    opts.description = description
    hl.bind(keys, dispatcher, opts)
end
local function run(cmd) return hl.dsp.exec_cmd(cmd) end
local S, SS = mainMod .. " + ", mainMod .. " + SHIFT + "

-- Apps
bind(S .. "Return", run(terminal),              "Terminal")
bind(S .. "D",      run(launcher),              "Search: apps, settings, files, = sums, :emoji")
bind(SS .. "D",     run("simos-gpu launch"),    "App launcher: run on the NVIDIA GPU")
bind(S .. "E",      run(fileManager),           "Files")
-- Whichever browser is the default (Settings, or xdg-settings); Firefox if none is set.
local browser = [[gtk-launch "$(xdg-settings get default-web-browser 2>/dev/null)" 2>/dev/null || firefox]]
bind(SS .. "B",     run(browser),               "Web browser")
bind("XF86WWW",     run(browser),               "Web browser")
bind(S .. "slash",  run("simos-keys"),          "Show all shortcuts (this list)")
bind(S .. "grave",  hl.dsp.workspace.toggle_special("dropdown"), "Drop-down terminal")
hl.workspace_rule({ workspace = "special:dropdown", gaps_out = 60 })
-- The first time it opens (empty), start a terminal in it.
hl.on("workspace.created", function(ws)
    if ws.is_empty and ws.addressable_name == "special:dropdown" then
        hl.exec_cmd(terminal, { workspace = "special:dropdown silent" })
    end
end)

-- Windows
bind(S .. "Q",      hl.dsp.window.close(),                         "Close window")
bind(S .. "V",      hl.dsp.window.float({ action = "toggle" }),    "Float / tile window")
bind(S .. "F",      hl.dsp.window.fullscreen({ mode = "fullscreen" }), "Fullscreen")
bind(S .. "P",      hl.dsp.window.pseudo(),                        "Pseudo-tile window")
bind(S .. "J",      hl.dsp.layout("togglesplit"),                  "Flip split direction")
bind(S .. "O",      hl.dsp.window.pin(),                           "Pin floating window on all workspaces")
bind(S .. "Tab",    run("simos-overview"),                         "Overview: every workspace and window")
bind("ALT + Tab",   hl.dsp.focus({ urgent_or_last = true }),       "Previous window")

for _, dir in ipairs({ "left", "right", "up", "down" }) do
    bind(S .. dir,         hl.dsp.focus({ direction = dir }),       "Focus " .. dir)
    bind(SS .. dir,        hl.dsp.window.move({ direction = dir }), "Move window " .. dir)
end
bind(mainMod .. " + mouse:272", hl.dsp.window.drag(),   "Move window", { mouse = true })
bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), "Resize window", { mouse = true })

-- Workspaces 1-10 (key 0 is workspace 10)
for i = 1, 10 do
    local key = i % 10
    bind(S .. key,  hl.dsp.focus({ workspace = i }),       "Workspace " .. i)
    bind(SS .. key, hl.dsp.window.move({ workspace = i }), "Move window to workspace " .. i)
end
bind(mainMod .. " + mouse_down", hl.dsp.focus({ workspace = "e+1" }), "Next workspace")
bind(mainMod .. " + mouse_up",   hl.dsp.focus({ workspace = "e-1" }), "Previous workspace")

-- SimulationOS
bind(S .. "M",      run("simos-mode pick"),        "Desktop mode: cosy / focus / game / glass")
bind(S .. "N",      run("simos-nightlight toggle"), "Night light on / off")
bind(S .. "W",      run("simos-wallpaper next"),   "Next wallpaper")
bind(SS .. "W",     run("simos-wallpaper pick"),   "Choose wallpaper")
bind(S .. "C",      run("simos-clipboard"),        "Clipboard history")
bind(S .. "L",      run("pgrep -x hypridle >/dev/null && loginctl lock-session || simos-lock"), "Lock screen")
bind(S .. "X",      run("simos-powermenu"),        "Power menu")
bind(SS .. "E",     hl.dsp.exit(),                 "Log out immediately")
bind(S .. "R",      hl.dsp.reload_config(),        "Reload configuration")
bind(SS .. "N",     run("simos-wifi"),             "Wi-Fi networks")
bind(S .. "S",      run("simos-settings"),         "Settings")
bind(S .. "A",      run("simos-menu"),             "Menu: quick actions, = math, ? web search")
bind(S .. "B",      run("simos-bluetooth"),        "Bluetooth devices")
bind(S .. "T",      run("simos-theme pick"),       "Theme: colours, match the wallpaper")
bind(S .. "I",      run("simos-notifications"),    "Notification center: notifications, quick settings")
bind(SS .. "I",     run("simos-notifications clear"), "Dismiss every notification")
bind("CTRL + SHIFT + Escape", run("simos-center"), "Command center: is the computer coping, which apps use it")

-- Capture
bind("Print",             run("simos-screenshot full"),   "Screenshot: whole screen")
bind("SHIFT + Print",     run("simos-screenshot area"),   "Screenshot: area")
bind(S .. "Print",        run("simos-screenshot window"), "Screenshot: window")
bind(SS .. "S",           run("simos-capture annotate"),  "Screenshot an area and draw on it")
bind(SS .. "F",           run("simos-focus"),             "Focus timer: start / stop")
bind(SS .. "T",           run("simos-capture text"),      "Copy text from the screen (OCR)")
bind(SS .. "P",           run("simos-capture color"),     "Pick a colour from the screen")
bind(SS .. "R",           run("simos-capture record"),    "Start / stop screen recording")

-- Media / hardware keys: they work on the lock screen too, and show an OSD.
local held   = { locked = true, repeating = true }
local locked = { locked = true }
bind("XF86AudioRaiseVolume",  run("simos-osd volume up"),     "Volume up",      held)
bind("XF86AudioLowerVolume",  run("simos-osd volume down"),   "Volume down",    held)
bind("XF86AudioMute",         run("simos-osd volume mute"),   "Mute",           locked)
bind("XF86AudioMicMute",      run("simos-osd mic mute"),      "Microphone mute", locked)
bind("XF86MonBrightnessUp",   run("simos-osd brightness up"), "Brightness up",  held)
bind("XF86MonBrightnessDown", run("simos-osd brightness down"), "Brightness down", held)
bind("XF86AudioPlay",         run("simos-osd media play"),    "Play / pause",   locked)
bind("XF86AudioPause",        run("simos-osd media play"),    "Play / pause",   locked)
bind("XF86AudioNext",         run("simos-osd media next"),    "Next track",     locked)
bind("XF86AudioPrev",         run("simos-osd media prev"),    "Previous track", locked)
-- The same on keyboards without media keys.
bind(S .. "comma",            run("simos-osd media prev"),    "Previous track")
bind(S .. "period",           run("simos-osd media play"),    "Play / pause")
bind(SS .. "period",          run("simos-osd media next"),    "Next track")

-- ──────────────────────────────────────────────────────────────── window rules
hl.window_rule({
    name  = "suppress-maximize-events",
    match = { class = ".*" },
    suppress_event = "maximize",
})

for _, class in ipairs({ "pavucontrol", "org.pulseaudio.pavucontrol", "nm-connection-editor", "blueman-manager" }) do
    hl.window_rule({
        name  = "float-" .. class,
        match = { class = "^(" .. class .. ")$" },
        float = true,
    })
end

-- Picture-in-picture video: small, floating, on every workspace, bottom-right.
hl.window_rule({
    name  = "picture-in-picture",
    match = { title = "^([Pp]icture[- ]in[- ][Pp]icture)$" },
    float = true,
    pin   = true,
    keep_aspect_ratio = true,
    size  = { 480, 270 },
    move  = { "monitor_w-window_w-24", "monitor_h-window_h-24" },
})

-- Never let the screen sleep under a fullscreen video or game.
hl.window_rule({
    name  = "fullscreen-keeps-awake",
    match = { class = ".*" },
    idle_inhibit = "fullscreen",
})

-- Small tool windows float in the middle.
for _, class in ipairs({ "com.gabm.satty", "satty", "org.gnome.Calculator", "xdg-desktop-portal-gtk" }) do
    hl.window_rule({
        name   = "float-tool-" .. class,
        match  = { class = "^(" .. class:gsub("%.", "\\.") .. ")$" },
        float  = true,
        center = true,
    })
end

-- Settings (Super+S): a floating window in the middle, like a dialog.
hl.window_rule({
    name   = "settings",
    match  = { class = "^(os\\.simulation\\.Settings)$" },
    float  = true,
    center = true,
    size   = { 1040, 740 },
})

-- Command center (Ctrl+Shift+Esc): floating, like Settings.
hl.window_rule({
    name   = "command-center",
    match  = { class = "^(os\\.simulation\\.CommandCenter)$" },
    float  = true,
    center = true,
    size   = { 760, 820 },
})

-- Clipboard history (CopyQ, Super+C): a floating panel, not a tiled window.
hl.window_rule({
    name   = "clipboard",
    match  = { class = "^(com.github.hluk.copyq|copyq)$" },
    float  = true,
    center = true,
    size   = { 820, 620 },
})

-- Frosted glass behind the bar, menus and notifications.
for _, ns in ipairs({ "waybar", "wofi", "swaync-control-center", "swaync-notification-window", "simos-overview" }) do
    hl.layer_rule({ name = "blur-" .. ns, match = { namespace = ns }, blur = true, ignore_alpha = 0.2 })
end

-- The installer is a dialog-sized window: float it, centred, at a size where
-- every Calamares page fits without scrolling.
hl.window_rule({
    name   = "installer",
    match  = { class = "^(calamares|io.calamares.calamares)$" },
    float  = true,
    center = true,
    size   = { 1100, 720 },
})

-- ──────────────────────────────────────────────────── Settings app (simos.conf)
-- Desktop options chosen in Settings (Super+S) live in simos.conf like every
-- other SimulationOS setting: /etc/xdg/simulationos/simos.conf has the
-- defaults, ~/.config/simulationos/simos.conf your changes. Settings calls
-- SimOS.apply_settings() through hyprctl, so changes show at once.
-- To add one: a line in OPTIONS here, a row in settings/pages.py.
SimOS = SimOS or {}

-- KEY in simos.conf -> where it goes in hl.config, its type, and the value
-- used when simos.conf does not set it.
SimOS.OPTIONS = {
    GAPS_IN             = { "general", "gaps_in", "int", 4 },
    GAPS_OUT            = { "general", "gaps_out", "int", 8 },
    BORDER_SIZE         = { "general", "border_size", "int", 2 },
    ROUNDING            = { "decoration", "rounding", "int", 18 },
    BLUR                = { "decoration", "blur.enabled", "bool", true },
    DIM_INACTIVE        = { "decoration", "dim_inactive", "bool", false },
    FOCUS_FOLLOWS_MOUSE = { "input", "follow_mouse", "int", 1 },
    POINTER_SPEED       = { "input", "sensitivity", "float", 0 },
    NATURAL_SCROLL      = { "input", "touchpad.natural_scroll", "bool", true },
    TAP_TO_CLICK        = { "input", "touchpad.tap_to_click", "bool", true },
    REPEAT_RATE         = { "input", "repeat_rate", "int", 25 },
    REPEAT_DELAY        = { "input", "repeat_delay", "int", 600 },
}

function SimOS.read_conf()
    local conf = {}
    local home = os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")
    for _, path in ipairs({ "/etc/xdg/simulationos/simos.conf", home .. "/simulationos/simos.conf" }) do
        local f = io.open(path, "r")
        if f then
            for line in f:lines() do
                local k, v = line:match("^([A-Z_][A-Z0-9_]*)=(.*)$")
                if k then conf[k] = v:gsub('^"(.*)"$', "%1") end
            end
            f:close()
        end
    end
    return conf
end

function SimOS.apply_settings()
    local conf, cfg = SimOS.read_conf(), {}
    for key, spec in pairs(SimOS.OPTIONS) do
        local section, path, kind, value = spec[1], spec[2], spec[3], spec[4]
        local raw = conf[key]
        if raw ~= nil and raw ~= "" then
            local parsed
            if kind == "bool" then parsed = (raw == "1" or raw == "true")
            elseif kind == "int" then parsed = tonumber(raw) and math.floor(tonumber(raw))
            else parsed = tonumber(raw) end
            if parsed ~= nil then value = parsed end   -- not a number: the default stays
        end
        cfg[section] = cfg[section] or {}
        local node, parts = cfg[section], {}
        for part in path:gmatch("[^.]+") do parts[#parts + 1] = part end
        for i = 1, #parts - 1 do
            node[parts[i]] = node[parts[i]] or {}
            node = node[parts[i]]
        end
        node[parts[#parts]] = value
    end
    hl.config(cfg)
end

SimOS.apply_settings()

-- ───────────────────────────────────────────────────────── user overrides last
-- dofile (not require): require caches the module, so a reload would skip it.
-- pcall: a broken user.lua must never take the session down - but it must not
-- fail silently either, so the error is shown on screen.
-- theme.lua is written by simos-theme, animations.lua is yours (simos-anim),
-- simos-setup.lua is written by simos-welcome (keyboard languages); user.lua
-- comes last, so your settings always win.
do
    local dir = (os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")) .. "/hypr/"
    for _, name in ipairs({ "theme.lua", "animations.lua", "monitors.lua", "simos-setup.lua", "user.lua" }) do
        local file = dir .. name
        local probe = io.open(file, "r")
        if probe then
            probe:close()
            local ok, err = pcall(dofile, file)
            if not ok then
                hl.notification.create({ text = name .. ": " .. tostring(err), timeout = 15000, color = "rgba(f38ba8ff)" })
            end
        end
    end
end
