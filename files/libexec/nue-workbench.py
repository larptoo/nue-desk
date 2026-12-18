#!/usr/bin/python3 -I
"""the nue desktop's directory window, manual, run dialog and desktop controls."""
import hashlib
import json
import os
from pathlib import Path
from queue import Empty
import random
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from runpy import run_path
import tempfile
from xml.etree import ElementTree

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, GtkLayerShell as Layer, Pango
try:
    gi.require_version("GioUnix", "2.0")
    from gi.repository.GioUnix import DesktopAppInfo
except (ImportError, ValueError):
    DesktopAppInfo = Gio.DesktopAppInfo

SELF = "/usr/local/bin/nue-workbench"
SHARE = Path("/usr/local/share/nue")
ICONS = SHARE / "period-icons"
COLORS = run_path("/usr/local/libexec/nue-themes.py")
PROJECTS = run_path("/usr/local/libexec/nue-projects.py")
RESULTS = run_path("/usr/local/libexec/nue-results.py")["Results"]
DIRECTORIES = run_path("/usr/local/libexec/nue-directory.py")
COLORWAYS = COLORS["catalog"]()
WALLPAPERS = COLORS["WALLPAPERS"]
TERMINAL_COLORS = json.loads(COLORS["DATA"].read_text(encoding="utf-8"))["terminal"]
appearance_preferences = COLORS["settings"](COLORWAYS)
colorway = appearance_preferences["colorway"]
frame_style = appearance_preferences["frame_style"]
PREFERENCES = COLORS["PREFERENCES"]
APPS = {
    "terminal": ["foot"],
    "files": [SELF, "files"],
    "system": [SELF, "files", "/"],
    "projects": [SELF, "projects"],
    "manual": [SELF, "manual"],
    "vm": ["foot", "-a", "nue-vm", "-T", "vm", "nue-vm"],
    "tools": ["foot", "-a", "nue-tools", "-T", "tools", "nue-tools"],
    "settings": [SELF, "settings"],
    "colorways": [SELF, "settings"],
    "shortcuts": [SELF, "run"],
    "status": ["foot", "-a", "nue-status", "-T", "status", "sh", "-c",
               "nue-status; printf '\npress enter to close '; read -r answer"],
    "fetch": ["foot", "-a", "nue-fetch", "-T", "fetch", "sh", "-c", "fetch; printf '\npress enter to close '; read -r answer"],
}
for name in ("vm", "tools"):
    if not shutil.which(APPS[name][-1]):   # the desktop installed on another gentoo has no nue guest tools
        del APPS[name]
ALIASES = {"colorways", "shortcuts"}   # icons saved by older versions still open something useful
LISTED = ("terminal", "files", "settings")   # the rest of nue lives in the main menu and still opens from icons
# helpers that come along with other packages. search still finds them
HIDDEN = {"foot", "footclient", "foot-server", "cups", "assistant", "designer", "linguist", "qdbusviewer",
          "avahi-discover", "bssh", "bvnc", "xterm", "uxterm", "lstopo", "qv4l2", "qvidcap", "gcr-viewer",
          "gcr-prompter", "display-im6.q16", "display-im7.q16", "jconsole", "policytool", "java", "openjdk-java"}
APP_ICONS = {"terminal": "terminal", "files": "directory", "system": "disk", "projects": "directory",
             "manual": "manual", "vm": "vm", "tools": "inspect", "settings": "refresh", "colorways": "refresh",
             "status": "device", "fetch": "device", "shortcuts": "link"}
CSS = """
* { font: @font_px "Nue Std", "Spleen 8x16", monospace; color: @ink; border-radius: 0;
    background-image: none; box-shadow: none; text-shadow: none;
    outline-color: @ink; outline-style: dotted; outline-width: 1px; }
*:selected { outline-color: @selection_ink; }
window, dialog, menu, menubar, menuitem, #strip, scrollbar { background-color: @chrome; }
window.background:not(.popup):not(#surface):not(#strip) > * { border: 2px solid @frame; margin: 2px; }
#surface { background-color: @field; }
#strip { background-color: @bar; }
#strip label, #strip button label { color: @bar_ink; }
button, treeview.view header button {
    background-color: @chrome; border: @control_px solid @frame; padding: 0 6px; min-height: 16px; }
button:hover { border-color: @ink; }
button:focus { outline: 1px dotted @ink; outline-offset: -3px; }
button#chosen:focus { outline-color: @selection_ink; }
button:active, button#chosen { background-color: @selection; border-color: @selection; }
button:active label, button#chosen label { color: @selection_ink; }
button#option { background-color: transparent; border-color: transparent; padding: 0 4px; }
button#option label { color: @link; text-decoration-line: underline; }
button#option:hover { border-color: @link; }
button:disabled label { color: @shadow; }
#heading { color: @heading; }
#field-label, #note { color: @ink; }
menu { border: 2px solid @frame; }
menubar { border-bottom: 2px solid @frame; }
menuitem { padding: 0 10px; }
menuitem:hover, menuitem:hover label { background-color: @selection; color: @selection_ink; }
tooltip { background-color: @paper; border: 2px solid @frame; }
tooltip label { color: @text; }
entry, treeview.view, iconview.view, textview text, list, row, flowbox, flowboxchild {
    background-color: @paper; color: @text; }
entry { border: 2px solid @frame; min-height: 16px; padding: 0 4px; caret-color: @text; }
entry:focus { border-color: @ink; }
#inset { border: 2px solid @frame; }
#directory-toolbar { padding: 2px 4px; border-bottom: 2px solid @frame; }
#directory-toolbar button { border: 1px solid @chrome; padding: 0 6px; }
#directory-toolbar button:hover { border-color: @frame; }
#location { padding: 2px 4px; }
#places { background-color: @chrome; border: 2px solid @frame; padding: 6px; }
#place-title { color: @heading; }
#places button { padding: 0 4px; }
scrollbar trough { background-color: @stipple; border: 1px solid @frame; }
scrollbar slider { background-color: @frame; border: 1px solid @ink; min-width: 10px; min-height: 16px; }
treeview.view:selected, iconview.view:selected, row:selected, row:selected label,
flowboxchild:selected, flowboxchild:selected label { background-color: @selection; color: @selection_ink; }
flowboxchild { padding: 4px; }
#status { background-color: @chrome; border-top: 2px solid @frame; padding: 0 3px; }
#app-label { font-size: @small_px; }
#desk-icon { background-color: transparent; border: 1px solid transparent; padding: 2px; }
#desk-icon label { font-size: @small_px; color: @desk_ink; background-color: @field; padding: 0 1px; }
#desk-icon:hover { border-color: @desk_ink; }
#desk-icon:focus { outline: 1px dotted @desk_ink; outline-offset: 0; }
#desk-icon:focus label { color: @field; background-color: @desk_ink; }
"""


def style(app):
    provider = Gtk.CssProvider()
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, 800)
    # gtk takes its cursor from its own settings, not the environment labwc and foot read
    toolkit = Gtk.Settings.get_default()
    if os.environ.get("XCURSOR_SIZE", "").isdigit():
        toolkit.set_property("gtk-cursor-theme-size", int(os.environ["XCURSOR_SIZE"]))

    app.nue_hooks = []

    def reload(*_):
        global colorway, frame_style
        settings = COLORS["settings"](COLORWAYS)
        colorway = settings["colorway"]
        frame_style = settings["frame_style"]
        size = font_px(settings)
        css = CSS.replace("@font_px", f"{size}px").replace("@small_px", f"{max(8, size // 2)}px")
        css = COLORS["style_colors"](css, COLORWAYS[colorway], frame_style)
        provider.load_from_data(css.encode())
        if toolkit.get_property("gtk-cursor-theme-name") != settings["cursor_theme"]:
            toolkit.set_property("gtk-cursor-theme-name", settings["cursor_theme"])
        for window in app.get_windows():
            window.queue_draw()
        for hook in list(app.nue_hooks):
            hook(settings)

    reload()
    preferences = COLORS["preference"]().parent
    preferences.mkdir(mode=0o700, parents=True, exist_ok=True)
    monitor = Gio.File.new_for_path(str(preferences)).monitor_directory(
        Gio.FileMonitorFlags.WATCH_MOVES, None)
    monitor.connect("changed", reload)
    app.nue_theme_monitor = monitor


def start(argv, env=None):
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, start_new_session=True, env=env)


def project_folder():
    folder = os.environ.get("NUE_PROJECT_DIR")
    return Path(folder) if folder else None


def button(label, callback):
    control = Gtk.Button.new_with_mnemonic(label) if "_" in label else Gtk.Button(label=label)
    control.connect("clicked", lambda *_: callback())
    return control


PREVIEW = 104, 60   # a palette or picture tile in settings, in pixels


def preview_tile(palette, picture=None):
    """a small desktop: the picture, cropped to fill, or the desktop color. with a palette, its status line and
    one window on top: frame, title strip, paper and lines of text in the palette's own colors."""
    area = Gtk.DrawingArea()
    area.set_size_request(*PREVIEW)
    source = None
    if picture:
        try:
            _, width, height = GdkPixbuf.Pixbuf.get_file_info(str(picture))
            scale = max(PREVIEW[0] / width, PREVIEW[1] / height)
            source = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(picture), max(1, round(width * scale)),
                                                              max(1, round(height * scale)), False)
        except (GLib.Error, TypeError, ZeroDivisionError):
            source = None

    def draw(_, pen):
        if source:
            Gdk.cairo_set_source_pixbuf(pen, source, (PREVIEW[0] - source.get_width()) / 2,
                                        (PREVIEW[1] - source.get_height()) / 2)
            pen.paint()
        elif palette:
            pen.set_source_rgb(*(part / 255 for part in rgb(palette["field"])))
            pen.paint()
        if not palette:
            return
        for role, x, y, width, height in (("bar", 0, 0, PREVIEW[0], 5), ("frame", 18, 13, 68, 40),
                                          ("chrome", 20, 15, 64, 7), ("paper", 20, 22, 64, 29),
                                          ("text", 24, 26, 36, 2), ("text", 24, 31, 48, 2), ("heading", 24, 36, 26, 2),
                                          ("link", 24, 41, 30, 2)):
            pen.set_source_rgb(*(part / 255 for part in rgb(palette[role])))
            pen.rectangle(x, y, width, height)
            pen.fill()

    area.connect("draw", draw)
    return area


def tile_button(label, picture, callback):
    """a preview tile with its name below. the name is also what a screen reader says."""
    control = Gtk.Button()
    stack = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    stack.pack_start(picture, False, False, 0)
    stack.pack_start(Gtk.Label(label=label), False, False, 0)
    control.add(stack)
    control.connect("clicked", lambda *_: callback())
    control.get_accessible().set_name(label)
    return control


def icon(name, size):
    return Gtk.Image.new_from_pixbuf(file_pixbuf(name, size))


def icon_button(label, image, callback, size, vertical=False):
    control = Gtk.Button(tooltip_text=label)
    control.get_accessible().set_name(label)
    line = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=3)
    picture = image if isinstance(image, Gtk.Widget) else icon(image, size)
    picture.set_size_request(size, size)
    line.add(picture)
    line.add(Gtk.Label(label=label))
    control.add(line)
    control.connect("clicked", lambda *_: callback())
    return control


def static_text(text, left=True):
    label = Gtk.Label(label=text)
    label.set_xalign(0 if left else 1)
    return label


def text_view(text, wrap=True):
    view = Gtk.TextView(
        editable=False, cursor_visible=False, monospace=True,
        wrap_mode=Gtk.WrapMode.WORD_CHAR if wrap else Gtk.WrapMode.NONE,
        top_margin=7, bottom_margin=7,
        left_margin=9, right_margin=9,
    )
    view.get_buffer().set_text(text)
    return view


def inset(widget):
    scroll = Gtk.ScrolledWindow()
    scroll.set_name("inset")
    scroll.set_overlay_scrolling(False)
    scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.ALWAYS)
    scroll.add(widget)
    return scroll


def export_destination(window, name):
    chooser = Gtk.FileChooserDialog(title="export text", transient_for=window, action=Gtk.FileChooserAction.SAVE)
    chooser.add_buttons("cancel", Gtk.ResponseType.CANCEL, "continue", Gtk.ResponseType.ACCEPT)
    chooser.set_current_name(name)
    response = chooser.run()
    filename = chooser.get_filename()
    chooser.destroy()
    return filename if response == Gtk.ResponseType.ACCEPT else None


