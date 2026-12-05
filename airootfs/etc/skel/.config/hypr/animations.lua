-- ┌──────────────────────────────────────────────────────────────────────────┐
-- │ SimulationOS - animations                                                │
-- │                                                                          │
-- │ Yours to edit. Change a number, save, and run  simos-anim reload         │
-- │ (or edit it with  simos-anim edit , which applies it when you close).    │
-- │ simos-anim (Super+A → Animations) also sets SPEED from a menu.           │
-- │ Broke something?  simos-anim reset  puts the defaults back.              │
-- └──────────────────────────────────────────────────────────────────────────┘

-- One knob for everything: 1 = normal, 2 = twice as fast, 0.5 = half speed,
-- 0 = no animations at all.
local SPEED = 1.4

-- Curves: how motion eases in and out (cubic-bezier, like CSS).
-- Try values at https://cubic-bezier.com
local curves = {
    smooth = { { 0.23, 1 }, { 0.32, 1 } },   -- fast start, gentle stop
    snappy = { { 0.05, 0.9 }, { 0.1, 1.05 } }, -- quick, with a tiny overshoot
    linear = { { 0, 0 }, { 1, 1 } },
}

-- Each animation: how long it takes at SPEED 1 (in tenths of a second),
-- which curve, and a style where Hyprland has one.
--   windows     opening, closing and moving windows    style: popin N% | slide | gnomed
--   fade        windows fading in and out
--   workspaces  switching workspace                    style: slide | slidevert | fade
--   border      the active window's border colour
--   layers      the bar, menus and notifications       style: popin | slide | fade
local animations = {
    windows    = { time = 4, curve = "smooth", style = "popin 90%" },
    fade       = { time = 4, curve = "smooth" },
    workspaces = { time = 5, curve = "smooth", style = "slide" },
    border     = { time = 6, curve = "smooth" },
    layers     = { time = 3, curve = "smooth", style = "fade" },
}

-- ─────────────────────────────────────────────── applies the above (no need to edit)
hl.config({ animations = { enabled = SPEED > 0 } })
if SPEED > 0 then
    for name, points in pairs(curves) do
        hl.curve(name, { type = "bezier", points = points })
    end
    for leaf, a in pairs(animations) do
        -- Name the line you edited, not this one, when something is off.
        if not curves[a.curve] then
            local names = {}
            for n in pairs(curves) do names[#names + 1] = n end
            table.sort(names)
            error(("animations.%s: unknown curve %q (curves: %s)"):format(leaf, tostring(a.curve), table.concat(names, ", ")), 0)
        end
        if type(a.time) ~= "number" or a.time <= 0 then
            error(("animations.%s: time must be a number above 0, got %s"):format(leaf, tostring(a.time)), 0)
        end
        hl.animation({
            leaf    = leaf,
            enabled = a.enabled ~= false,
            speed   = math.max(0.1, a.time / SPEED),
            bezier  = a.curve,
            style   = a.style,
        })
    end
end
