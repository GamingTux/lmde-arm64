# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Linux Mint 7 (Mint-Y) GTK3/XApp widget helpers."""

import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Atk, Gio, GObject, Gtk, Pango

try:
    gi.require_version("XApp", "1.0")
    from gi.repository import XApp
    HAS_XAPP = True
except (ValueError, ImportError):
    XApp = None
    HAS_XAPP = False

PRIVATE_ICON_DIR = "/usr/share/lmde-pi-settings/icons"

CUSTOM_CSS = b"""
.lmde-section-title {
    font-weight: 700;
}
.lmde-card-value {
    font-size: 1.25em;
    font-weight: 700;
}
.lmde-pill-ok {
    background-color: alpha(@success_color, 0.16);
    color: @success_color;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 0.85em;
    font-weight: 600;
}
.lmde-pill-warn {
    background-color: alpha(@warning_color, 0.18);
    color: @warning_color;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 0.85em;
    font-weight: 600;
}
.lmde-pill-err {
    background-color: alpha(@error_color, 0.18);
    color: @error_color;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 0.85em;
    font-weight: 600;
}
.lmde-banner-ok {
    background-color: alpha(@success_color, 0.14);
    border: 1px solid alpha(@success_color, 0.45);
    border-radius: 6px;
    padding: 8px 12px;
}
.lmde-banner-warn {
    background-color: alpha(@warning_color, 0.15);
    border: 1px solid alpha(@warning_color, 0.50);
    border-radius: 6px;
    padding: 8px 12px;
}
.lmde-banner-err {
    background-color: alpha(@error_color, 0.15);
    border: 1px solid alpha(@error_color, 0.50);
    border-radius: 6px;
    padding: 8px 12px;
}
.lmde-sensor-tile {
    padding: 10px 12px;
    border-radius: 6px;
}
.lmde-row {
    padding: 10px 14px;
}
.lmde-mono {
    font-family: monospace;
}
"""


def init_theme_and_icons():
    icon_theme = Gtk.IconTheme.get_default()
    if icon_theme is not None and os.path.isdir(PRIVATE_ICON_DIR):
        icon_theme.append_search_path(PRIVATE_ICON_DIR)

    provider = Gtk.CssProvider()
    provider.load_from_data(CUSTOM_CSS)
    screen = Gtk.Widget.get_default_direction()  # ensure GTK initialized
    _ = screen
    from gi.repository import Gdk
    gdk_screen = Gdk.Screen.get_default()
    if gdk_screen is not None:
        Gtk.StyleContext.add_provider_for_screen(
            gdk_screen,
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )


def make_symbolic_icon(names, size=Gtk.IconSize.MENU):
    """Create a themed icon using fallback names verified for Debian 13 Adwaita/Mint-Y."""
    if isinstance(names, str):
        names = [names]
    gicon = Gio.ThemedIcon.new_from_names(names)
    return Gtk.Image.new_from_gicon(gicon, size)


def apply_tabular_numerals(label):
    attrs = Pango.AttrList()
    attrs.insert(Pango.attr_font_features_new("tnum=1"))
    label.set_attributes(attrs)


def link_accessible(widget, title_label, subtitle_label=None):
    """Wire ATK LABELLED_BY / DESCRIBED_BY so Orca announces full row context."""
    try:
        atk_w = widget.get_accessible()
        atk_t = title_label.get_accessible()
        if atk_w and atk_t:
            atk_w.add_relationship(Atk.RelationType.LABELLED_BY, atk_t)
        if subtitle_label is not None:
            atk_s = subtitle_label.get_accessible()
            if atk_w and atk_s:
                atk_w.add_relationship(Atk.RelationType.DESCRIBED_BY, atk_s)
    except Exception:
        pass