def menu_items(menu, entries):
    for title, action in entries:
        if title is None:
            item = Gtk.SeparatorMenuItem()
        else:
            item = Gtk.MenuItem.new_with_mnemonic(title)
            item.connect("activate", lambda _, callback=action: callback())
        menu.append(item)
    menu.show_all()


def render_name(name):
    """show control bytes as text and retain the real path separately."""
    return "".join(char if char.isprintable() else f"\\u{ord(char):04x}" for char in name)


def compare_directory_rows(model, left, right, _data=None):
    def key(row):
        name, kind, path = model.get(row, 0, 1, 4)
        return kind != "dir", name.casefold(), path.name

    first, second = key(left), key(right)
    return (first > second) - (first < second)


class Directory:
    def __init__(self, app, initial):
        self.app = app
        self.path = Path.home()
        self.show_hidden = False
        self.summary = ""
        self.mode = "catalog"
        self.history = []
        self.history_index = -1
        self.loader = DIRECTORIES["DirectoryLoader"]()
        self.request = None
        self.poll_id = 0
        self.skipped = 0
        self.anchor = None
        self.previous_selection = None
        self.pattern = ""
        self.complete = False
        self.summary_detail = ""
        self.window = Gtk.ApplicationWindow(application=app, default_width=690, default_height=470)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.window.add(body)
        menu_bar = Gtk.MenuBar()
        for title, entries in (
            ("_file", [("_inspect selection", self.inspect), ("inspect and _save", lambda: self.inspect(save=True)),
                       ("saved _results", self.show_results), ("project _note", self.edit_note),
                       ("inspection _limits", self.inspect_limits),
                       (None, None), ("pre_view text", self.preview), ("proper_ties", self.properties),
                       ("_export text", self.export_text),
                       (None, None), ("_close          ctrl+w", self.window.close)]),
            ("_edit", [("copy _path", self.copy_path), ("_location…     ctrl+l", self.focus_address),
                       ("_filter names   ctrl+f", self.open_filter)]),
            ("_view", [("_details        ctrl+1", lambda: self.switch_view("catalog")),
                       ("_icons          ctrl+2", lambda: self.switch_view("icons")),
                       (None, None), ("_hidden files   ctrl+h", self.toggle_hidden),
                       ("_refresh        f5", self.refresh)]),
            ("_go", [("_back           alt+left", lambda: self.travel(-1)),
                     ("_forward        alt+right", lambda: self.travel(1)),
                     ("_up             alt+up", self.parent), (None, None),
                     ("_home           alt+home", lambda: self.browse(Path.home())),
                     ("_system", lambda: self.browse(Path("/")))]),
            ("_help", [("field _manual", lambda: start(APPS["manual"])),
                       ("_keys", self.show_keys)]),
        ):
            item, popup = Gtk.MenuItem.new_with_mnemonic(title), Gtk.Menu()
            menu_items(popup, entries)
            item.set_submenu(popup)
            menu_bar.append(item)
        body.pack_start(menu_bar, False, False, 0)
        toolbar = Gtk.Box(spacing=1)
        toolbar.set_name("directory-toolbar")
        self.back = icon_button("back", "back", lambda: self.travel(-1), 16)
        self.forward = icon_button("forward", "forward", lambda: self.travel(1), 16)
        for control in (
            self.back, self.forward, icon_button("up", "up", self.parent, 16), None,
            icon_button("home", "home", lambda: self.browse(Path.home()), 16),
            icon_button("refresh", "refresh", self.refresh, 16), None,
            icon_button("inspect", "inspect", self.inspect, 16),
        ):
            if control is None:
                control = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL, margin=3)
            toolbar.pack_start(control, False, False, 0)
        body.pack_start(toolbar, False, False, 0)
        controls = Gtk.Box(spacing=5)
        controls.set_name("location")
        location = Gtk.Label(label="_location", use_underline=True)
        controls.pack_start(location, False, False, 0)
        self.address = Gtk.Entry()
        location.set_mnemonic_widget(self.address)
        self.address.get_accessible().set_name("directory path")
        self.address.connect("activate", self.open_address)
        controls.pack_start(self.address, True, True, 0)
        self.view_mode = Gtk.ComboBoxText()
        self.view_mode.append("icons", "as icons")
        self.view_mode.append("catalog", "as details")
        self.view_mode.get_accessible().set_name("directory view")
        controls.pack_end(self.view_mode, False, False, 0)
        body.pack_start(controls, False, False, 0)
        self.filter = Gtk.SearchEntry(placeholder_text="filter file names")
        self.filter.set_no_show_all(True)
        self.filter.connect("search-changed", self.filter_changed)
        body.pack_start(self.filter, False, False, 0)
        self.rows = Gtk.ListStore(str, str, str, str, object, GdkPixbuf.Pixbuf, GdkPixbuf.Pixbuf)
        self.rows.set_sort_func(0, compare_directory_rows)
        self.rows.set_sort_column_id(0, Gtk.SortType.ASCENDING)
        self.display = self.rows.filter_new()
        self.display.set_visible_func(lambda model, row, _data=None: self.pattern in model[row][0].casefold(), None)
        self.file_icons = {
            kind: (
                file_pixbuf("directory-small" if kind == "dir" else image, 17),
                file_pixbuf(image, 40)
            )
            for kind, image in (("dir", "directory"), ("file", "document"),
                                ("link", "link"), ("device", "device"))
        }
        self.list = Gtk.TreeView(model=self.display, enable_search=True, search_column=0)
        for col, (title, width) in enumerate((("name", 150), ("type", 54), ("bytes", 72), ("modified", 110))):
            cell = Gtk.CellRendererText()
            if col == 2:
                cell.set_property("xalign", 1)
            column = Gtk.TreeViewColumn(title)
            if col == 0:
                emblem = Gtk.CellRendererPixbuf(xpad=4)
                column.pack_start(emblem, False)
                column.add_attribute(emblem, "pixbuf", 5)
            column.pack_start(cell, True)
            column.add_attribute(cell, "text", col)
            column.set_min_width(width)
            column.set_resizable(True)
            column.set_expand(col == 0)
            self.list.append_column(column)
        self.list.connect("row-activated", lambda _, row, _column: self.open_selected(row))
        self.list.get_selection().connect("changed", self.update_selection)
        self.icons = Gtk.IconView(model=self.display, pixbuf_column=6, text_column=0, item_width=76,
                                  row_spacing=5, column_spacing=4, margin=9)
        self.icons.connect("item-activated", lambda _, row: self.open_selected(row))
        self.icons.connect("selection-changed", self.update_selection)
        self.views = Gtk.Stack()
        self.views.add_named(inset(self.list), "catalog")
        self.views.add_named(inset(self.icons), "icons")
        contents = Gtk.Box(spacing=2, border_width=2)
        places = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, width_request=131)
        places.set_name("places")
        self.place_title = static_text("")
        self.place_title.set_name("place-title")
        self.place_title.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.place_info = static_text("")
        self.place_info.set_line_wrap(True)
        places.pack_start(icon("directory", 54), False, False, 3)
        places.pack_start(self.place_title, False, False, 2)
        places.pack_start(self.place_info, False, False, 3)
        places.pack_start(Gtk.Separator(), False, False, 4)
        for name, image, destination in (("home", "home", Path.home()), ("system", "disk", Path("/"))):
            control = icon_button(name, image, lambda path=destination: self.browse(path), 18)
            places.pack_start(control, False, False, 0)
        contents.pack_start(places, False, False, 0)
        contents.pack_start(self.views, True, True, 0)
        body.pack_start(contents, True, True, 0)
        self.status = static_text("")
        self.status.set_name("status")
        body.pack_end(self.status, False, False, 0)
        self.window.connect("key-press-event", self.key)
        self.window.connect("destroy", self.close)
        self.browse(initial)
        self.window.show_all()
        self.switch_view("icons")
        self.view_mode.connect("changed", self.set_view_from_combo)

    def set_view_from_combo(self, combo):
        mode = combo.get_active_id()
        if mode is not None and mode != self.mode:
            self.switch_view(mode)

    def active_view(self):
        return self.list if self.mode == "catalog" else self.icons

    def switch_view(self, mode):
        selected = self.selected_path()
        anchor = self.visible_path()
        self.mode = mode
        self.views.set_visible_child_name(mode)
        if self.view_mode.get_active_id() != mode:
            self.view_mode.set_active_id(mode)
        if selected is not None:
            self.set_cursor(selected)
        if anchor is not None:
            self.scroll_to(anchor)
        self.active_view().grab_focus()
        self.update_selection(None)

    def key(self, _, event):
        if event.keyval == Gdk.KEY_Escape and self.filter.is_focus():
            self.filter.set_text("")
            self.filter_changed(self.filter)
            self.filter.hide()
            self.active_view().grab_focus()
            return True
        if event.keyval == Gdk.KEY_Escape and self.request is not None:
            self.loader.cancel()
            GLib.source_remove(self.poll_id)
            self.finish_poll()
            self.address.set_text(render_name(str(self.path)))
            self.update_summary("listing canceled")
            return True
        if event.state & Gdk.ModifierType.MOD1_MASK:
            if event.keyval in (Gdk.KEY_Left, Gdk.KEY_Right):
                self.travel(-1 if event.keyval == Gdk.KEY_Left else 1)
                return True
            if event.keyval == Gdk.KEY_Up:
                self.parent()
                return True
            if event.keyval == Gdk.KEY_Home:
                self.browse(Path.home())
                return True
        if event.keyval == Gdk.KEY_F5:
            self.refresh()
            return True
        if event.state & Gdk.ModifierType.CONTROL_MASK:
            if event.keyval == Gdk.KEY_l:
                self.focus_address()
                return True
            if event.keyval == Gdk.KEY_h:
                self.toggle_hidden()
                return True
            if event.keyval == Gdk.KEY_w:
                self.window.close()
                return True
            if event.keyval == Gdk.KEY_i:
                self.inspect()
                return True
            if event.keyval == Gdk.KEY_f:
                self.open_filter()
                return True
            if event.keyval in (Gdk.KEY_1, Gdk.KEY_2):
                self.switch_view("catalog" if event.keyval == Gdk.KEY_1 else "icons")
                return True
        if event.keyval == Gdk.KEY_BackSpace and self.active_view().is_focus():
            self.parent()
            return True
        return False

    def focus_address(self):
        self.address.grab_focus()
        self.address.select_region(0, -1)

    def show_keys(self):
        window = Gtk.ApplicationWindow(application=self.app, title="files — keys", default_width=470,
                                       default_height=300, transient_for=self.window)
        window.add(inset(text_view(FILE_KEYS)))
        window.show_all()

    def open_filter(self):
        self.filter.show()
        self.filter.grab_focus()
        self.filter.select_region(0, -1)

    def filter_changed(self, entry):
        pattern = entry.get_text().casefold()
        if pattern == self.pattern:
            return
        selected = self.selection()
        keep = selected[4] if selected is not None else None
        self.pattern = pattern
        self.display.refilter()
        if keep is not None and self.selection() is None:
            for row in self.display:
                if row[4] == keep:
                    self.set_cursor(row.path)
                    break
        self.update_summary(self.summary_detail)

    def toggle_hidden(self):
        self.show_hidden = not self.show_hidden
        self.refresh()

    def refresh(self):
        self.browse(self.path, remember=False)

    def parent(self):
        self.browse(self.path.parent)

    def open_address(self, widget):
        try:
            path = Path(widget.get_text()).expanduser()
        except RuntimeError as error:
            self.status.set_text(render_name(str(error)))
            return
        self.browse(self.path / path)
        self.active_view().grab_focus()

    def travel(self, step):
        index = self.target_index() + step
        if 0 <= index < len(self.history):
            self.browse(self.history[index], remember=False, history_index=index)

    def target_index(self):
        if self.request is not None and self.request[2] is not None:
            return self.request[2]
        return self.history_index

    def update_history_controls(self):
        index = self.target_index()
        self.back.set_sensitive(index > 0)
        self.forward.set_sensitive(index + 1 < len(self.history))

    def browse(self, path, remember=True, history_index=None):
        self.request = self.loader.start(path, self.show_hidden), remember, history_index
        self.status.set_text("opening " + render_name(str(path)))
        self.update_history_controls()
        if not self.poll_id:
            self.poll_id = GLib.timeout_add(25, self.poll_directory)

    def begin_listing(self, path, remember, history_index):
        self.anchor = self.previous_selection = None
        if path == self.path:
            anchor, selected = self.visible_path(), self.selection()
            self.anchor = self.display[anchor][4] if anchor is not None else None
            self.previous_selection = selected[4] if selected is not None else None
        self.path = path
        if history_index is not None:
            self.history_index = history_index
        elif remember and (not self.history or self.history[self.history_index] != path):
            self.history = [*self.history[:self.history_index + 1], path][-80:]
            self.history_index = len(self.history) - 1
        self.update_history_controls()
        self.rows.clear()
        self.complete = False
        self.skipped = 0
        self.address.set_text(render_name(str(path)))
        self.window.set_title(f"files — {render_name(str(path))}")
        self.place_title.set_text(render_name(path.name) or "system")
        self.update_summary("reading directory")

    def display_entries(self, entries):
        for name, kind, size, stamp, path in entries:
            row = self.rows.append((render_name(name), kind, size, stamp, path, *self.file_icons[kind]))
            if path == self.anchor:
                visible = self.display.convert_child_path_to_path(self.rows.get_path(row))
                if visible is not None:
                    self.scroll_to(visible)
                self.anchor = None
            if path == self.previous_selection:
                if self.selection() is None:
                    visible = self.display.convert_child_path_to_path(self.rows.get_path(row))
                    if visible is not None:
                        self.set_cursor(visible)
                self.previous_selection = None
        self.update_summary("reading directory")

    def update_summary(self, detail):
        self.summary_detail = detail
        count = "1 entry" if len(self.rows) == 1 else f"{len(self.rows):,} entries"
        parts = [count]
        sidebar = count
        if self.pattern:
            scope = "in folder" if self.complete else "in loaded entries"
            matches = f"{len(self.display):,} matches {scope}"
            parts.append(matches)
            sidebar += "\n" + matches
        if self.skipped:
            parts.append(f"{self.skipped} skipped")
        parts.append(detail)
        self.summary = "   ·   ".join(parts)
        self.place_info.set_text(sidebar)
        self.update_selection(None)

    def poll_directory(self):
        job, remember, history_index = self.request
        for _ in range(3):
            try:
                event, payload = job.events.get_nowait()
            except Empty:
                break
            if event == "start":
                self.begin_listing(payload, remember, history_index)
            elif event == "entries":
                self.display_entries(payload)
            elif event == "complete":
                self.skipped = payload
                self.complete = True
                self.update_summary("checking free space")
            elif event == "space":
                self.update_summary(payload)
                return self.finish_poll()
            else:
                self.address.set_text(render_name(str(self.path)))
                self.status.set_text(render_name(payload))
                return self.finish_poll()
        return True

    def finish_poll(self):
        self.poll_id = 0
        self.request = None
        self.update_history_controls()
        return False

    def close(self, _window):
        self.loader.close()
        if self.poll_id:
            GLib.source_remove(self.poll_id)

    def set_cursor(self, path):
        if self.mode == "catalog":
            self.list.set_cursor(path, None, False)
        else:
            self.icons.set_cursor(path, None, False)
            self.icons.select_path(path)

    def scroll_to(self, path):
        if self.mode == "catalog":
            self.list.scroll_to_cell(path, None, True, 0, 0)
        else:
            self.icons.scroll_to_path(path, True, 0, 0)

    def visible_path(self):
        visible = self.active_view().get_visible_range()
        return visible[-2] if visible else None

    def selected_path(self):
        if self.mode == "icons":
            selected = self.icons.get_selected_items()
            return selected[0] if selected else None
        model, selected = self.list.get_selection().get_selected()
        return None if selected is None else model.get_path(selected)

    def selection(self):
        selected = self.selected_path()
        return None if selected is None else self.display[selected]

    def update_selection(self, _):
        row = self.selection()
        self.status.set_text(self.summary if row is None else
                             f"{row[0]}   ·   {row[1]}" + (f"   ·   {row[2]} bytes" if row[2] else ""))

    def open_selected(self, row):
        item = self.display[row]
        if item[1] == "dir":
            self.browse(item[4])
        elif item[1] == "file":
            self.inspect(item)
        else:
            self.status.set_text("only directories and regular files open here")

    def copy_path(self):
        row = self.selection()
        if row is None:
            self.status.set_text("select an entry to copy its path")
            return
        path = str(row[4])
        if not path.isprintable():
            self.status.set_text("path contains control bytes. see properties for its escaped form")
            return
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(path, -1)
        self.status.set_text("path copied")

    def properties(self):
        row = self.selection()
        if row is None:
            self.status.set_text("select an entry to view its properties")
            return
        name, kind, size, modified, path = (row[index] for index in range(5))
        types = {"dir": "directory", "file": "regular file", "link": "symbolic link", "device": "special file"}
        text = f"path      {render_name(str(path))}\ntype      {types[kind]}\nmodified  {modified}"
        if size:
            text += f"\nbytes     {size}"
        window = Gtk.ApplicationWindow(application=self.app, title=f"properties — {name}",
                                       default_width=490, default_height=185, transient_for=self.window)
        window.add(inset(text_view(text)))
        window.show_all()

    def preview(self):
        row = self.selection()
        if row is None or row[1] != "file":
            self.status.set_text("select a regular text file to preview")
            return
        window = Gtk.ApplicationWindow(application=self.app, title=f"text preview — {row[0]}",
                                       default_width=550, default_height=300, transient_for=self.window)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        window.add(body)
        status = static_text("read only   ·   preview up to 64 kib")
        body.pack_start(status, False, False, 3)
        view = text_view("reading text…")
        body.pack_start(inset(view), True, True, 0)
        window.show_all()

        def display(text, detail):
            view.get_buffer().set_text(text)
            status.set_text(detail)

        def read():
            try:
                text, truncated = DIRECTORIES["preview_text"](row[4])
                detail = "read only   ·   first 64 kib" if truncated else "read only"
            except (OSError, ValueError) as error:
                text = render_name(str(error))
                detail = "preview unavailable"
            GLib.idle_add(display, text, detail)

        threading.Thread(target=read, daemon=True).start()

    def show_results(self):
        if not os.environ.get("NUE_PROJECT_NAME"):
            self.status.set_text("open a project before viewing saved results")
            return
        start([SELF, "results"])

    def edit_note(self):
        if not os.environ.get("NUE_PROJECT_NAME"):
            self.status.set_text("open a project before editing its note")
            return
        start(["foot", "--hold", "-a", "nue-note", "nue-project", "notes"])

    def inspect_limits(self):
        start(["foot", "--hold", "-a", "nue-inspect", "nue-inspect", "--limits"])

    def inspect(self, row=None, save=False):
        if row is None:
            row = self.selection()
        if row is None or row[1] != "file":
            self.status.set_text("select a regular file to inspect")
            return
        if save and not os.environ.get("NUE_PROJECT_NAME"):
            self.status.set_text("open a project before saving an inspection")
            return
        window = Gtk.ApplicationWindow(application=self.app, title=f"inspect — {row[0]}",
                                       default_width=620, default_height=278)
        view = text_view("reading file metadata…", wrap=False)
        window.add(inset(view))
        window.show_all()

        def read():
            try:
                argv = ["/usr/local/bin/nue-inspect"]
                if save:
                    argv.append("--save")
                result = subprocess.run(
                    [*argv, "meta", str(row[4])],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, errors="replace", timeout=25,
                )
                output = result.stdout or f"inspection exited {result.returncode}"
                message = "sandbox copy\npath, timestamps and permissions describe this copy.\n\n" + output
            except (OSError, subprocess.TimeoutExpired) as error:
                message = render_name(str(error))
            GLib.idle_add(view.get_buffer().set_text, message)

        threading.Thread(target=read, daemon=True).start()

    def export_text(self):
        row = self.selection()
        if row is None or row[1] != "file":
            self.status.set_text("select a regular text file to export")
            return
        filename = export_destination(self.window, "nue-note.zip")
        if filename:
            start(["foot", "--hold", "-a", "nue-export", "nue-export", str(row[4]), filename])


