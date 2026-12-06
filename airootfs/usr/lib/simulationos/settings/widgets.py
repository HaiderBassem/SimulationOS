"""The rows that are more than a switch or a number: theme gallery, colour
picker, wallpapers, displays. Each builder takes the window (for toasts,
background work and refreshing) and returns a widget."""
import json
import os
import shutil
import sys
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango  # noqa: E402

import backend  # noqa: E402
import items  # noqa: E402

THEME_LABELS = {
    "classic": "Classic", "aurora": "Aurora", "ember": "Ember", "rose": "Rose",
    "grape": "Grape", "sand": "Sand", "mono": "Mono", "custom": "Yours",
}


def _palettes():
    try:
        return json.loads(backend.run("simos-theme", "palettes"))
    except (backend.CommandError, ValueError):
        return {"current": "classic", "appearance": "dark", "themes": {}}


_swatch_css = Gtk.CssProvider()
_card_css = Gtk.CssProvider()
_card_css.load_from_string(
    ".simos-picked { outline: 2px solid var(--accent-bg-color); outline-offset: 1px; border-radius: 12px; }\n"
    ".simos-picked-label { font-weight: bold; color: var(--accent-color); }\n")
Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), _card_css,
                                          Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
_swatch_classes = set()


def _swatch(hexcolour, size=18):
    """A small round colour dot."""
    cls = f"sw-{hexcolour}"
    if cls not in _swatch_classes:
        _swatch_classes.add(cls)
        _swatch_css.load_from_string("".join(
            f".{c} {{ background: #{c[3:]}; border-radius: 99px; min-width: {size}px; min-height: {size}px; }}"
            for c in sorted(_swatch_classes)))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), _swatch_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    dot = Gtk.Box()
    dot.add_css_class(cls)
    return dot


# ── light or dark ───────────────────────────────────────────────────────────
def appearance_switch(win):
    row = Adw.ActionRow(title="Light or dark", subtitle="Every theme comes in both")
    group = Adw.ToggleGroup(valign=Gtk.Align.CENTER)
    group.add(Adw.Toggle(name="dark", label="Dark", icon_name="weather-clear-night-symbolic"))
    group.add(Adw.Toggle(name="light", label="Light", icon_name="weather-clear-symbolic"))
    group.set_active_name(items.value("APPEARANCE"))

    def changed(g, _pspec):
        mode = g.get_active_name()
        if mode == items.value("APPEARANCE"):
            return
        win.work(lambda: backend.run("simos-theme", "appearance", mode),
                 done=win.restyle, message=f"{mode.title()} appearance")
    group.connect("notify::active-name", changed)
    row.add_suffix(group)
    return row


