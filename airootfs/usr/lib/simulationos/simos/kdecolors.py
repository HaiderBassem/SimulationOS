"""Qt and KDE apps (Dolphin, Ark) in the SimulationOS theme, without Plasma.

KDE Frameworks 6 apps apply a colour scheme themselves and ignore the Qt
platform's palette: outside Plasma they fall back to Breeze Light, a white
Dolphin on a dark desktop. They take the scheme named by [UiSettings]
ColorScheme in kdeglobals. So the theme writes its palette as a scheme,
~/.local/share/color-schemes/SimulationOS.colors, and points kdeglobals at
it. Nothing else in kdeglobals is touched.

The scheme alone is not enough: KDE applies it after the first widgets
exist, and Dolphin's file view keeps the palette it started with (dark file
names on a dark view). So Qt itself starts in the same colours, through
qt6ct (QT_QPA_PLATFORMTHEME=qt6ct, set in hyprland.lua): its palette file is
written here too, and qt6ct.conf points at it.

(KDE's platform theme, plasma-integration, would also do it, but it pulls in
KWin and the Plasma workspace: ~150 MB for one file manager.)

    scheme(palette)                      the .colors file, as text
    update_kdeglobals(text, icons=...)   kdeglobals with our keys set
    qt6ct_colors(palette)                qt6ct's palette file, as text
    update_qt6ct(text, colors_path, icons=...)
    files(palette, config_dir, data_dir, current, icons=...)   what to write where
"""
import os
import re

NAME = "SimulationOS"
ROLES = ("base", "surface", "border", "muted", "subtext", "text", "accent", "accent2", "peach", "mint", "rose")


def _rgb(hexcolour):
    h = hexcolour.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    """a moved towards b by t (0..1), as 'r,g,b'."""
    return ",".join(str(round(x + (y - x) * t)) for x, y in zip(_rgb(a), _rgb(b)))


def _dec(hexcolour):
    return ",".join(str(c) for c in _rgb(hexcolour))


def _set(p, bg, alt, fg):
    """One [Colors:*] group. Selection and focus use the accents; text that
    is not the main text uses the theme's own muted and status colours."""
    return {
        "BackgroundNormal": bg, "BackgroundAlternate": alt,
        "ForegroundNormal": fg, "ForegroundInactive": _dec(p["subtext"]),
        "ForegroundActive": _dec(p["accent"]), "ForegroundLink": _dec(p["accent"]),
        "ForegroundVisited": _dec(p["accent2"]), "ForegroundNegative": _dec(p["rose"]),
        "ForegroundNeutral": _dec(p["peach"]), "ForegroundPositive": _dec(p["mint"]),
        "DecorationFocus": _dec(p["accent"]), "DecorationHover": _dec(p["accent2"]),
    }


def groups(palette):
    """Every section of the scheme, in file order: name -> {key: value}."""
    p = {k: str(v).lstrip("#") for k, v in palette.items()}
    for role in ROLES:
        if not re.fullmatch(r"[0-9a-fA-F]{6}", p.get(role, "")):
            raise ValueError(f"palette: {role} is missing or not a colour")
    text = _dec(p["text"])
    selection = _set(p, _mix(p["base"], p["accent"], 0.32), _mix(p["base"], p["accent2"], 0.24), text)
    out = {
        "General": {"Name": NAME, "ColorScheme": NAME},
        # The window around the files (toolbar, Places) is the theme's surface;
        # the file area its base, as the bar and the menus are.
        "Colors:Window": _set(p, _dec(p["surface"]), _dec(p["base"]), text),
        "Colors:View": _set(p, _dec(p["base"]), _mix(p["base"], p["surface"], 0.5), text),
        "Colors:Button": _set(p, _dec(p["border"]), _dec(p["surface"]), text),
        "Colors:Selection": selection,
        "Colors:Tooltip": _set(p, _dec(p["surface"]), _dec(p["base"]), text),
        "Colors:Complementary": _set(p, _dec(p["base"]), _dec(p["surface"]), text),
        "Colors:Header": _set(p, _dec(p["surface"]), _dec(p["base"]), text),
        "Colors:Header][Inactive": _set(p, _dec(p["surface"]), _dec(p["base"]), text),
        # KDE dims every window that is not focused unless told not to; on a
        # tiling desktop that is most windows, most of the time.
        "ColorEffects:Inactive": {"Enable": "false", "ChangeSelectionColor": "false"},
        "ColorEffects:Disabled": {
            "Color": _dec(p["muted"]), "ColorAmount": "0", "ColorEffect": "0",
            "ContrastAmount": "0.65", "ContrastEffect": "1", "IntensityAmount": "0.1", "IntensityEffect": "2",
        },
    }
    return out


def _render(sections):
    lines = []
    for name, keys in sections.items():
        lines.append(f"[{name}]")
        lines += [f"{k}={v}" for k, v in keys.items()]
        lines.append("")
    return "\n".join(lines)


def scheme(palette):
    return _render(groups(palette))


def _parse(text):
    """kdeglobals as an ordered list of (section, [lines]); comments kept."""
    sections, current, body = [], None, []
    for line in text.splitlines():
        m = re.match(r"^\[(.+)\]\s*$", line)
        if m:
            sections.append((current, body))
            current, body = m.group(1), []
        else:
            body.append(line)
    sections.append((current, body))
    return sections