FILE_KEYS = """arrows, home, end     move the selection
enter                 open a directory, inspect a regular file
backspace, alt+up     up to the parent directory
alt+left, alt+right   back and forward
alt+home              home directory
ctrl+l                type a location
ctrl+f                filter names, escape leaves the filter
ctrl+1, ctrl+2        details or icons
ctrl+h                show or hide hidden files
f5                    refresh
f10                   open the menu bar
tab                   move between places, location and the listing
ctrl+w                close this window
"""


def manual(app):
    window = Gtk.ApplicationWindow(application=app, title="field manual",
                                   default_width=960, default_height=535)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, border_width=6)
    window.add(body)
    guide = run_path("/usr/local/libexec/nue-guide.py")
    try:
        entries = guide["chapters"]()
    except (OSError, UnicodeError) as error:
        body.add(static_text(f"cannot read the local guide  {error}"))
        window.show_all()
        return
    query = Gtk.SearchEntry(placeholder_text="search the field manual")
    body.pack_start(query, False, False, 0)
    panes = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
    topics = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
    index = inset(topics)
    index.set_size_request(154, -1)
    index.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    text = text_view("")
    page = inset(text)
    page.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    panes.pack1(index, resize=False, shrink=False)
    panes.pack2(page, resize=True, shrink=False)
    panes.set_position(247)
    body.pack_start(panes, True, True, 0)
    count = static_text("")
    body.pack_start(count, False, False, 0)

    def select(_list, row):
        if row is not None:
            title, content = row.chapter
            text.get_buffer().set_text(f"{title}\n{'=' * len(title)}\n\n{content}")
            page.get_vadjustment().set_value(0)

    def refresh(*_):
        for row in topics.get_children():
            topics.remove(row)
        matches = guide["search"](entries, query.get_text())
        for chapter in matches:
            row = Gtk.ListBoxRow()
            row.chapter = chapter
            label = static_text(chapter[0])
            label.set_ellipsize(Pango.EllipsizeMode.END)
            row.add(label)
            topics.add(row)
        topics.show_all()
        count.set_text(f"{len(matches)} of {len(entries)} chapters   ctrl+f search")
        if matches:
            topics.select_row(topics.get_row_at_index(0))
        else:
            text.get_buffer().set_text("no chapters match. try a command name or a broader term.")

    def focus_search(_window, event):
        if event.state & Gdk.ModifierType.CONTROL_MASK and event.keyval == Gdk.KEY_f:
            query.grab_focus()
            query.select_region(0, -1)
            return True
        return False

    topics.connect("row-selected", select)
    topics.connect("row-activated", lambda *_: text.grab_focus())
    query.connect("search-changed", refresh)
    query.connect("activate", lambda *_: topics.grab_focus())
    window.connect("key-press-event", focus_search)
    refresh()
    window.show_all()
    query.grab_focus()


def projects(app):
    window = Gtk.ApplicationWindow(application=app, title="projects", default_width=500, default_height=245)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5, border_width=7)
    window.add(body)
    store = PROJECTS["Projects"]()
    status = static_text("")
    status.set_line_wrap(True)
    try:
        record = store.read()
    except (OSError, ValueError) as error:
        body.pack_start(status, True, True, 0)
        status.set_text(render_name(str(error)))
        window.show_all()
        return

    registered = record["projects"]
    names = sorted(registered, key=str.casefold)
    options = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
    for name in names:
        options.add(static_text(name))
    body.pack_start(inset(options), True, True, 0)
    body.pack_start(status, False, False, 0)

    def select(_list, row):
        if row is not None:
            status.set_text(render_name(registered[names[row.get_index()]]))

    def key(_, event):
        if event.keyval == Gdk.KEY_Escape:
            window.close()
            return True
        return False

    def open_project(_list, row):
        if row is None:
            return
        name = names[row.get_index()]
        stored = registered[name]
        try:
            folder = PROJECTS["existing_directory"](stored)
        except ValueError:
            chooser = Gtk.FileChooserDialog(title="choose a project folder for this session",
                                            transient_for=window, action=Gtk.FileChooserAction.SELECT_FOLDER)
            chooser.add_buttons("cancel", Gtk.ResponseType.CANCEL, "open", Gtk.ResponseType.ACCEPT)
            response = chooser.run()
            selected = chooser.get_filename()
            chooser.destroy()
            if response != Gtk.ResponseType.ACCEPT or not selected:
                return
            try:
                folder = PROJECTS["existing_directory"](selected)
            except ValueError as error:
                status.set_text(render_name(str(error)))
                return
        else:
            if record["resume"] and PROJECTS["profile"]() == "personal" and record["last"] != name:
                try:
                    store.remember(name, stored)
                except (OSError, ValueError) as error:
                    status.set_text(render_name(str(error)))
                    return
        environment = dict(os.environ, NUE_PROJECT_NAME=name, NUE_PROJECT_DIR=folder)
        start([SELF, "files", folder], env=environment)
        window.close()

    options.connect("row-selected", select)
    options.connect("row-activated", open_project)
    actions = Gtk.Box(spacing=5)
    actions.pack_end(button("close", window.close), False, False, 0)
    opener = button("open", lambda: open_project(options, options.get_selected_row()))
    opener.set_sensitive(bool(names))
    actions.pack_end(opener, False, False, 0)
    body.pack_end(actions, False, False, 0)
    window.connect("key-press-event", key)
    window.show_all()
    if names:
        options.select_row(options.get_row_at_index(0))
        options.get_row_at_index(0).grab_focus()
    else:
        status.set_text("add a project in the shell with nue-project add NAME DIRECTORY")