# ── themes ──────────────────────────────────────────────────────────────────
def theme_gallery(win):
    box = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=10, row_spacing=10,
                      max_children_per_line=8, min_children_per_line=2, homogeneous=True,
                      margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
    frame = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
    frame.append(Gtk.ListBoxRow(child=box, activatable=False))
    undo_row = Adw.ActionRow(title="Undo the last theme change",
                             subtitle="Puts the previous colours back; the last 5 changes are kept")
    undo_btn = Gtk.Button(label="Undo", valign=Gtk.Align.CENTER)
    undo_btn.connect("clicked", lambda _b: win.work(lambda: backend.run("simos-theme", "undo"),
                                                    done=win.restyle, message="Previous theme back"))
    undo_row.add_suffix(undo_btn)
    frame.append(undo_row)

    def fill():
        while (c := box.get_first_child()) is not None:
            box.remove(c)
        data = _palettes()
        n = data.get("undo", 0)
        undo_btn.set_sensitive(n > 0)
        undo_row.set_subtitle(f"Puts the previous colours back ({n} change{'s' if n != 1 else ''} can be undone)"
                              if n else "Nothing to undo yet")
        for name, pal in data["themes"].items():
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            dots = Gtk.Box(spacing=4, halign=Gtk.Align.CENTER)
            for role in ("base", "surface", "accent", "accent2"):
                dots.append(_swatch(pal[role]))
            card.append(dots)
            label = THEME_LABELS.get(name, name.title())
            card.append(Gtk.Label(label=("✓ " if name == data["current"] else "") + label))
            btn = Gtk.Button(child=card, tooltip_text=f"Use {label}")
            if name == data["current"]:
                btn.add_css_class("simos-picked")
            btn.connect("clicked", lambda _b, n=name, l=label: win.work(
                lambda: backend.run("simos-theme", "set", n), done=win.restyle, message=f"Theme: {l}"))
            box.append(btn)
        wall = Gtk.Button(tooltip_text="A theme from the current wallpaper")
        wall.set_child(Gtk.Label(label=("✓ " if data["current"] == "wallpaper" else "") + "From wallpaper"))
        if data["current"] == "wallpaper":
            wall.add_css_class("simos-picked")
        wall.connect("clicked", lambda _b: win.work(lambda: backend.run("simos-theme", "set", "wallpaper"),
                                                    done=win.restyle, message="Theme from the wallpaper"))
        box.append(wall)

    fill()
    win.on_restyle(fill)
    return frame


def custom_colours(win):
    row = Adw.ActionRow(title="Your own colours",
                        subtitle="Pick an accent (and a second one); the rest is derived and kept readable")
    saved = [c for c in items.value("THEME_CUSTOM").split(",") if len(c) == 6]
    buttons = []
    for i, default in enumerate(("7fdcff", "b4befe")):
        rgba = Gdk.RGBA()
        rgba.parse("#" + (saved[i] if i < len(saved) else default))
        b = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False,
                                                         title="Accent" if i == 0 else "Second accent"),
                                  rgba=rgba, valign=Gtk.Align.CENTER,
                                  tooltip_text="Accent" if i == 0 else "Second accent")
        buttons.append(b)
        row.add_suffix(b)
    apply = Gtk.Button(label="Use", valign=Gtk.Align.CENTER, css_classes=["suggested-action"])

    def to_hex(rgba):
        return "#%02x%02x%02x" % (round(rgba.red * 255), round(rgba.green * 255), round(rgba.blue * 255))

    apply.connect("clicked", lambda _b: win.work(
        lambda: backend.run("simos-theme", "custom", *(to_hex(b.get_rgba()) for b in buttons)),
        done=win.restyle, message="Your colours are on"))
    row.add_suffix(apply)
    return row


# ── wallpapers ──────────────────────────────────────────────────────────────
def _thumbnail(path, picture):
    def load():
        try:
            pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 320, 180, True)
        except GLib.Error:
            return
        GLib.idle_add(lambda: picture.set_paintable(Gdk.Texture.new_for_pixbuf(pix)) and False)
    threading.Thread(target=load, daemon=True).start()