def update_kdeglobals(text, palette, icons=None, terminal="kitty"):
    """Set the scheme, its colours, the icon theme and the terminal in a
    kdeglobals file's text; every other section and key is kept as it is."""
    want = {name: dict(keys) for name, keys in groups(palette).items() if name != "General"}
    want.setdefault("General", {}).update({
        "ColorScheme": NAME, "TerminalApplication": terminal, "TerminalService": f"{terminal}.desktop"})
    want["UiSettings"] = {"ColorScheme": NAME}
    if icons:
        want["Icons"] = {"Theme": icons}
    out = []
    for name, body in _parse(text):
        keys = want.pop(name, None)
        if name is not None:
            out.append(f"[{name}]")
        if keys is None:
            out += body
            continue
        for line in body:
            k = line.split("=", 1)[0].strip() if "=" in line else None
            if k in keys:
                out.append(f"{k}={keys.pop(k)}")
            else:
                out.append(line)
        while out and out[-1].strip() == "":
            out.pop()
        out += [f"{k}={v}" for k, v in keys.items()]
        out.append("")
    if want:
        if out and out[-1].strip():
            out.append("")
        out.append(_render(want).rstrip("\n"))
    return "\n".join(out).rstrip("\n") + "\n"


def qt6ct_colors(palette):
    """qt6ct's palette: one #AARRGGBB per QPalette::ColorRole, in enum order,
    for the active, disabled and inactive groups. The same colours as the
    KDE scheme, so nothing changes when KDE applies its own."""
    p = {k: str(v).lstrip("#") for k, v in palette.items()}
    groups(palette)                                   # validates the palette
    hexmix = lambda a, b, t: "".join("%02x" % int(c) for c in _mix(a, b, t).split(","))
    roles = [
        p["text"],                       # WindowText
        p["border"],                     # Button
        hexmix(p["border"], p["text"], .25),  # Light
        p["border"],                     # Midlight
        p["base"],                       # Dark
        hexmix(p["surface"], p["border"], .5),  # Mid
        p["text"],                       # Text
        "ffffff",                        # BrightText
        p["text"],                       # ButtonText
        p["base"],                       # Base
        p["surface"],                    # Window
        "000000",                        # Shadow
        hexmix(p["base"], p["accent"], .32),  # Highlight (as the scheme's Selection)
        p["text"],                       # HighlightedText
        p["accent"],                     # Link
        p["accent2"],                    # LinkVisited
        hexmix(p["base"], p["surface"], .5),  # AlternateBase
        p["base"],                       # NoRole
        p["surface"],                    # ToolTipBase
        p["text"],                       # ToolTipText
        p["subtext"],                    # PlaceholderText
    ]
    disabled = list(roles)
    for i in (0, 6, 8, 13):              # text roles fade to the muted colour
        disabled[i] = p["muted"]
    row = lambda r: ", ".join("#ff" + c.lower() for c in r)
    return (f"[ColorScheme]\nactive_colors={row(roles)}\n"
            f"disabled_colors={row(disabled)}\ninactive_colors={row(roles)}\n")


def update_qt6ct(text, colors_path, icons=None):
    """qt6ct.conf with our palette, Fusion and portal file dialogs; other
    keys (fonts, a style the user picked) are kept."""
    want = {"Appearance": {"color_scheme_path": colors_path, "custom_palette": "true"}}
    if icons:
        want["Appearance"]["icon_theme"] = icons
    if not text.strip():
        want["Appearance"].update({"style": "Fusion", "standard_dialogs": "xdgdesktopportal"})
    out = []
    for name, body in _parse(text):
        keys = want.pop(name, None)
        if name is not None:
            out.append(f"[{name}]")
        if keys is None:
            out += body
            continue
        for line in body:
            k = line.split("=", 1)[0].strip() if "=" in line else None
            out.append(f"{k}={keys.pop(k)}" if k in keys else line)
        while out and out[-1].strip() == "":
            out.pop()
        out += [f"{k}={v}" for k, v in keys.items()]
        out.append("")
    if want:
        if out and out[-1].strip():
            out.append("")
        out.append(_render(want).rstrip("\n"))
    return "\n".join(out).rstrip("\n") + "\n"


def files(palette, config_dir, data_dir, current, icons=None):
    """Every file to write, as (path, text). current(path) gives a file's
    text now ("" if missing): kdeglobals and qt6ct.conf keep the rest of
    what they hold. Writing is the caller's (simos-theme); this only reads."""
    scheme_path = os.path.join(data_dir, "color-schemes", f"{NAME}.colors")
    globals_path = os.path.join(config_dir, "kdeglobals")
    colors_path = os.path.join(config_dir, "qt6ct", "colors", f"{NAME}.conf")
    qt6ct_path = os.path.join(config_dir, "qt6ct", "qt6ct.conf")
    return [(scheme_path, scheme(palette)),
            (globals_path, update_kdeglobals(current(globals_path), palette, icons=icons)),
            (colors_path, qt6ct_colors(palette)),
            (qt6ct_path, update_qt6ct(current(qt6ct_path), colors_path, icons=icons))]