def project_results(app):
    window = Gtk.ApplicationWindow(application=app, title="saved results", default_width=760, default_height=410)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5, border_width=7)
    window.add(body)
    status = static_text("")
    body.pack_end(status, False, False, 0)
    try:
        name = PROJECTS["active_project"]()
        store = RESULTS(PROJECTS["project_data"](name))
        ids = store.list()
    except (OSError, ValueError) as error:
        status.set_text(render_name(str(error)))
        window.show_all()
        return
    window.set_title(f"saved results — {name}")
    field = Gtk.SearchEntry(placeholder_text="find in result")
    body.pack_start(field, False, False, 0)
    panes = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
    body.pack_start(panes, True, True, 0)
    options = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
    for ident in ids:
        options.add(static_text(ident))
    index = inset(options)
    index.set_size_request(205, -1)
    panes.pack1(index, False, False)
    view = text_view("select an inspection result", wrap=False)
    panes.pack2(inset(view), True, False)
    output = view.get_buffer()

    def show(_list, row):
        if row is None:
            return
        try:
            output.set_text(store.render(ids[row.get_index()]))
            status.set_text("")
        except (OSError, ValueError) as error:
            output.set_text("")
            status.set_text(render_name(str(error)))

    def find(_entry):
        text = field.get_text()
        if not text:
            return
        selection = output.get_selection_bounds()
        start_at = selection[1] if selection else output.get_start_iter()
        flags = Gtk.TextSearchFlags.CASE_INSENSITIVE
        found = start_at.forward_search(text, flags, None)
        if not found and selection:
            found = output.get_start_iter().forward_search(text, flags, None)
        if found:
            output.select_range(*found)
            view.scroll_to_iter(found[0], 0.05, False, 0, 0)
            status.set_text("")
        else:
            status.set_text("no match in this result")

    def export_selected():
        selected = options.get_selected_row()
        if selected is not None:
            filename = export_destination(window, "nue-result.zip")
            if filename:
                start(["foot", "--hold", "-a", "nue-export", "nue-project", "export", "--result",
                       ids[selected.get_index()], filename])

    actions = Gtk.Box(spacing=5)
    export_button = button("export selected", export_selected)
    export_button.set_sensitive(bool(ids))
    actions.pack_end(export_button, False, False, 0)
    body.pack_end(actions, False, False, 0)
    field.connect("activate", find)
    options.connect("row-selected", show)
    window.show_all()
    if ids:
        options.select_row(options.get_row_at_index(0))
        options.get_row_at_index(0).grab_focus()
    else:
        status.set_text("choose inspect and save from a project's file window")


def desk_label(title):
    return "".join(char for char in title if char.isprintable())[:40].strip() or "application"


def place_on_desktop(store, entry):
    """add one application to the desktop icons. the icon names the app, never a command."""
    icons = COLORS["settings"](COLORWAYS)["shortcuts"]
    if any(item["id"] == entry.id for item in icons):
        return f"{entry.title} is already on the desktop"
    try:
        store.set({"shortcuts": [*icons, {"id": entry.id, "label": desk_label(entry.title)}]})
    except (OSError, ValueError) as error:
        return render_name(str(error))
    return f"put {entry.title} on the desktop"


def launcher(app):
    """a short text list under a search line. enter opens, esc closes, ctrl+d or a right click puts it on the desktop."""
    window = Gtk.ApplicationWindow(application=app, title="MENU", default_width=280, default_height=300)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, border_width=4)
    window.add(body)
    find = Gtk.Entry(placeholder_text="search")
    find.get_accessible().set_name("search applications")
    body.pack_start(find, False, False, 0)
    rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
    rows.get_accessible().set_name("applications")
    scroller = inset(rows)
    scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    body.pack_start(scroller, True, True, 0)
    note = static_text("")   # only for errors and the put on desktop answer
    note.set_no_show_all(True)
    note.set_name("note")
    note.set_line_wrap(True)
    body.pack_start(note, False, False, 0)
    store = PREFERENCES["Preferences"](COLORWAYS)
    entries, every, shown = catalog(), catalog(everything=True), []

    def say(text):
        note.set_text(text)
        note.set_visible(bool(text))

    def chosen():
        row = rows.get_selected_row()
        return shown[row.get_index()] if row else None

    def launch(entry=None):
        entry = entry or chosen()
        if entry is None:
            return
        try:
            entry.run()
        except (GLib.Error, OSError) as error:
            say(render_name(str(error)))
            return
        window.close()

    def put(entry=None):
        entry = entry or chosen()
        say("select an application first" if entry is None else place_on_desktop(store, entry))

    def context(entry, event):
        menu = Gtk.Menu()
        menu_items(menu, [("_open", lambda: launch(entry)), ("put on _desktop", lambda: put(entry))])
        menu.attach_to_widget(window)
        menu.popup_at_pointer(event)
        return True

    def refresh(*_):
        for row in rows.get_children():
            rows.remove(row)
        text = find.get_text()
        listed = search(entries, text)   # the short list's matches first, then hidden ones
        shown[:] = listed + [entry for entry in search(every, text) if entry.id not in {e.id for e in listed}]
        for entry in shown:
            name = static_text(entry.title)
            name.set_ellipsize(Pango.EllipsizeMode.END)
            events = Gtk.EventBox()
            events.add(name)
            events.connect("button-press-event",
                           lambda _, event, e=entry: event.button == 3 and context(e, event))
            rows.add(events)
        rows.show_all()
        if shown:
            rows.select_row(rows.get_row_at_index(0))
        say("" if shown else "nothing matches")

    def key(_, event):
        control = event.state & Gdk.ModifierType.CONTROL_MASK
        if event.keyval == Gdk.KEY_Escape:
            window.close()
        elif control and event.keyval in (Gdk.KEY_d, Gdk.KEY_D):
            put()
        elif event.keyval in (Gdk.KEY_Down, Gdk.KEY_Up) and find.has_focus() and shown:
            # the arrows move the selection while typing stays in the search line
            row = rows.get_selected_row()
            index = (row.get_index() if row else 0) + (1 if event.keyval == Gdk.KEY_Down else -1)
            row = rows.get_row_at_index(max(0, min(index, len(shown) - 1)))
            rows.select_row(row)
            place = row.get_allocation()
            scroller.get_vadjustment().clamp_page(place.y, place.y + place.height)
        else:
            return False
        return True

    rows.connect("row-activated", lambda _, row: launch(shown[row.get_index()]))
    find.connect("changed", refresh)
    find.connect("activate", lambda *_: launch())
    window.connect("key-press-event", key)
    window.show_all()
    refresh()
    find.grab_focus()


class Entry:
    """one launch target: a nue built-in command or an installed desktop entry."""

    def __init__(self, ident, title, argv=None, info=None):
        self.id, self.title, self.argv, self.info = ident, title, argv, info

    @property
    def kind(self):
        return "nue" if self.info is None else "installed"

    def image(self, size):
        if self.info is None:
            return icon(APP_ICONS.get(self.id, "document"), size)
        gicon = self.info.get_icon()
        if gicon is None:
            return icon("document", size)
        picture = Gtk.Image.new_from_gicon(gicon, Gtk.IconSize.DIALOG)
        picture.set_pixel_size(size)
        return picture

    def run(self):
        if self.info is None:
            start(self.argv)
            return
        display = Gdk.Display.get_default()
        self.info.launch([], display.get_app_launch_context() if display else None)

    def command(self):
        return self.argv if self.info is None else [SELF, "launch", self.id]


def everyday(ident, title, terminal):
    """an installed app worth a place in the list: not a terminal program or a helper another package brought."""
    stem = ident.removesuffix(".desktop").casefold()
    return not (terminal or stem in HIDDEN or stem.rsplit(".", 1)[-1] in HIDDEN or title.startswith("Qt "))


def catalog(everything=False):
    """the one launch catalog behind the launcher, the desktop menu, desktop icons and the labwc menu:
    installed apps first, then nue's own. everything=True adds what the short list leaves out, for search."""
    entries = [Entry(name, name, argv=argv) for name, argv in APPS.items()
               if name not in ALIASES and (everything or name in LISTED)]
    installed = []
    for info in Gio.AppInfo.get_all():
        if (isinstance(info, DesktopAppInfo) and info.should_show() and info.get_id()
                and PREFERENCES["launcher"](info.get_id())
                and (everything or everyday(info.get_id(), info.get_display_name(), info.get_boolean("Terminal")))):
            installed.append(Entry(info.get_id(), info.get_display_name(), info=info))
    return sorted(installed, key=lambda entry: entry.title.casefold()) + entries


def find_entry(ident):
    if ident in APPS:
        return Entry(ident, ident, argv=APPS[ident])
    if not PREFERENCES["launcher"](ident):
        return None
    try:
        info = DesktopAppInfo.new(ident)
    except TypeError:
        info = None
    return Entry(ident, info.get_display_name(), info=info) if info is not None and info.should_show() else None


def search(entries, text):
    """local matching on names and ids, plus gio's own desktop entry search."""
    text = text.casefold().strip()
    if not text:
        return entries
    native = {ident for group in DesktopAppInfo.search(text) for ident in group}
    return [entry for entry in entries
            if text in entry.title.casefold() or text in entry.id.casefold() or entry.id in native]


def missing(app, ident, label=None):
    window = Gtk.ApplicationWindow(application=app, title="unavailable", default_width=440)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7, border_width=10)
    window.add(body)
    message = static_text(
        f"“{render_name(label or ident)}” cannot start.\n\n"
        f"the application {render_name(ident)} is no longer installed, or its desktop entry is hidden. "
        "the icon is kept. reinstall the application, or right click the icon and remove it.")
    message.set_line_wrap(True)
    message.set_max_width_chars(48)
    body.pack_start(message, True, True, 0)
    actions = Gtk.Box(spacing=5)
    close = button("_close", window.close)
    actions.pack_end(close, False, False, 0)
    actions.pack_end(button("open _launcher", lambda: (start([SELF, "run"]), window.close())), False, False, 0)
    body.pack_end(actions, False, False, 0)
    window.connect("key-press-event", lambda _, event: event.keyval == Gdk.KEY_Escape and (window.close() or True))
    window.show_all()
    close.grab_focus()


def launch_saved(app, ident, label=None):
    entry = find_entry(ident)
    if entry is None:
        missing(app, ident, label)
        return
    try:
        entry.run()
    except (GLib.Error, OSError) as error:
        missing(app, ident, f"{label or ident}: {error}")


def pipe_menu():
    """an openbox pipe menu for labwc, built from the same catalog."""
    menu = ElementTree.Element("openbox_pipe_menu")
    previous = None
    for entry in catalog():
        if previous is not None and previous != entry.kind:
            ElementTree.SubElement(menu, "separator")
        previous = entry.kind
        item = ElementTree.SubElement(menu, "item", {"label": entry.title})
        action = ElementTree.SubElement(item, "action", {"name": "Execute"})
        action.set("command", shlex.join(entry.command()))
    return ElementTree.tostring(menu, encoding="unicode")


def label_dialog(parent, current):
    dialog = Gtk.Dialog(title="rename icon", transient_for=parent, modal=True)
    dialog.add_buttons("_cancel", Gtk.ResponseType.CANCEL, "_rename", Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.OK)
    field = Gtk.Entry(text=current, activates_default=True, max_length=40)
    field.get_accessible().set_name("icon label")
    box = dialog.get_content_area()
    box.set_border_width(8)
    box.set_spacing(5)
    box.add(static_text("name shown under the icon"))
    box.add(field)
    dialog.show_all()
    while True:
        response = dialog.run()
        text = field.get_text().strip()
        if response != Gtk.ResponseType.OK or PREFERENCES["shortcut_label"](text):
            break
        field.grab_focus()
    dialog.destroy()
    return text if response == Gtk.ResponseType.OK else None


def file_pixbuf(name, size):
    return GdkPixbuf.Pixbuf.new_from_file_at_scale(str(ICONS / f"{name}.png"), size, size, True)