def wallpaper_grid(win):
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=10, row_spacing=10,
                       max_children_per_line=4, min_children_per_line=2, homogeneous=True)
    outer.append(flow)

    def fill():
        while (c := flow.get_first_child()) is not None:
            flow.remove(c)
        current = backend.output("simos-wallpaper", "current").split("\t")[0]
        for line in backend.output("simos-wallpaper", "list", "--paths").splitlines():
            name, _, path = line.partition("\t")
            pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True,
                              width_request=160, height_request=90)
            pic.add_css_class("card")
            _thumbnail(path, pic)
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.append(pic)
            card.append(Gtk.Label(label=("✓ " if name == current else "") + name.replace("-", " ").title(),
                                  css_classes=["caption"] + (["simos-picked-label"] if name == current else [])))
            btn = Gtk.Button(child=card, css_classes=["flat"], tooltip_text=path)
            if name == current:
                pic.add_css_class("simos-picked")
            btn.connect("clicked", lambda _b, n=name: win.work(
                lambda: backend.run("simos-wallpaper", n), done=lambda: (fill(), win.restyle()),
                message="Wallpaper changed"))
            flow.append(btn)

    def add(_b):
        dialog = Gtk.FileDialog(title="Add a wallpaper")
        filt = Gtk.FileFilter(name="Images")
        filt.add_mime_type("image/*")
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(filt)
        dialog.set_filters(store)

        def chosen(d, result):
            try:
                f = d.open_finish(result)
            except GLib.Error:
                return
            dest_dir = os.path.expanduser("~/Pictures/Wallpapers")
            os.makedirs(dest_dir, exist_ok=True)
            dest = os.path.join(dest_dir, os.path.basename(f.get_path()))
            if os.path.abspath(f.get_path()) != dest:
                shutil.copy2(f.get_path(), dest)
            win.work(lambda: backend.run("simos-wallpaper", dest), done=lambda: (fill(), win.restyle()),
                     message="Wallpaper added")
        dialog.open(win, None, chosen)

    actions = Gtk.Box(spacing=8, halign=Gtk.Align.END)
    add_btn = Gtk.Button(label="Add your own…")
    add_btn.connect("clicked", add)
    actions.append(add_btn)
    outer.append(actions)
    fill()
    return outer


# ── displays ────────────────────────────────────────────────────────────────
SCALES = ["1", "1.25", "1.5", "1.75", "2"]


def _mode_of(m):
    return f'{m["width"]}x{m["height"]}@{m["refreshRate"]:.2f}'


def displays(win):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    mons = backend.monitors()
    if not mons:
        box.append(Adw.StatusPage(title="No displays found", icon_name="video-display-symbolic",
                                  description="Hyprland did not answer."))
        return box

    for m in mons:
        group = Adw.PreferencesGroup(title=f'{m.get("description") or m["name"]}',
                                     description=f'{m["name"]}  ·  {m["width"]}×{m["height"]} at '
                                                 f'{m["refreshRate"]:.0f} Hz, scale {m["scale"]:g}')
        modes = []
        for s in m.get("availableModes", []):
            v = s.removesuffix("Hz")
            if v not in modes:
                modes.append(v)
        cur_mode = _mode_of(m)
        if cur_mode not in modes:
            modes.insert(0, cur_mode)
        mode_row = Adw.ComboRow(title="Resolution and refresh rate",
                                model=Gtk.StringList.new([v.replace("@", "  ·  ").replace(".00", "") + " Hz"
                                                          for v in modes]))
        mode_row.set_selected(modes.index(cur_mode))
        cur_scale = f'{m["scale"]:g}'
        scales = SCALES if cur_scale in SCALES else [cur_scale] + SCALES
        scale_row = Adw.ComboRow(title="Scale", subtitle="Bigger text and windows on sharp screens",
                                 model=Gtk.StringList.new([f"{float(s) * 100:g}%" for s in scales]))
        scale_row.set_selected(scales.index(cur_scale))
        state = {"mode": cur_mode, "scale": cur_scale, "busy": False}

        def changed(*_a, m=m, mode_row=mode_row, scale_row=scale_row, modes=modes, scales=scales, state=state):
            if state["busy"]:
                return
            new_mode, new_scale = modes[mode_row.get_selected()], scales[scale_row.get_selected()]
            if (new_mode, new_scale) == (state["mode"], state["scale"]):
                return
            old = (state["mode"], state["scale"])

            def revert():
                state["busy"] = True
                backend.monitor_apply(m["name"], *old)
                mode_row.set_selected(modes.index(old[0]))
                scale_row.set_selected(scales.index(old[1]))
                state["busy"] = False

            try:
                backend.monitor_apply(m["name"], new_mode, new_scale)
            except backend.CommandError as e:
                win.toast(str(e))
                revert()
                return
            _confirm(win, lambda: state.update(mode=new_mode, scale=new_scale), revert)

        mode_row.connect("notify::selected", changed)
        scale_row.connect("notify::selected", changed)
        group.add(mode_row)
        group.add(scale_row)
        box.append(group)
    return box