class ClampBox(Gtk.Bin):
    """Centers content and clamps maximum width (e.g. 700px) so rows never sprawl on 4K displays."""

    def __init__(self, max_width=700):
        super().__init__()
        self._max_width = max_width
        self.set_hexpand(True)

    def do_get_preferred_width(self):
        child = self.get_child()
        if child is None or not child.get_visible():
            return 0, 0
        min_w, nat_w = child.get_preferred_width()
        return min(min_w, self._max_width), min(nat_w, self._max_width)

    def do_get_preferred_height_for_width(self, width):
        child = self.get_child()
        if child is None or not child.get_visible():
            return 0, 0
        return child.get_preferred_height_for_width(min(width, self._max_width))

    def do_size_allocate(self, allocation):
        self.set_allocation(allocation)
        child = self.get_child()
        if child is None or not child.get_visible():
            return
        alloc = Gtk.Allocation()
        w = min(allocation.width, self._max_width)
        alloc.x = allocation.x + max(0, (allocation.width - w) // 2)
        alloc.y = allocation.y
        alloc.width = w
        alloc.height = allocation.height
        child.size_allocate(alloc)


class SettingsSection(Gtk.Box):
    """Mint-Y SettingsSection matching xapp.SettingsWidgets.SettingsSection."""

    def __init__(self, title, badge_text=None, badge_style="lmde-pill-ok"):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl = Gtk.Label(label=title, xalign=0.0)
        lbl.get_style_context().add_class("lmde-section-title")
        header.pack_start(lbl, True, True, 0)

        self.badge_label = None
        if badge_text:
            self.badge_label = Gtk.Label(label=badge_text)
            self.badge_label.get_style_context().add_class(badge_style)
            header.pack_end(self.badge_label, False, False, 0)

        self.pack_start(header, False, False, 0)

        self.frame = Gtk.Frame(shadow_type=Gtk.ShadowType.IN)
        self.frame.get_style_context().add_class("view")

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.set_header_func(self._separator_header, None)
        self.frame.add(self.listbox)
        self.pack_start(self.frame, False, False, 0)

    @staticmethod
    def _separator_header(row, before, _user_data):
        if before is not None:
            sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
            sep.show()
            row.set_header(sep)
        else:
            row.set_header(None)

    def add_row(self, widget):
        row = Gtk.ListBoxRow()
        row.set_activatable(False)
        row.set_selectable(False)
        row.add(widget)
        self.listbox.add(row)
        return row


def make_settings_row(title, subtitle=None, control=None):
    """Standard two-column Mint preference row with ATK accessibility wiring."""
    hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    hbox.get_style_context().add_class("lmde-row")

    vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    vbox.set_valign(Gtk.Align.CENTER)

    title_lbl = Gtk.Label(label=title, xalign=0.0)
    title_lbl.set_line_wrap(True)
    title_lbl.set_max_width_chars(52)
    vbox.pack_start(title_lbl, False, False, 0)

    sub_lbl = None
    if subtitle:
        sub_lbl = Gtk.Label(label=subtitle, xalign=0.0)
        sub_lbl.get_style_context().add_class("dim-label")
        sub_lbl.set_line_wrap(True)
        sub_lbl.set_max_width_chars(58)
        vbox.pack_start(sub_lbl, False, False, 0)

    hbox.pack_start(vbox, True, True, 0)

    if control is not None:
        control.set_valign(Gtk.Align.CENTER)
        hbox.pack_end(control, False, False, 0)
        link_accessible(control, title_lbl, sub_lbl)

    return hbox, title_lbl, sub_lbl


def make_linked_buttons(options, on_select):
    """Create a linked Mint-Y segmented button group returning (box, buttons_dict, set_active_fn)."""
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    box.get_style_context().add_class("linked")
    buttons = {}
    guard = {"busy": False}

    def _on_toggled(btn, key):
        if guard["busy"]:
            return
        if not btn.get_active():
            # Prevent unselecting the active radio button
            if not any(b.get_active() for b in buttons.values()):
                guard["busy"] = True
                btn.set_active(True)
                guard["busy"] = False
            return
        guard["busy"] = True
        for k, other in buttons.items():
            if k != key and other.get_active():
                other.set_active(False)
        guard["busy"] = False
        on_select(key)

    for key, label in options:
        btn = Gtk.ToggleButton(label=label)
        btn.connect("toggled", _on_toggled, key)
        box.pack_start(btn, False, False, 0)
        buttons[key] = btn

    def set_active(key):
        guard["busy"] = True
        for k, b in buttons.items():
            b.set_active(k == key)
        guard["busy"] = False

    return box, buttons, set_active