def toggle_monitor(app):
    """super+m. desk sees the change in settings.json and adds or removes the monitor bar."""
    store = PREFERENCES["Preferences"](COLORWAYS)
    try:
        store.set({"monitor_shown": not COLORS["settings"](COLORWAYS)["monitor_shown"]})
    except (OSError, ValueError) as error:
        print(f"nue: {error}", file=sys.stderr)


def toggle_game(app):
    """super+g. the desktop sees the change in settings.json and goes light or back."""
    store = PREFERENCES["Preferences"](COLORWAYS)
    try:
        store.set({"game_mode": not COLORS["settings"](COLORWAYS)["game_mode"]})
    except (OSError, ValueError) as error:
        print(f"nue: {error}", file=sys.stderr)


def game_mode(app):
    """while game mode is on, gamemode's performance settings (cpu governor, nvidia clocks), when installed.
    the desk and the panel drop the wallpaper and the task monitor themselves."""
    held = []

    def apply(values):
        if values["game_mode"] and not held and shutil.which("gamemoded"):
            # -r asks for game mode and holds it until this child is stopped
            held.append(subprocess.Popen(["gamemoded", "-r"], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        elif not values["game_mode"] and held:
            held.pop().terminate()

    app.nue_hooks.append(apply)
    app.connect("shutdown", lambda *_: held and held.pop().terminate())
    apply(COLORS["settings"](COLORWAYS))


def settings_window(app):
    """palette, wallpaper, task monitor and terminal size. every choice applies at once."""
    window = Gtk.ApplicationWindow(application=app, title="Settings", default_width=900, default_height=700)
    store = PREFERENCES["Preferences"](COLORWAYS)
    notes = json.loads(COLORS["DATA"].read_text(encoding="utf-8"))["notes"]
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, border_width=8)
    scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)   # the previews make it tall
    scroller.add(body)
    window.add(scroller)
    grid = Gtk.Grid(column_spacing=16, row_spacing=2)
    body.add(grid)
    for container in (body, grid):   # keyboard focus scrolls the window to the control it lands on
        container.set_focus_vadjustment(scroller.get_vadjustment())
    current = COLORS["settings"](COLORWAYS)
    groups, rows, names = {}, [0], {}
    status = static_text("")
    status.set_name("note")

    def place(widget, column=0, width=1):
        grid.attach(widget, column, rows[0], width, 1)

    def heading(text):
        label = static_text(text)
        label.set_name("heading")
        if rows[0]:
            rows[0] += 1
        place(label, 0, 2)
        rows[0] += 1

    def mark():
        for key, buttons in groups.items():
            for value, control in buttons.items():
                selected = current[key] == value
                control.set_name("chosen" if selected else "option")
                spoken = names.get((key, value), str(value))
                control.get_accessible().set_name(f"{spoken}, selected" if selected else spoken)
        note.set_text(notes.get(current["colorway"], ""))
        strip.queue_draw()
        picture.set_text(current["wallpaper"] or "none")
        size.set_text(f"Nue Std, {current['terminal_px']} px")

    def choose(key, value):
        try:
            if key == "colorway":
                COLORS["use"](value, COLORWAYS, remember=True)   # a picture palette also sets its picture
            else:
                changes = {key: value}
                if key == "wallpaper" and value and Path(value).parent == WALLPAPERS:
                    changes["wallpaper_filter"] = "original"   # the pictures are made to be seen as drawn
                store.set(changes)
                if key == "terminal_px":
                    COLORS["use"](current["colorway"], COLORWAYS)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            status.set_text(render_name(str(error)))
            return
        current.update(COLORS["settings"](COLORWAYS))
        mark()
        saved = str(PREFERENCES["config_dir"]() / "settings.json").replace(str(Path.home()), "~", 1)
        status.set_text(f"Applied. Saved in {saved}" if key != "cursor_theme" else
                        "Saved. nue's windows use it now, everything else after desk restarts")

    def line(title, key, values, labels=None, tiles=None):
        name = static_text(title)
        name.set_name("field-label")
        place(name)
        # wraps onto more rows when there are many, so fifteen palettes fit the window
        options = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=8,
                              column_spacing=4, row_spacing=2, homogeneous=False)
        groups[key] = {}
        for value in values:
            label = str((labels or {}).get(value, value))
            control = (tile_button(label, tiles(value), lambda k=key, v=value: choose(k, v)) if tiles
                       else button(label, lambda k=key, v=value: choose(k, v)))
            groups[key][value] = control
            names[key, value] = label
            options.add(control)
            control.get_parent().set_can_focus(False)   # one tab stop per choice: the button, not its slot
        place(options, 1)
        rows[0] += 1
        return options

    def step(direction):
        sizes = COLORS["TERMINAL_SIZES"]
        index = sizes.index(current["terminal_px"]) + direction
        if 0 <= index < len(sizes):
            choose("terminal_px", sizes[index])

    def pick_picture():
        chooser = Gtk.FileChooserDialog(title="choose a wallpaper", transient_for=window,
                                        action=Gtk.FileChooserAction.OPEN)
        chooser.add_buttons("_cancel", Gtk.ResponseType.CANCEL, "_choose", Gtk.ResponseType.ACCEPT)
        images = Gtk.FileFilter()
        images.set_name("pictures")
        images.add_pixbuf_formats()
        chooser.add_filter(images)
        if WALLPAPERS.is_dir():
            chooser.set_current_folder(str(WALLPAPERS))
        response, filename = chooser.run(), chooser.get_filename()
        chooser.destroy()
        if response == Gtk.ResponseType.ACCEPT and filename:
            choose("wallpaper", filename)

    heading("Colors")
    paired = {name: WALLPAPERS / f"{name}.jpg" for name in COLORWAYS if (WALLPAPERS / f"{name}.jpg").is_file()}
    line("Palette:", "colorway", list(COLORWAYS), tiles=lambda name: preview_tile(COLORWAYS[name], paired.get(name)))
    # the palette's sixteen colors, as the terminal and the colors filter use them
    strip = Gtk.DrawingArea(halign=Gtk.Align.START)
    strip.set_size_request(16 * 16, 12)

    def paint_swatches(_, pen):
        for index, color in enumerate(TERMINAL_COLORS[current["colorway"]]):
            pen.set_source_rgb(*(part / 255 for part in rgb(color)))
            pen.rectangle(index * 16, 0, 15, 12)
            pen.fill()

    strip.connect("draw", paint_swatches)
    strip.get_accessible().set_name("the palette's sixteen colors")
    place(strip, 1)
    rows[0] += 1
    note = static_text("")
    note.set_line_wrap(True)
    note.set_max_width_chars(56)
    place(note, 1)
    rows[0] += 1
    heading("Wallpaper")
    name = static_text("Picture:")
    name.set_name("field-label")
    place(name)
    picture = Gtk.Label(xalign=0, max_width_chars=40, ellipsize=Pango.EllipsizeMode.MIDDLE)
    place(picture, 1)
    rows[0] += 1
    picture_row = Gtk.Box(spacing=8)
    for label, callback in (("Choose…", pick_picture), ("None", lambda: choose("wallpaper", ""))):
        control = button(label, callback)
        control.set_name("option")
        picture_row.pack_start(control, False, False, 0)
    place(picture_row, 1)
    rows[0] += 1
    pictures = sorted(WALLPAPERS.glob("*.jpg")) if WALLPAPERS.is_dir() else []
    if pictures:
        line("Pictures:", "wallpaper", [str(path) for path in pictures], {str(path): path.stem for path in pictures},
             tiles=lambda path: preview_tile(None, path))
    choices = PREFERENCES["CHOICES"]
    line("Filter:", "wallpaper_filter", choices["wallpaper_filter"])
    line("Fit:", "wallpaper_fit", choices["wallpaper_fit"])
    line("Position:", "wallpaper_position", choices["wallpaper_position"])
    line("Area:", "wallpaper_area", choices["wallpaper_area"])
    line("Monitor:", "monitor", choices["monitor"])
    heading("Fonts and sizes")
    line("Scale:", "scale", choices["scale"])
    line("Cursor:", "cursor_theme", COLORS["cursor_themes"]())
    heading("Games")
    line("Game mode:", "game_mode", [False, True], {False: "off", True: "on (super+g)"})
    name = static_text("Terminal:")
    name.set_name("field-label")
    place(name)
    size_row = Gtk.Box(spacing=8)
    size = static_text("")
    size_row.pack_start(size, False, False, 0)
    for label, direction in (("Smaller", -1), ("Bigger", 1)):
        control = button(label, lambda d=direction: step(d))
        control.set_name("option")
        size_row.pack_start(control, False, False, 0)
    place(size_row, 1)
    rows[0] += 1
    body.pack_start(status, False, False, 6)
    hint = static_text("Arrows move   Enter chooses   Esc closes")
    hint.set_name("heading")
    body.pack_start(hint, False, False, 0)
    window.connect("key-press-event", lambda _, event: event.keyval == Gdk.KEY_Escape and (window.close() or True))
    window.show_all()
    mark()
    groups["colorway"][current["colorway"]].grab_focus()


def layer(win, name, level, edges):
    win.set_name(name)
    Layer.init_for_window(win)
    Layer.set_layer(win, level)
    Layer.set_namespace(win, f"nue-{name}")
    for edge in edges:
        Layer.set_anchor(win, edge, True)
    return win


def font_px(values):
    """nue std is drawn on an 8 pixel grid, so text is 8 pixels times the scale. auto doubles it on most screens."""
    if values["scale"] != "auto":
        return 8 * int(values["scale"])
    monitor = Gdk.Display.get_default().get_monitor(0)
    return 16 if monitor is None or monitor.get_geometry().height >= 600 else 8


def panel(app, settings):
    """waybar: the status line on top, the task buttons at the bottom, and the task monitor above them when shown."""
    waybar = shutil.which("waybar")
    if waybar is None:
        return False
    state = tempfile.TemporaryDirectory(prefix="nue-panel-", dir=os.environ["XDG_RUNTIME_DIR"])
    paths = Path(state.name)
    configuration, style_path = paths / "panel.json", paths / "panel.css"
    stylesheet = (SHARE / "panel.css").read_text(encoding="utf-8")

    def write(values):
        bars = json.loads((SHARE / "panel.json").read_text(encoding="utf-8"))
        # super+m shows the monitor. minimal keeps only the line beside the task buttons
        if not values["monitor_shown"] or values["monitor"] == "minimal" or values["game_mode"]:
            bars = [bar for bar in bars if bar["name"] != "monitor"]
        COLORS["write"](configuration, json.dumps(bars, ensure_ascii=False, indent=1))
        css = stylesheet.replace("@font_px", f"{font_px(values)}px")
        COLORS["write"](style_path, COLORS["style_colors"](css, COLORWAYS[values["colorway"]], values["frame_style"]))

    def fingerprint(values):
        return json.dumps([values[key] for key in ("colorway", "frame_style", "monitor", "monitor_shown", "scale", "game_mode")])

    applied = fingerprint(settings)
    try:
        write(settings)
        child = Gio.Subprocess.new([waybar, "-c", str(configuration), "-s", str(style_path)],
                                   Gio.SubprocessFlags.NONE)
    except (GLib.Error, OSError) as error:
        print(f"nue: panel could not start: {error}", file=sys.stderr)
        state.cleanup()
        return False

    def refresh(values):
        nonlocal applied
        if fingerprint(values) == applied:
            return
        try:
            write(values)
        except OSError as error:
            print(f"nue: panel could not be updated: {error}", file=sys.stderr)
            return
        applied = fingerprint(values)
        child.send_signal(signal.SIGUSR2)

    def exited(process, result):
        process.wait_finish(result)
        app.nue_hooks.remove(refresh)
        state.cleanup()
        fallback_panel(app, COLORS["settings"](COLORWAYS))

    def shutdown(*_):
        child.force_exit()
        state.cleanup()

    app.nue_hooks.append(refresh)
    child.wait_async(None, exited)
    app.connect("shutdown", shutdown)
    return True