def _confirm(win, keep, revert, seconds=15):
    """Like every OS: keep new display settings only if you can see them."""
    dialog = Adw.AlertDialog(heading="Keep these display settings?",
                             body=f"Going back in {seconds} seconds.")
    dialog.add_response("revert", "Go back")
    dialog.add_response("keep", "Keep")
    dialog.set_response_appearance("keep", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_default_response("revert")
    dialog.set_close_response("revert")    # Esc, or the countdown running out
    left = [seconds]
    timer = {"id": 0}

    def tick():
        left[0] -= 1
        if left[0] <= 0:
            timer["id"] = 0
            dialog.close()
            return False
        dialog.set_body(f"Going back in {left[0]} seconds.")
        return True

    timer["id"] = GLib.timeout_add_seconds(1, tick)

    def answered(_d, response):
        if timer["id"]:
            GLib.source_remove(timer["id"])
            timer["id"] = 0
        (keep if response == "keep" else revert)()

    dialog.connect("response", answered)
    dialog.present(win)


# ── icons, cursor, font (GNOME's interface settings: GTK, libadwaita and,
#    through the portal, Qt apps read them; the cursor is also told to Hyprland)
INTERFACE = "org.gnome.desktop.interface"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from simos.appearance import cursor_themes, icon_themes  # noqa: E402


def _gsettings_get(key, default=""):
    v = backend.output("gsettings", "get", INTERFACE, key, default=f"'{default}'")
    return v.strip().strip("'") or default


def _combo(title, subtitle, names, current, on_pick):
    row = Adw.ComboRow(title=title, subtitle=subtitle, model=Gtk.StringList.new(names))
    if current in names:
        row.set_selected(names.index(current))

    def picked(r, _pspec):
        i = r.get_selected()
        if 0 <= i < len(names) and names[i] != current_value[0]:
            current_value[0] = names[i]
            on_pick(names[i])
    current_value = [current]
    row.connect("notify::selected", picked)
    return row


def icon_theme_row(win):
    names = icon_themes()
    return _combo("Icons", "Papirus follows light and dark by itself; other themes stay as you pick them",
                  names, _gsettings_get("icon-theme", "Papirus-Dark"),
                  lambda n: win.work(lambda: (backend.run("gsettings", "set", INTERFACE, "icon-theme", n),
                                              backend.run("simos-theme", "kde", check=False)),   # Dolphin and Ark too
                                     message=f"Icons: {n}"))


def cursor_row(win):
    names = cursor_themes()
    size = _gsettings_get("cursor-size", "24") or "24"

    def apply(n):
        backend.run("gsettings", "set", INTERFACE, "cursor-theme", n)
        backend.run("hyprctl", "setcursor", n, size, check=False)
    return _combo("Pointer", "The mouse pointer's look, everywhere at once",
                  names, _gsettings_get("cursor-theme", "Adwaita"),
                  lambda n: win.work(lambda: apply(n), message=f"Pointer: {n}"))


def font_row(win):
    row = Adw.ActionRow(title="Interface text", subtitle="The font of apps' menus, buttons and labels")
    desc = Pango.FontDescription.from_string(_gsettings_get("font-name", "Fira Sans 11"))
    btn = Gtk.FontDialogButton(dialog=Gtk.FontDialog(title="Interface text"), font_desc=desc,
                               valign=Gtk.Align.CENTER, level=Gtk.FontLevel.FONT)

    def changed(b, _pspec):
        d = b.get_font_desc()
        if d:
            text = d.to_string()
            win.work(lambda: backend.run("gsettings", "set", INTERFACE, "font-name", text),
                     message=f"Interface text: {text}")
    btn.connect("notify::font-desc", changed)
    row.add_suffix(btn)
    return row
