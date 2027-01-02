# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Linux Mint 7 (Mint-Y) GTK3 + XApp (xapp.SettingsWidgets) helpers."""

import math
import os

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Atk, Gdk, Gio, GLib, Gtk, Pango

try:
    gi.require_version("XApp", "1.0")
    from gi.repository import XApp
    HAS_XAPP = True
except (ValueError, ImportError):
    XApp = None
    HAS_XAPP = False

import xapp.SettingsWidgets as Xs

from i18n import _, fmt_float

PRIVATE_ICON_DIR = "/usr/share/lmde-pi-settings/icons"

CUSTOM_CSS = b"""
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
.lmde-mono {
    font-family: monospace;
}
.lmde-pill-muted {
    background-color: alpha(@theme_fg_color, 0.08);
    color: alpha(@theme_fg_color, 0.72);
    border-radius: 4px;
    padding: 1px 7px;
    font-size: 0.82em;
    font-family: monospace;
}
.lmde-icon-danger {
    color: alpha(@theme_fg_color, 0.60);
    border-radius: 4px;
    padding: 4px;
}
.lmde-icon-danger:hover {
    color: @error_color;
    background-color: alpha(@error_color, 0.14);
}
.lmde-icon-danger:disabled {
    color: alpha(@theme_fg_color, 0.25);
    background-color: transparent;
}
"""


def init_theme_and_icons():
    icon_theme = Gtk.IconTheme.get_default()
    if icon_theme is not None and os.path.isdir(PRIVATE_ICON_DIR):
        icon_theme.append_search_path(PRIVATE_ICON_DIR)

    provider = Gtk.CssProvider()
    provider.load_from_data(CUSTOM_CSS)
    Gtk.Widget.get_default_direction()
    gdk_screen = Gdk.Screen.get_default()
    if gdk_screen is not None:
        Gtk.StyleContext.add_provider_for_screen(
            gdk_screen,
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )


def make_symbolic_icon(names, size=Gtk.IconSize.MENU):
    """Create a themed icon using fallback names verified for Debian 13 / Mint-Y."""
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
    """Centers content and clamps maximum width so rows never sprawl on 4K displays."""

    def __init__(self, max_width=740):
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
        alloc = Gdk.Rectangle()
        w = min(allocation.width, self._max_width)
        alloc.x = allocation.x + max(0, (allocation.width - w) // 2)
        alloc.y = allocation.y
        alloc.width = w
        alloc.height = allocation.height
        child.size_allocate(alloc)


def make_page():
    """Create a native xapp.SettingsWidgets.SettingsPage tuned for sidebar layouts."""
    page = Xs.SettingsPage()
    page.set_spacing(18)
    page.set_margin_left(20)
    page.set_margin_right(20)
    page.set_margin_top(16)
    page.set_margin_bottom(22)
    return page


def add_section(page, title=None, subtitle=None):
    """Wrapper around SettingsPage.add_section that XML-escapes '&' in Pango markup titles."""
    safe_title = GLib.markup_escape_text(title) if title else None
    return page.add_section(safe_title, subtitle)


def make_row(title, subtitle=None, control=None):
    """Create a native xapp.SettingsWidgets.SettingsWidget two-column preference row."""
    row = Xs.SettingsWidget()
    row.set_spacing(16)
    row.set_border_width(6)
    row.set_margin_left(12)
    row.set_margin_right(12)

    vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    vbox.set_valign(Gtk.Align.CENTER)

    title_lbl = Xs.SettingsLabel(title)
    title_lbl.set_max_width_chars(48)
    vbox.pack_start(title_lbl, False, False, 0)

    sub_lbl = None
    if subtitle:
        sub_lbl = Gtk.Label(label=subtitle, xalign=0.0)
        sub_lbl.get_style_context().add_class("dim-label")
        sub_lbl.set_line_wrap(True)
        sub_lbl.set_max_width_chars(56)
        vbox.pack_start(sub_lbl, False, False, 0)

    row.pack_start(vbox, True, True, 0)

    if control is not None:
        control.set_valign(Gtk.Align.CENTER)
        row.pack_end(control, False, False, 0)
        link_accessible(control, title_lbl, sub_lbl)

    return row, title_lbl, sub_lbl


def make_slider_row(title, subtitle, mini, maxi, step, unit, on_change, signed=False):
    """Create a native SettingsWidget row with a step-snapping Gtk.Scale + monospace readout."""
    ctrl_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    ctrl_box.set_valign(Gtk.Align.CENTER)

    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, mini, maxi, step)
    scale.set_draw_value(False)
    scale.set_size_request(165, -1)
    scale.set_increments(step, step * 2)

    val_lbl = Gtk.Label(xalign=1.0)
    val_lbl.set_width_chars(9)
    val_lbl.get_style_context().add_class("lmde-mono")
    apply_tabular_numerals(val_lbl)

    def _fmt(v):
        iv = int(round(v))
        prefix = "+" if (signed and iv > 0) else ""
        return f"{prefix}{iv} {unit}"

    def _on_change_value(_scale, _scroll, value):
        snapped = round(value / step) * step
        adj = scale.get_adjustment()
        snapped = max(adj.get_lower(), min(adj.get_upper(), snapped))
        if snapped != value:
            scale.set_value(snapped)
            return True
        return False

    def _on_value_changed(_scale):
        v = int(round(scale.get_value() / step) * step)
        val_lbl.set_text(_fmt(v))
        on_change(v)

    scale.connect("change-value", _on_change_value)
    scale.connect("value-changed", _on_value_changed)

    ctrl_box.pack_start(scale, False, False, 0)
    ctrl_box.pack_start(val_lbl, False, False, 0)

    row, title_lbl, sub_lbl = make_row(title, subtitle, control=ctrl_box)
    return row, scale, val_lbl, sub_lbl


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