def fallback_panel(app, settings):
    """a plain top strip when waybar is missing or exits: MENU, the clock and network status."""
    edge = Layer.Edge
    strip = layer(Gtk.ApplicationWindow(application=app), "strip", Layer.Layer.TOP,
                  (edge.TOP, edge.LEFT, edge.RIGHT))
    Layer.auto_exclusive_zone_enable(strip)
    controls = Gtk.Box(spacing=6)
    strip.add(controls)
    controls.pack_start(button("MENU", lambda: start([SELF, "run"])), False, False, 0)
    clock = static_text("")
    status = static_text("", left=False)

    def update():
        clock.set_text(time.strftime("%a %m/%d %H:%M:%S") if settings.get("clock", True) else "")
        return True

    def refresh_status():
        try:
            message = subprocess.run(["/usr/local/bin/nue-status", "--panel"], text=True,
                                     capture_output=True, timeout=1, check=True).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            message = "unknown"
        status.set_text(f"NET {message}")
        return True

    update()
    refresh_status()
    GLib.timeout_add_seconds(1, update)
    GLib.timeout_add_seconds(15, refresh_status)
    controls.pack_start(clock, False, False, 0)
    controls.pack_end(status, False, False, 4)
    strip.show_all()


def rgb(color):
    return tuple(int(color[index:index + 2], 16) for index in (1, 3, 5))


def filtered(pixbuf, mode, palette, sixteen):
    """repaint a picture in the palette. tones keeps three bands of lightness: the middle (the reference
    picture's blue) takes the desktop color, the light parts (its character) take the color drawn on the
    desktop and the dark lines take the shadow. lineart keeps edges as lines over two flat tones."""
    if mode == "original":
        return pixbuf
    width, height, stride, channels = (pixbuf.get_width(), pixbuf.get_height(), pixbuf.get_rowstride(),
                                       pixbuf.get_n_channels())
    data, out = pixbuf.get_pixels(), bytearray(width * height * 3)
    if mode == "tones":
        line, middle, light = (bytes(rgb(palette[role])) for role in ("shadow", "field", "desk_ink"))
        band = [line if gray < 70 else middle if gray < 185 else light for gray in range(256)]
        for y in range(height):
            row = y * stride
            for x in range(width):
                at = row + x * channels
                spot = (y * width + x) * 3
                out[spot:spot + 3] = band[(data[at] * 77 + data[at + 1] * 150 + data[at + 2] * 29) >> 8]
    elif mode == "colors":
        table, memo = [rgb(color) for color in sixteen], {}
        for y in range(height):
            row = y * stride
            for x in range(width):
                at = row + x * channels
                key = (data[at] >> 4, data[at + 1] >> 4, data[at + 2] >> 4)
                color = memo.get(key)
                if color is None:
                    r, g, b = (part * 17 for part in key)
                    color = memo[key] = bytes(min(table, key=lambda c: (c[0] - r) ** 2 + (c[1] - g) ** 2
                                                  + (c[2] - b) ** 2))
                spot = (y * width + x) * 3
                out[spot:spot + 3] = color
    else:
        gray = bytearray(width * height)
        for y in range(height):
            row = y * stride
            for x in range(width):
                at = row + x * channels
                gray[y * width + x] = (data[at] * 77 + data[at + 1] * 150 + data[at + 2] * 29) >> 8
        light, middle, line = bytes(rgb(palette["light"])), bytes(rgb(palette["field"])), bytes(rgb(palette["shadow"]))
        for y in range(height):
            for x in range(width):
                at = y * width + x
                left, right = gray[at - 1] if x else gray[at], gray[at + 1] if x + 1 < width else gray[at]
                up, down = gray[at - width] if y else gray[at], gray[at + width] if y + 1 < height else gray[at]
                edge = abs(right - left) + abs(down - up)
                out[at * 3:at * 3 + 3] = line if edge > 60 else middle if gray[at] < 85 else light
    return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(out)), GdkPixbuf.Colorspace.RGB, False, 8,
                                           width, height, width * 3)


def wallpaper(values, width, height):
    """the chosen picture, scaled, cropped to the screen and filtered. cached by everything it depends on."""
    path = Path(values["wallpaper"])
    info = path.stat()
    key = json.dumps([str(path), info.st_mtime_ns, info.st_size, width, height, values["colorway"],
                      *(values[name] for name in ("wallpaper_filter", "wallpaper_fit", "wallpaper_position"))])
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nue"
    target = cache / f"wallpaper-{hashlib.sha256(key.encode()).hexdigest()[:20]}.png"
    if target.is_file():
        return GdkPixbuf.Pixbuf.new_from_file(str(target))
    source = GdkPixbuf.Pixbuf.new_from_file(str(path)).apply_embedded_orientation()
    scale = (max if values["wallpaper_fit"] == "cover" else min)(width / source.get_width(),
                                                                 height / source.get_height())
    picture = source.scale_simple(max(1, round(source.get_width() * scale)),
                                  max(1, round(source.get_height() * scale)), GdkPixbuf.InterpType.BILINEAR)
    if picture.get_has_alpha():
        picture = picture.composite_color_simple(picture.get_width(), picture.get_height(),
                                                 GdkPixbuf.InterpType.NEAREST, 255, 8, 0xffffff, 0xffffff)
    shown_width, shown_height = min(width, picture.get_width()), min(height, picture.get_height())
    left = {"left": 0, "center": (picture.get_width() - shown_width) // 2,
            "right": picture.get_width() - shown_width}[values["wallpaper_position"]]
    picture = picture.new_subpixbuf(left, (picture.get_height() - shown_height) // 2,
                                    shown_width, shown_height).copy()
    data = json.loads(COLORS["DATA"].read_text(encoding="utf-8"))
    result = filtered(picture, values["wallpaper_filter"], COLORWAYS[values["colorway"]],
                      data["terminal"][values["colorway"]])
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    result.savev(str(target), "png", [], [])
    return result


