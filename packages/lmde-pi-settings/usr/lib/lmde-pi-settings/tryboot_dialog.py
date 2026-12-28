# SPDX-License-Identifier: GPL-2.0-or-later
"""
60-second Pi 5 tryboot confirmation dialog.
Launched automatically on login when /proc/device-tree/chosen/bootloader/tryboot == 1.
If unconfirmed or discarded, triggers a clean normal reboot via logind so the Pi 5
SPI EEPROM automatically reverts to the untouched /boot/firmware/config.txt.
"""

import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from backend import call_helper, get_tryboot_managed_lines, request_logind_reboot
from i18n import _, init_i18n, ngettext
from widgets import HAS_XAPP, XApp, init_theme_and_icons


def run_tryboot_dialog():
    init_i18n()
    init_theme_and_icons()

    win_cls = XApp.GtkWindow if HAS_XAPP else Gtk.Window
    win = win_cls(title=_("Confirm Raspberry Pi Test Boot (tryboot)"))
    win.set_default_size(480, -1)
    win.set_resizable(False)
    win.set_position(Gtk.WindowPosition.CENTER)
    win.set_keep_above(True)
    if HAS_XAPP:
        win.set_icon_name("lmde-pi-settings")
    else:
        win.set_icon_name("lmde-pi-settings")

    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    outer.set_margin_top(18)
    outer.set_margin_bottom(18)
    outer.set_margin_start(18)
    outer.set_margin_end(18)
    win.add(outer)

    header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    icon = Gtk.Image.new_from_icon_name("security-high-symbolic", Gtk.IconSize.DIALOG)
    header.pack_start(icon, False, False, 0)

    intro = Gtk.Label(
        label=_(
            "Your Raspberry Pi booted successfully using the new test settings "
            "(Pi 5 tryboot mode). Do you want to keep these changes permanently?"
        ),
        xalign=0.0,
    )
    intro.set_line_wrap(True)
    intro.set_max_width_chars(46)
    header.pack_start(intro, True, True, 0)
    outer.pack_start(header, False, False, 0)

    lines = get_tryboot_managed_lines()
    if lines:
        frame = Gtk.Frame(shadow_type=Gtk.ShadowType.IN)
        frame.get_style_context().add_class("view")
        code = Gtk.Label(label="\n".join(lines), xalign=0.0)
        code.set_selectable(True)
        code.get_style_context().add_class("lmde-mono")
        code.set_margin_top(8)
        code.set_margin_bottom(8)
        code.set_margin_start(10)
        code.set_margin_end(10)
        frame.add(code)
        outer.pack_start(frame, False, False, 0)

    countdown_lbl = Gtk.Label(xalign=0.0)
    countdown_lbl.set_line_wrap(True)
    countdown_lbl.get_style_context().add_class("dim-label")
    outer.pack_start(countdown_lbl, False, False, 0)

    err_lbl = Gtk.Label(xalign=0.0)
    err_lbl.set_line_wrap(True)
    err_lbl.get_style_context().add_class("lmde-pill-err")
    err_lbl.set_no_show_all(True)
    outer.pack_start(err_lbl, False, False, 0)

    btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    btn_box.set_halign(Gtk.Align.END)

    btn_discard = Gtk.Button.new_with_mnemonic(_("_Discard & Reboot"))
    btn_keep = Gtk.Button.new_with_mnemonic(_("_Keep Permanently"))
    btn_keep.get_style_context().add_class("suggested-action")
    btn_box.pack_start(btn_discard, False, False, 0)
    btn_box.pack_start(btn_keep, False, False, 0)
    outer.pack_start(btn_box, False, False, 0)

    state = {"remaining": 60, "paused": False, "done": False}

    def update_label():
        s = state["remaining"]
        msg = ngettext(
            "Without confirmation, your Pi will automatically reboot to the previous safe config.txt in %(sec)d second.",
            "Without confirmation, your Pi will automatically reboot to the previous safe config.txt in %(sec)d seconds.",
            s,
        ) % {"sec": s}
        countdown_lbl.set_text(msg)

    def do_discard(*_args):
        if state["done"]:
            return
        state["done"] = True
        btn_keep.set_sensitive(False)
        btn_discard.set_sensitive(False)
        # Normal reboot via logind immediately reverts tryboot without needing a password!
        if request_logind_reboot():
            Gtk.main_quit()
        else:
            state["done"] = False
            btn_keep.set_sensitive(True)
            btn_discard.set_sensitive(True)
            err_lbl.set_text(
                _("Could not trigger automatic reboot. Please reboot manually to revert to config.txt.")
            )
            err_lbl.show()

    def do_keep(*_args):
        if state["done"] or state["paused"]:
            return
        state["paused"] = True
        btn_keep.set_sensitive(False)
        btn_discard.set_sensitive(False)
        err_lbl.hide()

        def worker():
            res = call_helper({"action": "tryboot_commit"})
            GLib.idle_add(finish, res)

        def finish(res):
            if res.get("ok"):
                state["done"] = True
                Gtk.main_quit()
                return False
            state["paused"] = False
            btn_keep.set_sensitive(True)
            btn_discard.set_sensitive(True)
            err_lbl.set_text(res.get("error") or _("Could not save configuration."))
            err_lbl.show()
            return False

        threading.Thread(target=worker, daemon=True).start()

    def on_tick():
        if state["done"]:
            return False
        if state["paused"]:
            return True
        state["remaining"] -= 1
        if state["remaining"] <= 0:
            do_discard()
            return False
        update_label()
        return True

    btn_discard.connect("clicked", do_discard)
    btn_keep.connect("clicked", do_keep)
    win.connect("delete-event", lambda *_a: (do_discard(), True)[1])

    update_label()
    GLib.timeout_add_seconds(1, on_tick)
    win.show_all()
    Gtk.main()
    return 0