class FanCurveWidget(Gtk.DrawingArea):
    """Theme-adaptive native Cairo 4-stage PWM fan curve visualizer."""

    def __init__(self):
        super().__init__()
        self.set_size_request(-1, 155)
        self.set_hexpand(True)
        self._temps = [50, 60, 68, 75]
        self._speeds = [29, 49, 69, 98]
        self._hyst = 5
        self._live_temp = None

    def set_curve(self, temps, speeds, hyst):
        self._temps = list(temps)
        self._speeds = list(speeds)
        self._hyst = int(hyst)
        self.queue_draw()

    def set_live_temp(self, temp_c):
        self._live_temp = temp_c
        self.queue_draw()

    def _lookup(self, ctx, name, fallback_rgba):
        ok, color = ctx.lookup_color(name)
        if ok:
            return (color.red, color.green, color.blue, color.alpha)
        return fallback_rgba

    def do_draw(self, cr):
        alloc = self.get_allocation()
        w = max(200, alloc.width)
        h = max(120, alloc.height)

        ctx = self.get_style_context()
        fg_c = ctx.get_color(Gtk.StateFlags.NORMAL)
        fg = (fg_c.red, fg_c.green, fg_c.blue)
        accent = self._lookup(ctx, "theme_selected_bg_color", (0.21, 0.66, 0.33, 1.0))
        warn = self._lookup(ctx, "warning_color", (0.90, 0.64, 0.24, 1.0))
        bg = self._lookup(ctx, "theme_base_color", (0.22, 0.22, 0.22, 1.0))

        pad_l, pad_r, pad_t, pad_b = 42.0, 14.0, 18.0, 24.0
        pw = w - pad_l - pad_r
        ph = h - pad_t - pad_b

        def x_of(t):
            return pad_l + (max(30.0, min(85.0, float(t))) - 30.0) / 55.0 * pw

        def y_of(s):
            return pad_t + ph - (max(0.0, min(100.0, float(s))) / 100.0) * ph

        cr.select_font_face("Sans", 0, 0)
        cr.set_font_size(11.0)

        # Horizontal grid + Y labels
        for s in (0, 25, 50, 75, 100):
            yy = round(y_of(s)) + 0.5
            cr.set_source_rgba(fg[0], fg[1], fg[2], 0.12)
            cr.set_line_width(1.0)
            cr.move_to(pad_l, yy)
            cr.line_to(w - pad_r, yy)
            cr.stroke()

            txt = f"{s}%"
            ext = cr.text_extents(txt)
            cr.set_source_rgba(fg[0], fg[1], fg[2], 0.62)
            cr.move_to(pad_l - 7.0 - ext.width, yy + ext.height / 2.0)
            cr.show_text(txt)

        # Vertical grid + X labels
        for t in (30, 40, 50, 60, 70, 80):
            xx = round(x_of(t)) + 0.5
            cr.set_source_rgba(fg[0], fg[1], fg[2], 0.10)
            cr.set_line_width(1.0)
            cr.move_to(xx, pad_t)
            cr.line_to(xx, h - pad_b)
            cr.stroke()

            txt = f"{t}°"
            ext = cr.text_extents(txt)
            cr.set_source_rgba(fg[0], fg[1], fg[2], 0.62)
            cr.move_to(xx - ext.width / 2.0, h - 6.0)
            cr.show_text(txt)

        # Top-right hysteresis label
        hyst_txt = _("Hysteresis: %(hyst)d °C") % {"hyst": self._hyst}
        ext_h = cr.text_extents(hyst_txt)
        cr.set_source_rgba(fg[0], fg[1], fg[2], 0.65)
        cr.move_to(w - pad_r - ext_h.width, 12.0)
        cr.show_text(hyst_txt)

        # Stepped curve points
        pts = [(x_of(30), y_of(0))]
        prev_s = 0
        for t, s in zip(self._temps, self._speeds):
            pts.append((x_of(t), y_of(prev_s)))
            pts.append((x_of(t), y_of(s)))
            prev_s = s
        pts.append((x_of(85), y_of(prev_s)))

        # Shaded fill under curve
        cr.new_path()
        cr.move_to(*pts[0])
        for px, py in pts[1:]:
            cr.line_to(px, py)
        cr.line_to(x_of(85), y_of(0))
        cr.line_to(x_of(30), y_of(0))
        cr.close_path()
        cr.set_source_rgba(accent[0], accent[1], accent[2], 0.16)
        cr.fill()

        # Curve stroke
        cr.new_path()
        cr.move_to(*pts[0])
        for px, py in pts[1:]:
            cr.line_to(px, py)
        cr.set_source_rgba(accent[0], accent[1], accent[2], 0.95)
        cr.set_line_width(2.2)
        cr.stroke()

        # Stage vertex dots
        for t, s in zip(self._temps, self._speeds):
            cx, cy = x_of(t), y_of(s)
            cr.arc(cx, cy, 3.6, 0, 2 * math.pi)
            cr.set_source_rgba(accent[0], accent[1], accent[2], 1.0)
            cr.fill_preserve()
            cr.set_source_rgba(bg[0], bg[1], bg[2], 1.0)
            cr.set_line_width(1.4)
            cr.stroke()

        # Live temperature vertical marker + dot
        if self._live_temp is not None:
            lt = float(self._live_temp)
            ls = 0
            for t, s in zip(self._temps, self._speeds):
                if lt >= t:
                    ls = s
            lx, ly = x_of(lt), y_of(ls)

            cr.save()
            cr.set_dash([3.0, 3.0])
            cr.set_source_rgba(warn[0], warn[1], warn[2], 0.85)
            cr.set_line_width(1.2)
            cr.move_to(lx, pad_t)
            cr.line_to(lx, h - pad_b)
            cr.stroke()
            cr.restore()

            cr.arc(lx, ly, 4.8, 0, 2 * math.pi)
            cr.set_source_rgba(warn[0], warn[1], warn[2], 1.0)
            cr.fill_preserve()
            cr.set_source_rgba(bg[0], bg[1], bg[2], 1.0)
            cr.set_line_width(1.5)
            cr.stroke()

            live_txt = f"{fmt_float(lt, 1)} °C"
            ext_l = cr.text_extents(live_txt)
            tx = lx + 6.0 if (lx + 8.0 + ext_l.width) < (w - pad_r) else lx - 6.0 - ext_l.width
            cr.set_source_rgba(warn[0], warn[1], warn[2], 1.0)
            cr.move_to(tx, pad_t + 11.0)
            cr.show_text(live_txt)

        return False