class Desk:
    """the desktop: wallpaper, then one draggable icon per saved application, icon on top and name below."""

    GRID = 80

    def __init__(self, app, settings):
        edge = Layer.Edge
        self.app, self.values, self.shown, self.picture, self.loading = app, settings, None, None, None
        self.drag = None
        self.store = PREFERENCES["Preferences"](COLORWAYS)
        self.window = layer(Gtk.ApplicationWindow(application=app), "surface", Layer.Layer.BOTTOM,
                            (edge.TOP, edge.BOTTOM, edge.LEFT, edge.RIGHT))
        Layer.set_exclusive_zone(self.window, -1)
        if hasattr(Layer, "set_keyboard_mode"):
            Layer.set_keyboard_mode(self.window, Layer.KeyboardMode.ON_DEMAND)
        overlay = Gtk.Overlay()
        self.window.add(overlay)
        self.canvas = Gtk.DrawingArea()
        self.canvas.connect("draw", self.draw)
        self.canvas.connect("size-allocate", lambda *_: self.load_picture())
        overlay.add(self.canvas)
        # the icon layer covers the wallpaper, so clicks that miss every icon reach the window itself
        self.window.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.window.connect("button-press-event", self.pressed_ground)
        self.fixed = Gtk.Fixed()
        overlay.add_overlay(self.fixed)
        app.nue_hooks.append(self.refresh)
        self.refresh(settings)
        self.window.show_all()

    # wallpaper

    def load_picture(self):
        width, height = self.canvas.get_allocated_width(), self.canvas.get_allocated_height()
        top, bottom = self.insets()
        height -= top + bottom
        wanted = [self.values[key] for key in ("wallpaper", "wallpaper_filter", "wallpaper_fit",
                                               "wallpaper_position", "colorway", "game_mode")] + [width, height]
        if wanted == self.loading or width < 2:
            return
        self.loading = wanted
        if not self.values["wallpaper"] or self.values["game_mode"]:   # game mode frees the picture
            self.picture = None
            self.canvas.queue_draw()
            return
        values = dict(self.values)

        def work():
            try:
                result = wallpaper(values, width, height)
            except (GLib.Error, OSError, ValueError) as error:
                print(f"nue: wallpaper unavailable: {error}", file=sys.stderr)
                result = None
            GLib.idle_add(done, result)

        def done(result):
            if self.loading == wanted:
                self.picture = result
                self.canvas.queue_draw()
            return False

        threading.Thread(target=work, daemon=True).start()

    def insets(self):
        """free keeps the picture between the status line and the task line. screen uses all of it."""
        if self.values["wallpaper_area"] == "screen":
            return 0, 0
        size = font_px(self.values)
        return size + 2, size + 6

    def draw(self, widget, pen):
        palette = COLORWAYS[self.values["colorway"]]
        width, height = widget.get_allocated_width(), widget.get_allocated_height()
        pen.set_antialias(cairo.ANTIALIAS_NONE)
        pen.set_source_rgb(*(part / 255 for part in rgb(palette["field"])))
        pen.paint()
        if self.values["game_mode"]:   # one flat color, nothing else to draw
            return False
        if self.picture is not None:
            left = {"left": 0, "center": (width - self.picture.get_width()) // 2,
                    "right": width - self.picture.get_width()}[self.values["wallpaper_position"]]
            top, bottom = self.insets()
            Gdk.cairo_set_source_pixbuf(pen, self.picture, left,
                                        top + (height - top - bottom - self.picture.get_height()) // 2)
            pen.paint()
            return False
        # no picture: a row of clouds and a few stars, in the palette
        pen.set_source_rgb(*(part / 255 for part in rgb(palette["light"])))
        chance = random.Random(7)
        for _ in range(40):
            x, y, size = chance.randrange(width), chance.randrange(height // 3), chance.choice((2, 2, 4))
            pen.rectangle(x, 24 + y, size, size)
        pen.fill()
        base = height * 0.62
        for index in range(width // 46 + 2):
            radius = chance.randint(26, 54)
            pen.arc(index * 46, base + chance.randint(-12, 14), radius, 0, 6.2832)
            pen.fill()
        pen.rectangle(0, base, width, height - base)
        pen.fill()
        return False

    def pressed_ground(self, _widget, event):
        if event.button == 3:
            self.ground_menu(event)
            return True
        return False

    def ground_menu(self, event):
        menu = Gtk.Menu()
        entries = catalog()
        apps, placing = Gtk.Menu(), Gtk.Menu()
        menu_items(apps, [(entry.title.replace("_", "__"), lambda e=entry: e.run()) for entry in entries])
        menu_items(placing, [(entry.title.replace("_", "__"), lambda e=entry: self.say(place_on_desktop(self.store, e)))
                             for entry in entries])
        for title, submenu in (("_applications", apps), ("_put on desktop", placing)):
            item = Gtk.MenuItem.new_with_mnemonic(title)
            item.set_submenu(submenu)
            menu.append(item)
        menu_items(menu, [(None, None), ("_launcher…", lambda: start([SELF, "run"])),
                          ("_settings…", lambda: start(APPS["settings"])),
                          ("a_rrange icons", self.arrange), (None, None),
                          ("leave des_ktop", lambda: start(["labwc", "--exit"]))])
        menu.attach_to_widget(self.window)
        menu.popup_at_pointer(event)

    def say(self, message):
        print(f"nue: {message}", file=sys.stderr)

    # icons

    def refresh(self, values):
        self.values = values
        if values["shortcuts"] != self.shown:
            self.build(values["shortcuts"])
        self.load_picture()
        self.canvas.queue_draw()

    def spot(self, index, item):
        monitor = Gdk.Display.get_default().get_monitor(0)
        height = monitor.get_geometry().height if monitor else 600
        per_column = max(1, (height - 120) // self.GRID)
        return (item.get("x", 12 + (index // per_column) * self.GRID),
                item.get("y", 30 + (index % per_column) * self.GRID))

    def build(self, items):
        self.shown = [dict(item) for item in items]
        for child in self.fixed.get_children():
            child.destroy()
        for index, item in enumerate(self.shown):
            entry = find_entry(item["id"])
            label = item["label"] if entry else f"{item['label']} (missing)"
            control = Gtk.Button(relief=Gtk.ReliefStyle.NONE)
            control.set_name("desk-icon")
            control.get_accessible().set_name(label)
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            picture = entry.image(32) if entry else icon("document", 32)
            picture.set_halign(Gtk.Align.CENTER)
            tile.pack_start(picture, False, False, 0)
            # a fixed layout gives children their minimum size, so the label asks for its width outright
            name = Gtk.Label(label=label, width_chars=9, max_width_chars=9, wrap=True,
                             wrap_mode=Pango.WrapMode.WORD_CHAR, justify=Gtk.Justification.CENTER)
            tile.pack_start(name, False, False, 0)
            control.add(tile)
            control.add_events(Gdk.EventMask.BUTTON_MOTION_MASK)
            control.connect("button-press-event", self.pressed, index)
            control.connect("motion-notify-event", self.dragged, index)
            control.connect("button-release-event", self.released, index)
            control.connect("key-press-event", self.key, index)
            self.fixed.put(control, *self.spot(index, item))
        self.fixed.show_all()

    def open(self, index):
        item = self.shown[index]
        launch_saved(self.app, item["id"], item["label"])

    def save(self):
        try:
            self.store.set({"shortcuts": self.shown})
        except (OSError, ValueError) as error:
            self.say(str(error))

    def pressed(self, control, event, index):
        if event.button == 3:
            control.grab_focus()
            self.icon_menu(index, event)
            return True
        if event.button != 1:
            return False
        control.grab_focus()
        if event.type == Gdk.EventType._2BUTTON_PRESS:
            self.open(index)
            return True
        x, y = self.fixed.child_get(control, "x", "y")
        self.drag = {"from": (event.x_root, event.y_root), "origin": (x, y), "moved": False}
        return True

    def dragged(self, control, event, _index):
        drag = self.drag
        if not drag:
            return False
        dx, dy = event.x_root - drag["from"][0], event.y_root - drag["from"][1]
        if abs(dx) + abs(dy) > 3:
            drag["moved"] = True
        if drag["moved"]:
            width = self.window.get_allocated_width() - control.get_allocated_width()
            height = self.window.get_allocated_height() - control.get_allocated_height()
            self.fixed.move(control, int(min(max(drag["origin"][0] + dx, 0), max(width, 0))),
                            int(min(max(drag["origin"][1] + dy, 0), max(height, 0))))
        return True

    def released(self, control, _event, index):
        drag, self.drag = self.drag, None
        if drag and drag["moved"]:
            self.moved(control, index)
        return True

    def moved(self, control, index):
        x, y = self.fixed.child_get(control, "x", "y")
        self.shown[index].update(x=int(x), y=int(y))
        self.save()

    def key(self, control, event, index):
        control_held = event.state & Gdk.ModifierType.CONTROL_MASK
        steps = {Gdk.KEY_Left: (-8, 0), Gdk.KEY_Right: (8, 0), Gdk.KEY_Up: (0, -8), Gdk.KEY_Down: (0, 8)}
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            self.open(index)
        elif control_held and event.keyval in steps:
            x, y = self.fixed.child_get(control, "x", "y")
            dx, dy = steps[event.keyval]
            self.fixed.move(control, max(0, x + dx), max(0, y + dy))
            self.moved(control, index)
        elif event.keyval == Gdk.KEY_Menu or (event.keyval == Gdk.KEY_F10
                                               and event.state & Gdk.ModifierType.SHIFT_MASK):
            self.icon_menu(index)
        else:
            return False
        return True

    def icon_menu(self, index, event=None):
        menu = Gtk.Menu()
        menu_items(menu, [("_open", lambda: self.open(index)), ("re_name…", lambda: self.rename(index)),
                          ("_remove from desktop", lambda: self.remove(index))])
        menu.attach_to_widget(self.window)
        if event is None:
            menu.popup_at_widget(self.fixed.get_children()[index], Gdk.Gravity.SOUTH_WEST,
                                 Gdk.Gravity.NORTH_WEST, None)
        else:
            menu.popup_at_pointer(event)

    def rename(self, index):
        label = label_dialog(None, self.shown[index]["label"])
        if label:
            self.shown[index]["label"] = label
            self.save()
            self.build(self.shown)

    def remove(self, index):
        del self.shown[index]
        self.save()
        self.build(self.shown)

    def arrange(self):
        for item in self.shown:
            item.pop("x", None)
            item.pop("y", None)
        self.save()
        self.build(self.shown)


KEY_NAMES = {"W": "super", "S": "shift", "C": "ctrl", "A": "alt", "Return": "enter", "Escape": "esc",
             "slash": "/", "grave": "`", "Print": "print screen", "BackSpace": "backspace", "Tab": "tab", "space": "space",
             "XF86AudioRaiseVolume": "volume up key", "XF86AudioLowerVolume": "volume down key",
             "XF86AudioMute": "mute key", "XF86AudioMicMute": "mic mute key", "XF86AudioPlay": "play key",
             "XF86AudioPause": "pause key", "XF86AudioNext": "next track key", "XF86AudioPrev": "previous track key",
             "XF86AudioStop": "stop key", "XF86MonBrightnessUp": "brightness up key",
             "XF86MonBrightnessDown": "brightness down key"}
COMMANDS = {"foot": "terminal", f"{SELF} files": "files", "nue-workbench files": "files",
            "nue-workbench run": "launcher", "nue-workbench settings": "settings",
            "nue-workbench game": "game mode: on or off",
            "nue-panic": "panic: radios and network off, clipboard wiped, new mac, lock",
            "nue-workbench monitor": "task monitor", "nue-workbench keys": "this list of keys",
            "nue-workbench clips": "clipboard history", "nue-workbench wifi": "wifi networks",
            "nue-workbench bluetooth": "bluetooth devices",
            "nue-lock": "lock the screen",
            "nue-key browser": "web browser", "nue-key shot screen": "screenshot of the whole screen",
            "nue-key shot area": "screenshot of an area you drag", "nue-key volume up": "volume up",
            "nue-key volume down": "volume down", "nue-key volume mute": "mute or unmute",
            "nue-key volume mic": "mute or unmute the microphone", "nue-key brightness up": "brighter screen",
            "nue-key brightness down": "dimmer screen", "nue-key media play": "play or pause",
            "nue-key media next": "next track", "nue-key media previous": "previous track",
            "nue-key media stop": "stop playing"}
REGIONS = {"left-third": "the left third", "middle-third": "the middle third", "right-third": "the right third",
           "left-two-thirds": "the left two thirds", "right-two-thirds": "the right two thirds",
           "middle": "the middle of the screen"}
BUILT_IN = [("alt+tab", "next window"), ("super+drag", "move a window"),
            ("drag to an edge", "half the screen. a corner: a quarter. the top: maximized"),
            ("hold super, drag", "drop on a third or the middle of the screen")]


def labwc_rc():
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    for place in (config / "labwc", Path("/etc/skel/.config/labwc"), SHARE / "skel/.config/labwc"):
        if (place / "rc.xml").is_file():
            return place / "rc.xml"
    return None


def key_name(key):
    *mods, last = key.split("-")
    return "+".join([KEY_NAMES.get(mod, mod.lower()) for mod in mods] + [KEY_NAMES.get(last, last.lower())])


def key_meaning(action):
    """(group, words) for one labwc action."""
    name, get = action.get("name", ""), action.get
    if name == "Execute":
        command = " ".join(get("command", "").split())
        words = COMMANDS.get(command, f"run {command}")
        return ("system" if command.startswith(("nue-key", "nue-lock", "nue-panic")) and "browser" not in command
                else "programs"), words
    if name == "ForEach" and "nue-drop" in ElementTree.tostring(action, encoding="unicode"):
        return "programs", "drop-down terminal: show or hide"
    if name in ("GoToDesktop", "SendToDesktop"):
        to = get("to", "")
        place = {"right": "the next workspace", "left": "the previous workspace"}.get(to, f"workspace {to}")
        return "workspaces", ("go to " if name == "GoToDesktop" else "send the window to ") + place
    if name == "SnapToEdge":
        side = {"up": "top", "down": "bottom"}.get(get("direction", ""), get("direction", ""))
        return "windows", f"{side} half" + (", or a quarter" if get("combine") == "yes" else "")
    if name in ("SnapToRegion", "ToggleSnapToRegion"):
        return "windows", REGIONS.get(get("region", ""), get("region", ""))
    if name == "MoveRelative":
        x, y = int(get("x", "0")), int(get("y", "0"))
        return "windows", "move the window " + ("left" if x < 0 else "right" if x > 0 else "up" if y < 0 else "down")
    if name == "ResizeRelative":
        right, bottom = int(get("right", "0")), int(get("bottom", "0"))
        return "windows", "make the window " + ("narrower" if right < 0 else "wider" if right > 0
                                                 else "shorter" if bottom < 0 else "taller")
    if name == "ShowMenu":
        if get("menu") == "power-menu":
            return "system", "power: lock, suspend, leave, restart, shut down"
        return "windows", "the window menu" if get("menu") == "client-menu" else "the main menu"
    simple = {"Close": "close the window", "Iconify": "minimize the window", "ToggleMaximize": "maximize or restore",
              "ToggleFullscreen": "fullscreen or back", "UnSnap": "back to the size before snapping",
              "Exit": "leave the desktop", "NextWindow": "next window"}
    return ("system" if name == "Exit" else "windows"), simple.get(name, name.lower())


def key_list(path):
    """[(group, keys, words)] from rc.xml, in file order within each group."""
    groups = {"programs": [], "windows": [], "workspaces": [], "system": []}
    for bind in ElementTree.parse(path).getroot().iter("keybind"):
        actions = bind.findall("action")
        if actions:
            group, words = key_meaning(actions[0])
            groups[group].append((key_name(bind.get("key", "")), words))
    groups["built in"] = BUILT_IN
    return [(group, keys, words) for group, rows in groups.items() for keys, words in rows]


def keys_window(app):
    """every keyboard shortcut, read from the labwc config the desktop uses, so it never goes stale."""
    window = Gtk.ApplicationWindow(application=app, title="keys", default_width=980, default_height=600)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, border_width=6)
    window.add(body)
    path = labwc_rc()
    try:
        rows = key_list(path) if path else []
    except (OSError, ElementTree.ParseError) as error:
        rows, problem = [], f"cannot read {path}: {error}"
    else:
        problem = "" if path else "no labwc rc.xml found"
    width = max((len(keys) for _, keys, _ in rows), default=0) + 2
    lines, group = [], None
    for name, keys, words in rows:
        if name != group:
            lines += ["" if group else None, name.upper()]
            group = name
        lines.append(f"  {keys:<{width}}{words}")
    text = text_view("\n".join(line for line in lines if line is not None) or problem, wrap=False)
    page = inset(text)
    page.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    body.pack_start(page, True, True, 0)
    note = static_text(f"from {path}   esc closes" if path else problem)
    note.set_name("note")
    body.pack_start(note, False, False, 0)
    window.connect("key-press-event", lambda _, event: event.keyval == Gdk.KEY_Escape and (window.close() or True))
    window.show_all()
    text.grab_focus()


def clips_window(app):
    """clipboard history: enter copies the chosen text again, delete forgets it."""
    clips = run_path("/usr/local/libexec/nue-clips.py")
    window = Gtk.ApplicationWindow(application=app, title="clipboard", default_width=640, default_height=430)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, border_width=6)
    window.add(body)
    rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
    rows.get_accessible().set_name("copied text, newest first")
    body.pack_start(inset(rows), True, True, 0)
    note = static_text("")
    note.set_name("note")
    body.pack_start(note, False, False, 0)

    def chosen():
        row = rows.get_selected_row()
        return row.text if row else None

    def refresh():
        for row in rows.get_children():
            rows.remove(row)
        for text in clips["entries"]():
            first = text.strip().splitlines()[0]
            more = text.strip().count("\n")
            label = static_text((first[:76] + "…" if len(first) > 77 else first)
                                + (f"   (+{more} line{'s' if more > 1 else ''})" if more else ""))
            label.set_ellipsize(Pango.EllipsizeMode.END)
            row = Gtk.ListBoxRow()
            row.text = text
            row.add(label)
            rows.add(row)
        rows.show_all()
        if rows.get_row_at_index(0):
            rows.select_row(rows.get_row_at_index(0))
            rows.get_row_at_index(0).grab_focus()
        if not shutil.which("wl-paste"):
            note.set_text("install wl-clipboard to keep a history")
        else:
            note.set_text("enter copies   delete forgets   esc closes" if rows.get_children()
                          else "nothing copied yet this session")

    def copy(text=None):
        text = text or chosen()
        if text is None or not shutil.which("wl-copy"):
            return
        subprocess.run(["wl-copy"], input=text.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       check=False)
        window.close()

    def forget(text=None):
        text = text or chosen()
        if text is not None:
            clips["remove"](text)
            refresh()

    def key(_, event):
        if event.keyval == Gdk.KEY_Escape:
            window.close()
        elif event.keyval == Gdk.KEY_Delete:
            forget()
        else:
            return False
        return True

    actions = Gtk.Box(spacing=4)
    actions.pack_end(button("_cancel", window.close), False, False, 0)
    actions.pack_end(button("_copy", copy), False, False, 0)
    actions.pack_start(button("_forget", forget), False, False, 0)
    actions.pack_start(button("forget _all", lambda: (clips["clear"](), refresh())), False, False, 0)
    body.pack_end(actions, False, False, 0)
    rows.connect("row-activated", lambda _, row: copy(row.text))
    window.connect("key-press-event", key)
    window.show_all()
    refresh()


def wifi_networks(text):
    """networks from `nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list`: one per name, strongest first.
    nmcli escapes : and \\ inside fields with a backslash."""
    found = {}
    for line in text.splitlines():
        fields, field, escaped = [], "", False
        for char in line:
            if escaped:
                field, escaped = field + char, False
            elif char == "\\":
                escaped = True
            elif char == ":":
                fields, field = fields + [field], ""
            else:
                field += char
        fields.append(field)
        if len(fields) != 4 or not fields[1] or not fields[2].isdigit():
            continue
        used, name, signal, security = fields[0] == "*", fields[1], int(fields[2]), fields[3].strip()
        security = "" if security in ("", "--") else security
        if name not in found or used or signal > found[name][1]:
            found[name] = (used or found.get(name, (False,))[0], signal, security)
    return sorted(((name, *values) for name, values in found.items()), key=lambda item: (not item[1], -item[2], item[0]))


def wifi_window(app):
    """wifi networks through networkmanager: enter joins the chosen one, asking for its password when needed."""
    window = Gtk.ApplicationWindow(application=app, title="wifi", default_width=560, default_height=420)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, border_width=6)
    window.add(body)
    rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
    rows.get_accessible().set_name("wifi networks, strongest first")
    body.pack_start(inset(rows), True, True, 0)
    secret = Gtk.Entry(visibility=False, no_show_all=True)
    secret.get_accessible().set_name("password")
    body.pack_start(secret, False, False, 0)
    note = static_text("")
    note.set_name("note")
    body.pack_start(note, False, False, 0)
    nmcli = shutil.which("nmcli")
    busy = [False]

    def say(text):
        note.set_text(text)
        return False

    def refresh(rescan="auto"):
        for row in rows.get_children():
            rows.remove(row)
        if not nmcli:
            say("wifi here needs networkmanager (nmcli). nue itself stays offline.")
            return
        found = subprocess.run([nmcli, "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list",
                                "--rescan", rescan], capture_output=True, text=True, timeout=30, check=False)
        for name, used, signal, security in wifi_networks(found.stdout):
            label = static_text(f"{signal:>3}%  {name}   {'locked ' + security if security else 'open'}"
                                + ("   connected" if used else ""))
            label.set_ellipsize(Pango.EllipsizeMode.END)
            row = Gtk.ListBoxRow()
            row.network = (name, security)
            row.add(label)
            rows.add(row)
        rows.show_all()
        first = rows.get_row_at_index(0)
        if first:
            rows.select_row(first)
            first.grab_focus()
        say("enter joins   r scans again   esc closes" if first else
            (found.stderr.strip() or "no wifi networks found"))

    def saved(name):
        names = subprocess.run([nmcli, "-t", "-f", "NAME", "connection", "show"], capture_output=True, text=True,
                               timeout=10, check=False).stdout.splitlines()
        return name in names

    def finish(result, name):
        busy[0] = False
        if result.returncode == 0:
            secret.hide()
            refresh("no")
            say(f"joined {name}")
        else:
            say((result.stderr or result.stdout).strip().splitlines()[-1] if (result.stderr or result.stdout).strip()
                else f"could not join {name}")
        return False

    def join(*_):
        row = rows.get_selected_row()
        if busy[0] or not nmcli or row is None:
            return
        name, security = row.network
        password = secret.get_text()
        if security and not password and not saved(name):
            secret.set_placeholder_text(f"password for {name}")
            secret.show()
            secret.grab_focus()
            say(f"type the password for {name} and press enter")
            return
        busy[0] = True
        say(f"joining {name}…")

        def work():
            # the password goes through a private file, never the command line where other users could read it
            argv = [nmcli, "connection", "up", "id", name] if security and not password else \
                [nmcli, "device", "wifi", "connect", name]
            folder = tempfile.mkdtemp(dir=os.environ.get("XDG_RUNTIME_DIR") or None)
            try:
                if password:
                    keys = Path(folder) / "psk"
                    keys.write_text(f"802-11-wireless-security.psk:{password}\n", encoding="utf-8")
                    argv += ["passwd-file", str(keys)]
                result = subprocess.run(argv, capture_output=True, text=True, timeout=90, check=False)
            except (OSError, subprocess.SubprocessError) as error:
                result = subprocess.CompletedProcess(argv, 1, "", str(error))
            finally:
                shutil.rmtree(folder, ignore_errors=True)
            GLib.idle_add(finish, result, name)

        secret.set_text("")
        threading.Thread(target=work, daemon=True).start()

    def key(_, event):
        if event.keyval == Gdk.KEY_Escape:
            window.close()
        elif event.keyval in (Gdk.KEY_r, Gdk.KEY_R) and not secret.has_focus():
            refresh("yes")
        else:
            return False
        return True

    actions = Gtk.Box(spacing=4)
    actions.pack_end(button("_close", window.close), False, False, 0)
    actions.pack_end(button("_join", join), False, False, 0)
    actions.pack_start(button("scan _again", lambda: refresh("yes")), False, False, 0)
    body.pack_end(actions, False, False, 0)
    rows.connect("row-activated", join)
    secret.connect("activate", join)
    window.connect("key-press-event", key)
    window.show_all()
    refresh()


def bt_devices(known, paired, connected):
    """devices from three `bluetoothctl devices [Paired|Connected]` listings: (name, address, paired, connected),
    connected first, then paired, then by name. lines that are not a well formed device are skipped."""
    def parse(text):
        found = {}
        for line in text.splitlines():
            parts = line.split(" ", 2)
            if len(parts) >= 2 and parts[0] == "Device" and re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", parts[1]):
                found[parts[1]] = parts[2].strip() if len(parts) == 3 and parts[2].strip() else parts[1]
        return found
    names, paired, connected = parse(known), parse(paired), parse(connected)
    names = {**names, **paired, **connected}
    rows = [(name, address, address in paired, address in connected) for address, name in names.items()]
    return sorted(rows, key=lambda row: (not row[3], not row[2], row[0].casefold()))


def bluetooth_window(app):
    """bluetooth through bluetoothctl: enter connects or disconnects, pairing first when needed."""
    window = Gtk.ApplicationWindow(application=app, title="bluetooth", default_width=560, default_height=420)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, border_width=6)
    window.add(body)
    rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
    rows.get_accessible().set_name("bluetooth devices, connected first")
    body.pack_start(inset(rows), True, True, 0)
    note = static_text("")
    note.set_name("note")
    note.set_line_wrap(True)
    body.pack_start(note, False, False, 0)
    tool = shutil.which("bluetoothctl")
    busy = [False]

    def ctl(*args, timeout=20):
        try:
            return subprocess.run([tool, *args], capture_output=True, text=True, timeout=timeout, check=False)
        except (OSError, subprocess.SubprocessError) as error:
            return subprocess.CompletedProcess(args, 1, "", str(error))

    def powered():
        return "Powered: yes" in ctl("show", timeout=5).stdout

    def refresh(*_):
        for row in rows.get_children():
            rows.remove(row)
        if not tool:
            note.set_text("bluetooth here needs bluez (bluetoothctl) and its service running.")
            return False
        if not any(Path("/sys/class/bluetooth").glob("hci*")):
            note.set_text("no bluetooth adapter found.")
            return False
        if not powered():
            note.set_text("bluetooth is off. p turns it on   esc closes")
            return False
        listed = bt_devices(*(ctl("devices", *kind, timeout=5).stdout for kind in ((), ("Paired",), ("Connected",))))
        for name, address, paired, connected in listed:
            label = static_text(f"{name}   " + ("connected" if connected else "paired" if paired else "new"))
            label.set_ellipsize(Pango.EllipsizeMode.END)
            row = Gtk.ListBoxRow()
            row.device = (name, address, paired, connected)
            row.add(label)
            rows.add(row)
        rows.show_all()
        first = rows.get_row_at_index(0)
        if first:
            rows.select_row(first)
            first.grab_focus()
        note.set_text("enter connects or disconnects   s searches   delete forgets   p power   esc closes" if first
                      else "nothing paired yet. s searches for devices nearby for ten seconds")
        return False

    def work(words, *steps):
        """bluetoothctl steps in the background, stopping at the first that fails, then a fresh list."""
        if busy[0] or not tool:
            return
        busy[0] = True
        note.set_text(words)

        def run():
            result = None
            for step in steps:
                result = ctl(*step, timeout=40 if step[0] in ("pair", "connect", "--timeout") else 20)
                if result.returncode != 0:
                    break
            message = "" if result is None or result.returncode == 0 else \
                ((result.stdout + result.stderr).strip().splitlines() or ["it did not work"])[-1]

            def done():
                busy[0] = False
                refresh()
                if message:
                    note.set_text(message)
                return False
            GLib.idle_add(done)
        threading.Thread(target=run, daemon=True).start()

    def chosen():
        row = rows.get_selected_row()
        return row.device if row else None

    def toggle(*_):
        device = chosen()
        if device is None:
            return
        name, address, paired, connected = device
        if connected:
            work(f"disconnecting {name}…", ("disconnect", address))
        elif paired:
            work(f"connecting {name}…", ("connect", address))
        else:   # devices that ask for a code need bluetoothctl in a terminal
            work(f"pairing with {name}…", ("pair", address), ("trust", address), ("connect", address))

    def forget():
        device = chosen()
        if device is not None:
            work(f"forgetting {device[0]}…", ("remove", device[1]))

    def key(_, event):
        if event.keyval == Gdk.KEY_Escape:
            window.close()
        elif event.keyval in (Gdk.KEY_s, Gdk.KEY_S):
            work("searching for ten seconds…", ("--timeout", "10", "scan", "on"))
        elif event.keyval in (Gdk.KEY_p, Gdk.KEY_P):
            work("switching bluetooth…", ("power", "off" if tool and powered() else "on"))
        elif event.keyval == Gdk.KEY_Delete:
            forget()
        else:
            return False
        return True

    actions = Gtk.Box(spacing=4)
    actions.pack_end(button("_close", window.close), False, False, 0)
    actions.pack_end(button("c_onnect", toggle), False, False, 0)
    actions.pack_start(button("_search", lambda: work("searching for ten seconds…", ("--timeout", "10", "scan", "on"))),
                       False, False, 0)
    actions.pack_start(button("_forget", forget), False, False, 0)
    body.pack_end(actions, False, False, 0)
    rows.connect("row-activated", toggle)
    window.connect("key-press-event", key)
    window.show_all()
    note.set_text("looking…")
    GLib.idle_add(refresh)   # draw the window first: bluetoothctl can take a few seconds to answer


def desktop(app):
    settings = COLORS["settings"](COLORWAYS)
    # helpers that live as long as the session: lock after ten idle minutes and before sleep (a closed lid),
    # and the clipboard history behind super+v. each is skipped when its tool is not installed
    if shutil.which("swayidle"):
        start(["swayidle", "-w", "timeout", "600", "nue-lock", "before-sleep", "nue-lock"])
    if shutil.which("wl-paste"):
        start(["wl-paste", "--type", "text", "--watch", "/usr/local/libexec/nue-clips.py", "store"])
    Desk(app, settings)
    game_mode(app)
    if not panel(app, settings):
        fallback_panel(app, settings)
    if project_folder():
        start(APPS["files"])
    elif settings["show_manual"] and os.environ.get("NUE_PROJECT_QUIET") != "1":
        start(APPS["manual"])


def main():
    args = sys.argv[1:]
    task = args[0] if args else "files"
    tasks = {"desktop": desktop, "manual": manual, "run": launcher, "settings": settings_window,
             "monitor": toggle_monitor, "game": toggle_game, "keys": keys_window, "clips": clips_window, "wifi": wifi_window, "bluetooth": bluetooth_window,
             "appearance": settings_window, "projects": projects, "results": project_results}
    if task == "menu" and len(args) == 1:
        print(pipe_menu())
        return
    with_argument = {"files": 2, "launch": 2}
    if (task not in {*tasks, *with_argument} or len(args) > with_argument.get(task, 1)
            or (task == "launch" and len(args) != 2)):
        raise SystemExit("usage: nue-workbench desktop|files [directory]|launch ID|menu|manual|run|"
                         "settings|monitor|game|keys|clips|wifi|bluetooth|projects|results")
    app = Gtk.Application(application_id=f"systems.nue.{task}", flags=Gio.ApplicationFlags.NON_UNIQUE)

    def activate(application):
        style(application)
        if task == "files":
            initial = Path(args[1]).expanduser() if len(args) == 2 else (project_folder() or Path.home())
            Directory(application, initial)
        elif task == "launch":
            launch_saved(application, args[1])
        else:
            tasks[task](application)

    app.connect("activate", activate)
    raise SystemExit(app.run([]))


if __name__ == "__main__":
    main()
