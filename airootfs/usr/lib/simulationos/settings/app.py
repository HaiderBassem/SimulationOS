"""SimulationOS Settings - the window.

It turns pages.py into a sidebar, pages, rows and search. Nothing here knows
about any particular setting: to add or change one, edit pages.py.

    simos-settings [PAGE]     e.g. simos-settings appearance
"""
import dataclasses
import json
import os
import sys
import threading
import traceback

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

import backend  # noqa: E402
import items  # noqa: E402
from items import Button, Choice, Custom, Info, Spin, Switch  # noqa: E402
from pages import PAGES  # noqa: E402

APP_ID = "os.simulation.Settings"
STATE = os.path.join(os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")), "simulationos")


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Settings", default_width=1000, default_height=720)
        self._restyle_hooks = []
        self._pages = {}          # id -> Adw.NavigationPage
        self._rows = []           # (page, row item, widget) for search
        self._css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self._css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self._apply_palette()

        self.toasts = Adw.ToastOverlay()
        self.split = Adw.NavigationSplitView(min_sidebar_width=220, max_sidebar_width=280)
        self.toasts.set_child(self.split)
        self.set_content(self.toasts)

        # Sidebar: search on top, then the pages.
        self.search = Gtk.SearchEntry(placeholder_text="Search settings", margin_start=8, margin_end=8,
                                      margin_bottom=6)
        self.search.connect("search-changed", self._on_search)
        self.search.connect("stop-search", lambda e: e.set_text(""))
        self.sidebar = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.sidebar.connect("row-selected", self._on_select)
        for page in PAGES:
            row = Gtk.ListBoxRow()
            row.page_id = page.id
            box = Gtk.Box(spacing=12, margin_top=8, margin_bottom=8, margin_start=6)
            box.append(Gtk.Image(icon_name=page.icon))
            box.append(Gtk.Label(label=page.title, xalign=0))
            row.set_child(box)
            self.sidebar.append(row)
        side = Adw.ToolbarView()
        side.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Settings")))
        side.add_top_bar(self.search)
        side.set_content(Gtk.ScrolledWindow(child=self.sidebar, vexpand=True))
        self.split.set_sidebar(Adw.NavigationPage(title="Settings", child=side))

        # Ctrl+F searches, Escape clears, Ctrl+W / Ctrl+Q close.
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)
        self.search.set_key_capture_widget(self)

        # Search indexes every row, so build all pages now (they are light).
        for page in PAGES:
            self._build_page(page)

    # ── public helpers for pages and widgets ───────────────────────────────
    def toast(self, text, timeout=3):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text[:300]), timeout=timeout))

    def work(self, fn, done=None, message=None):
        """Run fn in the background; errors become a toast, never a crash."""
        def run():
            try:
                fn()
            except Exception as e:  # noqa: BLE001 - shown to the user
                err = str(e) or e.__class__.__name__
                traceback.print_exc()
                GLib.idle_add(lambda: (self.toast(err, 6), False)[1])
                return
            def finish():
                if message:
                    self.toast(message)
                if done:
                    done()
                return False
            GLib.idle_add(finish)
        threading.Thread(target=run, daemon=True).start()

    def on_restyle(self, fn):
        self._restyle_hooks.append(fn)

    def restyle(self):
        """After a theme or appearance change: recolour this window too."""
        self._apply_palette()
        for fn in self._restyle_hooks:
            fn()

    def open_page(self, page_id):
        for row in self._sidebar_rows():
            if row.page_id == page_id:
                self.sidebar.select_row(row)
                return True
        return False

    # ── look ───────────────────────────────────────────────────────────────
    def _apply_palette(self):
        """Use the desktop's accent colour in Settings itself."""
        try:
            pal = json.load(open(os.path.join(STATE, "theme.json")))["palette"]
        except (OSError, ValueError, KeyError):
            pal = {"accent": "7fdcff", "base": "0d1626"}
        light = items.value("APPEARANCE") == "light"
        Adw.StyleManager.get_default().set_color_scheme(
            Adw.ColorScheme.FORCE_LIGHT if light else Adw.ColorScheme.FORCE_DARK)
        accent, ink = pal.get("accent", "7fdcff"), pal.get("base", "0d1626")
        self._css.load_from_string(
            f":root {{ --accent-bg-color: #{accent}; --accent-fg-color: #{ink}; --accent-color: #{accent}; }}\n"
            f"@define-color accent_bg_color #{accent};\n@define-color accent_fg_color #{ink};\n"
            f"@define-color accent_color #{accent};\n")

    # ── pages ──────────────────────────────────────────────────────────────
    def _sidebar_rows(self):
        row = self.sidebar.get_first_child()
        while row is not None:
            yield row
            row = row.get_next_sibling()

    def _build_page(self, page):
        prefs = Adw.PreferencesPage(title=page.title, icon_name=page.icon, description=page.description)
        for g in page.groups:
            group = Adw.PreferencesGroup(title=g.title, description=g.description)
            added = 0
            for item in g.rows:
                try:
                    if not item.visible():
                        continue
                    widget = self._row(item)
                except Exception as e:  # noqa: BLE001 - one broken row must not hide the page
                    traceback.print_exc()
                    widget = Adw.ActionRow(title=item.title, subtitle=f"Not available: {e}")
                group.add(widget)
                self._rows.append((page, item, widget))
                added += 1
            if added:
                prefs.add(group)
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        view.set_content(prefs)
        self._pages[page.id] = Adw.NavigationPage(title=page.title, child=view, tag=page.id)

    def _on_select(self, _list, row):
        if row is None:
            return
        self.search.set_text("")
        self.split.set_content(self._pages[row.page_id])
        self.split.set_show_content(True)

    # ── rows ───────────────────────────────────────────────────────────────
    def _row(self, item):
        if not isinstance(item, Custom):
            # Rows read titles as markup: "Welcome & setup" must stay plain text.
            item = dataclasses.replace(item, title=GLib.markup_escape_text(item.title),
                                       subtitle=GLib.markup_escape_text(item.subtitle))
        return self._make_row(item)

    def _make_row(self, item):
        if isinstance(item, Custom):
            return item.build(self)
        if isinstance(item, Switch):
            return self._switch(item)
        if isinstance(item, Spin):
            return self._spin(item)
        if isinstance(item, Choice):
            return self._choice(item)
        if isinstance(item, Button):
            row = Adw.ActionRow(title=item.title, subtitle=item.subtitle, activatable=True)
            btn = Gtk.Button(label=item.label, valign=Gtk.Align.CENTER)
            if item.style:
                btn.add_css_class(f"{item.style}-action")
            act = lambda *_a: self._safe(item.action)  # noqa: E731
            btn.connect("clicked", act)
            row.connect("activated", act)
            row.add_suffix(btn)
            return row
        if isinstance(item, Info):
            row = Adw.ActionRow(title=item.title)
            row.add_suffix(Gtk.Label(label=item.value(), selectable=True, ellipsize=Pango.EllipsizeMode.MIDDLE,
                                     css_classes=["dim-label"], xalign=1))
            return row
        raise TypeError(f"unknown row type {type(item).__name__}")

    def _safe(self, fn, *args):
        try:
            fn(*args)
        except Exception as e:  # noqa: BLE001 - shown to the user
            traceback.print_exc()
            self.toast(str(e) or e.__class__.__name__, 6)

    def _switch(self, item):
        row = Adw.SwitchRow(title=item.title, subtitle=item.subtitle, active=bool(item.get()))
        row._sync = False

        def changed(r, _p):
            if r._sync:
                return
            value = r.get_active()

            def failed():
                r._sync = True
                r.set_active(not value)
                r._sync = False
            self._set(item, value, failed)
        row.connect("notify::active", changed)
        return row

    def _spin(self, item):
        adj = Gtk.Adjustment(lower=item.low, upper=item.high, step_increment=item.step,
                             page_increment=item.step * 5, value=item.get())
        row = Adw.SpinRow(title=item.title, subtitle=item.subtitle, adjustment=adj, digits=item.digits)
        pending = {"id": 0}

        def changed(_a):
            # Wait until the value settles: holding + must not run 20 commands.
            if pending["id"]:
                GLib.source_remove(pending["id"])

            def fire():
                pending["id"] = 0
                self._set(item, adj.get_value(), None)
                return False
            pending["id"] = GLib.timeout_add(450, fire)
        adj.connect("value-changed", changed)
        return row

    def _choice(self, item):
        options = list(item.options() if callable(item.options) else item.options)
        current = str(item.get())
        values = [str(v) for v, _ in options]
        if current not in values:  # set by hand to something not in the list
            options.append((current, f"Custom ({current})"))
            values.append(current)
        row = Adw.ComboRow(title=item.title, subtitle=item.subtitle,
                           model=Gtk.StringList.new([label for _, label in options]))
        if len(options) > 15 and hasattr(row, "set_enable_search"):   # libadwaita >= 1.4
            row.set_expression(Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
            row.set_enable_search(True)
        row.set_selected(values.index(current))
        row._sync = False
        row._last = row.get_selected()

        def changed(r, _p):
            if r._sync:
                return
            previous, r._last = r._last, r.get_selected()

            def failed():
                r._sync = True
                r.set_selected(previous)
                r._last = previous
                r._sync = False
            self._set(item, values[r.get_selected()], failed)
        row.connect("notify::selected", changed)
        return row

    def _set(self, item, value, failed):
        def done_fail():
            if failed:
                failed()
        def run():
            try:
                item.set(value)
            except Exception as e:  # noqa: BLE001 - shown to the user
                traceback.print_exc()
                msg = f"{item.title}: {e}" if str(e) else f"{item.title}: could not change it"
                GLib.idle_add(lambda: (self.toast(msg, 6), done_fail(), False)[2])
        threading.Thread(target=run, daemon=True).start()

    # ── search ─────────────────────────────────────────────────────────────
    def _on_search(self, entry):
        text = entry.get_text().strip().lower()
        if not text:
            row = self.sidebar.get_selected_row()
            if row is not None:
                self.split.set_content(self._pages[row.page_id])
            return
        words = text.split()
        prefs = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=f'Results for "{entry.get_text().strip()}"')
        found = 0
        for page, item, widget in self._rows:
            hay = " ".join((item.title, item.subtitle, item.keywords, page.title)).lower()
            if all(w in hay for w in words):
                res = Adw.ActionRow(title=GLib.markup_escape_text(item.title),
                                    subtitle=GLib.markup_escape_text(f"{page.title}  ·  {item.subtitle}".rstrip(" ·")),
                                    activatable=True)
                res.add_prefix(Gtk.Image(icon_name=page.icon))
                res.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
                res.connect("activated", lambda _r, p=page, w=widget: self._jump(p, w))
                group.add(res)
                found += 1
        if found:
            prefs.add(group)
            content = prefs
        else:
            content = Adw.StatusPage(icon_name="edit-find-symbolic", title="Nothing found",
                                     description="Try another word, like “dark”, “gaps” or “battery”.")
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        view.set_content(content)
        self.split.set_content(Adw.NavigationPage(title="Search", child=view))
        self.split.set_show_content(True)

    def _jump(self, page, widget):
        self.search.set_text("")
        self.open_page(page.id)
        GLib.idle_add(lambda: (widget.grab_focus(), False)[1])

    def _on_key(self, _ctrl, keyval, _code, state):
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if ctrl and keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self.search.grab_focus()
            return True
        if ctrl and keyval in (Gdk.KEY_w, Gdk.KEY_q):
            self.close()
            return True
        return False


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        if args and args[0] in ("-h", "--help"):
            cmdline.print_literal(__doc__.split("\n\n", 1)[1] + "\nPages: " +
                                  " ".join(p.id for p in PAGES) + "\n")
            return 0
        if self.win is None:
            self.win = Window(self)
        page = args[0] if args else None
        if not (page and self.win.open_page(page)):
            if self.win.sidebar.get_selected_row() is None:
                self.win.open_page(PAGES[0].id)
            if page:
                self.win.toast(f"No page called “{page}”")
        self.win.present()
        return 0


def main():
    return App().run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
