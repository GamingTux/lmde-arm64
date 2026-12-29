# SPDX-License-Identifier: GPL-2.0-or-later
"""Main native Linux Mint 7 (GTK3 + XApp) application for lmde-pi-settings."""

import copy
import os
import shutil
import subprocess
import threading

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from __init__ import APP_ID, APP_VERSION
from backend import (
    PowerProfilesClient,
    build_system_report,
    call_helper,
    get_board_model,
    get_configured_zram_mib,
    get_eeprom_info,
    get_kernel_info,
    get_live_sensors,
    get_lmde_pkg_count,
    get_psu_max_current_ma,
    get_storage_info,
    get_throttled_flags,
    get_usb_max_current_active,
    get_v3d_clock_info,
    has_pcie_bus,
    has_pwm_fan,
    is_in_tryboot,
    is_rpi_beta_repo_enabled,
    parse_boot_config,
    parse_suspend_config,
)
from i18n import _, fmt_float, fmt_int, init_i18n
from widgets import (
    HAS_XAPP,
    ClampBox,
    SettingsSection,
    XApp,
    apply_tabular_numerals,
    init_theme_and_icons,
    make_linked_buttons,
    make_settings_row,
    make_symbolic_icon,
)

BOOT_KEYS = (
    "oc_preset",
    "custom_arm_freq",
    "custom_ov_mv",
    "custom_v3d_enabled",
    "custom_v3d_freq",
    "fan_preset",
    "custom_fan_temps",
    "custom_fan_speeds",
    "custom_fan_hyst",
    "pcie_gen3",
    "i2c",
    "spi",
    "i2s",
    "uart0",
    "leds_off",
    "usb_max_current",
)

OC_PRESET_DEFAULTS = {
    "stock": (2400, 0),
    "undervolt": (2400, -20),
    "mild": (2600, 15),
    "perf": (2800, 30),
}

FAN_PRESET_DEFAULTS = {
    "quiet": ([55, 65, 72, 78], [29, 49, 69, 98], 5),
    "standard": ([50, 60, 68, 75], [29, 49, 69, 98], 5),
    "cool": ([42, 52, 60, 68], [37, 59, 78, 100], 5),
}


class PiSettingsWindow(XApp.GtkWindow if HAS_XAPP else Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=_("Raspberry Pi Settings"))
        self.set_default_size(880, 620)
        self.set_size_request(720, 480)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_name("lmde-pi-settings")

        self._poll_id = None
        self._wd_debounce_id = None
        self._window_active = True
        self._window_iconified = False
        self._busy_count = 0
        self._syncing_ui = False

        # One-shot initial system probes
        self.storage = get_storage_info()
        self.psu_ma = get_psu_max_current_ma()
        self.usb_5a_active = get_usb_max_current_active()
        self.throttled = get_throttled_flags()
        self.v3d_info = get_v3d_clock_info()
        self.eeprom = get_eeprom_info()
        self.lmde_pkgs = get_lmde_pkg_count()
        self.fan_hw = has_pwm_fan()
        self.pcie_hw = has_pcie_bus()
        self.boot_saved = parse_boot_config()
        if not self.boot_saved["custom_v3d_enabled"]:
            det_v3d = self.v3d_info.get("configured_mhz")
            if det_v3d and 800 <= det_v3d <= 1300:
                self.boot_saved["custom_v3d_freq"] = det_v3d
        self.boot_pending = self._clone_boot_dict(self.boot_saved)
        self.suspend_cfg = parse_suspend_config()
        self.zram_mib = get_configured_zram_mib()
        self.beta_enabled = is_rpi_beta_repo_enabled()
        self.sensors = get_live_sensors()

        self.power_client = PowerProfilesClient(on_change_cb=self._on_dbus_power_changed)

        self._build_ui()
        self._sync_controls_from_state()
        self._update_sensor_ui()
        self._update_reboot_bar()

        # Window state & keyboard shortcuts (Ctrl+Q, F5)
        self.connect("window-state-event", self._on_window_state)
        self.connect("notify::is-active", self._on_focus_changed)
        self.connect("key-press-event", self._on_key_press)
        self.connect("destroy", self._on_destroy)

        self._reschedule_polling()

    # ------------------------------------------------------------------
    # Top-level Chrome (Traditional Mint-Y SSD Window + XApp.StackSidebar)
    # ------------------------------------------------------------------
    def _build_ui(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(root)

        # 1. Top Reboot / tryboot InfoBar (hidden until pending boot changes exist)
        self.reboot_bar = Gtk.InfoBar()
        self.reboot_bar.set_message_type(Gtk.MessageType.WARNING)
        self.reboot_bar.set_no_show_all(True)

        rb_content = self.reboot_bar.get_content_area()
        rb_icon = make_symbolic_icon(["system-reboot-symbolic"], Gtk.IconSize.MENU)
        self.reboot_bar_lbl = Gtk.Label(xalign=0.0)
        self.reboot_bar_lbl.set_line_wrap(True)
        rb_content.pack_start(rb_icon, False, False, 0)
        rb_content.pack_start(self.reboot_bar_lbl, True, True, 0)

        self.btn_revert = self.reboot_bar.add_button(_("_Revert"), Gtk.ResponseType.CANCEL)
        self.btn_apply_boot = self.reboot_bar.add_button(_("_Restart Now…"), Gtk.ResponseType.APPLY)
        self.btn_apply_boot.get_style_context().add_class("suggested-action")
        self.reboot_bar.connect("response", self._on_reboot_bar_response)
        root.pack_start(self.reboot_bar, False, False, 0)

        # 2. Inline status / error toast bar (transient feedback)
        self.toast_bar = Gtk.InfoBar()
        self.toast_bar.set_show_close_button(True)
        self.toast_bar.set_no_show_all(True)
        self.toast_lbl = Gtk.Label(xalign=0.0)
        self.toast_lbl.set_line_wrap(True)
        self.toast_bar.get_content_area().pack_start(self.toast_lbl, True, True, 0)
        self.toast_bar.connect("response", lambda *_a: self.toast_bar.hide())
        root.pack_start(self.toast_bar, False, False, 0)

        # 3. Main Horizontal Split: XApp.StackSidebar + Separator + Gtk.Stack
        main_hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        root.pack_start(main_hbox, True, True, 0)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(150)
        self.stack.connect("notify::visible-child-name", self._on_tab_changed)

        if HAS_XAPP:
            self.sidebar = XApp.StackSidebar()
        else:
            self.sidebar = Gtk.StackSidebar()
        self.sidebar.set_stack(self.stack)
        self.sidebar.set_size_request(215, -1)

        main_hbox.pack_start(self.sidebar, False, False, 0)
        main_hbox.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        main_hbox.pack_start(self.stack, True, True, 0)

        self._add_stack_page("overview", _("Overview"), "computer-symbolic", self._build_overview_page())
        self._add_stack_page(
            "perf",
            _("Performance & Cooling"),
            "power-profile-balanced-symbolic",
            self._build_perf_page(),
        )
        self._add_stack_page("standby", _("Standby"), "weather-clear-night-symbolic", self._build_standby_page())
        self._add_stack_page(
            "storage",
            _("Storage & PCIe"),
            "drive-harddisk-solidstate-symbolic",
            self._build_storage_page(),
        )
        self._add_stack_page(
            "interfaces",
            _("Interfaces & Firmware"),
            "preferences-system-symbolic",
            self._build_interfaces_page(),
        )

    def _add_stack_page(self, name, title, icon_name, content_box):
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        clamp = ClampBox(max_width=700)
        content_box.set_margin_top(18)
        content_box.set_margin_bottom(22)
        content_box.set_margin_start(20)
        content_box.set_margin_end(20)
        clamp.add(content_box)
        sw.add(clamp)

        self.stack.add_titled(sw, name, title)
        self.stack.child_set_property(sw, "icon-name", icon_name)

    # ------------------------------------------------------------------
    # TAB 1: Overview
    # ------------------------------------------------------------------
    def _build_overview_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)

        # Model header + Copy System Report button
        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        model_lbl = Gtk.Label(label=get_board_model(), xalign=0.0)
        model_lbl.get_style_context().add_class("lmde-section-title")
        rel, preempt = get_kernel_info()
        sub_lbl = Gtk.Label(
            label=_("Kernel %(kernel)s (%(preempt)s) · LMDE 7 ARM64")
            % {"kernel": rel, "preempt": "PREEMPT" if preempt else _("Standard")},
            xalign=0.0,
        )
        sub_lbl.get_style_context().add_class("dim-label")
        title_box.pack_start(model_lbl, False, False, 0)
        title_box.pack_start(sub_lbl, False, False, 0)
        top_row.pack_start(title_box, True, True, 0)

        btn_copy = Gtk.Button.new_with_mnemonic(_("_Copy System Report"))
        btn_copy.set_valign(Gtk.Align.CENTER)
        btn_copy.connect("clicked", self._on_copy_report)
        top_row.pack_end(btn_copy, False, False, 0)
        page.pack_start(top_row, False, False, 0)

        # Health & PSU status banner
        self.health_banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.health_icon = make_symbolic_icon(["object-select-symbolic"], Gtk.IconSize.MENU)
        self.health_lbl = Gtk.Label(xalign=0.0)
        self.health_lbl.set_line_wrap(True)
        self.health_code_lbl = Gtk.Label(xalign=1.0)
        self.health_code_lbl.get_style_context().add_class("dim-label")
        self.health_code_lbl.get_style_context().add_class("lmde-mono")
        self.health_banner.pack_start(self.health_icon, False, False, 0)
        self.health_banner.pack_start(self.health_lbl, True, True, 0)
        self.health_banner.pack_end(self.health_code_lbl, False, False, 0)
        page.pack_start(self.health_banner, False, False, 0)

        # 4 Live Sensor Tiles
        grid = Gtk.Grid(column_spacing=10, row_spacing=10)
        grid.set_column_homogeneous(True)

        tile_soc, self.tile_soc_val, self.tile_soc_sub, self.tile_soc_bar = self._make_sensor_tile(
            _("SoC Temperature"), icon_names=["lmde-pi-temp-symbolic", "weather-clear-symbolic"], with_bar=True
        )
        tile_cpu, self.tile_cpu_val, self.tile_cpu_sub, _unused_cpu = self._make_sensor_tile(
            _("CPU Clock"), icon_names=["lmde-pi-chip-symbolic", "computer-symbolic"]
        )
        tile_fan, self.tile_fan_val, self.tile_fan_sub, _unused_fan = self._make_sensor_tile(
            _("Cooling"), icon_names=["lmde-pi-fan-symbolic", "weather-windy-symbolic"]
        )
        tile_aux, self.tile_aux_val, self.tile_aux_sub, _unused_aux = self._make_sensor_tile(
            _("NVMe & RP1"), icon_names=["drive-harddisk-solidstate-symbolic", "drive-harddisk-symbolic"]
        )

        grid.attach(tile_soc, 0, 0, 1, 1)
        grid.attach(tile_cpu, 1, 0, 1, 1)
        grid.attach(tile_fan, 2, 0, 1, 1)
        grid.attach(tile_aux, 3, 0, 1, 1)
        page.pack_start(grid, False, False, 0)

        # System & Storage Details Section
        sec = SettingsSection(_("System & Storage"))
        self.ov_ram_lbl = Gtk.Label(xalign=1.0)
        self.ov_ram_lbl.get_style_context().add_class("dim-label")
        self.ov_ram_lbl.get_style_context().add_class("lmde-mono")
        apply_tabular_numerals(self.ov_ram_lbl)
        sec.add_row(make_settings_row(_("Memory & ZRAM"), control=self.ov_ram_lbl)[0])

        self.ov_root_lbl = Gtk.Label(xalign=1.0)
        self.ov_root_lbl.get_style_context().add_class("dim-label")
        self.ov_root_lbl.get_style_context().add_class("lmde-mono")
        sec.add_row(make_settings_row(_("Boot Drive & Filesystem"), control=self.ov_root_lbl)[0])

        preempt_lbl = Gtk.Label(
            label=_("CONFIG_PREEMPT=y (built-in)") if preempt else _("Standard"),
            xalign=1.0,
        )
        preempt_lbl.get_style_context().add_class("lmde-mono")
        sec.add_row(make_settings_row(_("Kernel Preemption"), control=preempt_lbl)[0])

        pkgs_lbl = Gtk.Label(
            label=_("%(count)d packages (+c0pi5)") % {"count": self.lmde_pkgs},
            xalign=1.0,
        )
        pkgs_lbl.get_style_context().add_class("lmde-mono")
        sec.add_row(make_settings_row(_("Optimized LMDE Packages"), control=pkgs_lbl)[0])

        page.pack_start(sec, False, False, 0)
        return page

    def _make_sensor_tile(self, title, icon_names=None, with_bar=False):
        frame = Gtk.Frame(shadow_type=Gtk.ShadowType.IN)
        frame.get_style_context().add_class("view")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.get_style_context().add_class("lmde-sensor-tile")

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        if icon_names:
            ico = make_symbolic_icon(icon_names, Gtk.IconSize.MENU)
            ico.get_style_context().add_class("dim-label")
            hdr.pack_start(ico, False, False, 0)
        lbl_t = Gtk.Label(label=title, xalign=0.0)
        lbl_t.get_style_context().add_class("dim-label")
        lbl_t.set_ellipsize(3)
        hdr.pack_start(lbl_t, True, True, 0)
        box.pack_start(hdr, False, False, 0)

        lbl_v = Gtk.Label(label="—", xalign=0.0)
        lbl_v.get_style_context().add_class("lmde-card-value")
        lbl_v.get_style_context().add_class("lmde-mono")
        apply_tabular_numerals(lbl_v)
        box.pack_start(lbl_v, False, False, 0)

        bar = None
        if with_bar:
            bar = Gtk.ProgressBar()
            bar.set_fraction(0.0)
            box.pack_start(bar, False, False, 2)

        lbl_s = Gtk.Label(label="", xalign=0.0)
        lbl_s.get_style_context().add_class("dim-label")
        lbl_s.set_ellipsize(3)  # Pango.EllipsizeMode.END
        box.pack_start(lbl_s, False, False, 0)

        frame.add(box)
        return frame, lbl_v, lbl_s, bar

    # ------------------------------------------------------------------
    # TAB 2: Performance & Cooling
    # ------------------------------------------------------------------
    def _build_perf_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)

        # 1. Live Power Profiles (Password-free via UPower D-Bus)
        sec_prof = SettingsSection(
            _("Power Profile"),
            badge_text=_("Instant · no password"),
            badge_style="lmde-pill-ok",
        )
        prof_box, self.power_btns, self._set_power_btn = make_linked_buttons(
            [
                ("power-saver", _("Power Saver")),
                ("balanced", _("Balanced")),
                ("performance", _("Performance")),
            ],
            self._on_power_profile_selected,
        )
        if not self.power_client.available:
            for b in self.power_btns.values():
                b.set_sensitive(False)
        sec_prof.add_row(
            make_settings_row(
                _("Active Power Profile"),
                _("Synced via D-Bus with rpi-power-profiles and the Cinnamon Power Applet."),
                control=prof_box,
            )[0]
        )
        page.pack_start(sec_prof, False, False, 0)

        # 2. CPU / 3D GPU Clock & Voltage (Pi 5 tryboot protected)
        sec_oc = SettingsSection(
            _("CPU / GPU Clock & Voltage"),
            badge_text=_("Safe tryboot verification"),
            badge_style="lmde-pill-warn",
        )

        # 3A PSU safety warning banner (shown when max_current < 5000 mA)
        self.oc_psu_warn = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.oc_psu_warn.get_style_context().add_class("lmde-banner-err")
        self.oc_psu_warn.set_no_show_all(True)
        self.oc_psu_warn.pack_start(
            make_symbolic_icon(["dialog-warning-symbolic"], Gtk.IconSize.MENU), False, False, 0
        )
        warn_lbl = Gtk.Label(
            label=_(
                "3A power supply detected (< 5000 mA): Overclocking is disabled for stability. "
                "Undervolt (−20 mV) remains available and reduces heat."
            ),
            xalign=0.0,
        )
        warn_lbl.set_line_wrap(True)
        self.oc_psu_warn.pack_start(warn_lbl, True, True, 0)
        page.pack_start(self.oc_psu_warn, False, False, 0)

        oc_box, self.oc_btns, self._set_oc_btn = make_linked_buttons(
            [
                ("stock", _("Standard (2.4 GHz)")),
                ("undervolt", _("Undervolt (−20 mV)")),
                ("mild", _("Mild OC (2.6 GHz)")),
                ("perf", _("Max OC (2.8 GHz)")),
                ("custom", _("Custom")),
            ],
            self._on_oc_selected,
        )
        oc_row_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        oc_row_box.get_style_context().add_class("lmde-row")
        oc_t = Gtk.Label(label=_("Clock & Voltage Preset (arm_freq + over_voltage_delta)"), xalign=0.0)
        oc_s = Gtk.Label(
            label=_(
                "Preserves DVFS and native V3D GPU clocks (never writes legacy over_voltage or gpu_freq). "
                "Tested safely with Pi 5 tryboot automatic rollback."
            ),
            xalign=0.0,
        )
        oc_s.get_style_context().add_class("dim-label")
        oc_s.set_line_wrap(True)
        oc_row_box.pack_start(oc_t, False, False, 0)
        oc_row_box.pack_start(oc_s, False, False, 0)
        oc_row_box.pack_start(oc_box, False, False, 2)

        # Collapsible Custom OC & V3D GPU panel
        self.oc_custom_rev = Gtk.Revealer()
        self.oc_custom_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.oc_custom_rev.set_transition_duration(180)
        oc_cust = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        oc_cust.set_margin_top(6)
        oc_cust.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)

        oc_grid = Gtk.Grid(column_spacing=12, row_spacing=8)
        lbl_arm = Gtk.Label(label=_("CPU Clock (arm_freq)"), xalign=0.0)
        lbl_arm.set_hexpand(True)
        self.spin_arm_freq = Gtk.SpinButton.new_with_range(1800, 3000, 50)
        self.spin_arm_freq.set_numeric(True)
        self.spin_arm_freq.connect("value-changed", self._on_custom_oc_changed)
        arm_unit = Gtk.Label(label="MHz", xalign=0.0)
        arm_unit.get_style_context().add_class("dim-label")
        oc_grid.attach(lbl_arm, 0, 0, 1, 1)
        oc_grid.attach(self.spin_arm_freq, 1, 0, 1, 1)
        oc_grid.attach(arm_unit, 2, 0, 1, 1)

        lbl_ov = Gtk.Label(label=_("Voltage Offset (over_voltage_delta)"), xalign=0.0)
        lbl_ov.set_hexpand(True)
        self.spin_ov_mv = Gtk.SpinButton.new_with_range(-50, 50, 5)
        self.spin_ov_mv.set_numeric(True)
        self.spin_ov_mv.connect("value-changed", self._on_custom_oc_changed)
        ov_unit = Gtk.Label(label="mV", xalign=0.0)
        ov_unit.get_style_context().add_class("dim-label")
        oc_grid.attach(lbl_ov, 0, 1, 1, 1)
        oc_grid.attach(self.spin_ov_mv, 1, 1, 1, 1)
        oc_grid.attach(ov_unit, 2, 1, 1, 1)

        v3d_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        v3d_box.set_hexpand(True)
        v3d_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl_v3d = Gtk.Label(label=_("Override 3D GPU Clock (v3d_freq)"), xalign=0.0)
        self.sw_v3d_custom = Gtk.Switch()
        self.sw_v3d_custom.set_valign(Gtk.Align.CENTER)
        self.sw_v3d_custom.connect("notify::active", self._on_custom_oc_changed)
        v3d_top.pack_start(lbl_v3d, True, True, 0)
        v3d_top.pack_end(self.sw_v3d_custom, False, False, 0)
        if self.v3d_info.get("configured_mhz"):
            v3d_hint_txt = _(
                "Only sets v3d_freq (leaves core/isp/hevc untouched). Current board clock: %(mhz)d MHz."
            ) % {"mhz": self.v3d_info["configured_mhz"]}
        elif self.v3d_info.get("live_mhz"):
            v3d_hint_txt = _(
                "Only sets v3d_freq (leaves core/isp/hevc untouched). Live V3D clock: %(mhz)d MHz."
            ) % {"mhz": self.v3d_info["live_mhz"]}
        else:
            v3d_hint_txt = _(
                "Only sets v3d_freq (never legacy gpu_freq). Leave off to preserve firmware default (960–1150 MHz)."
            )
        lbl_v3d_hint = Gtk.Label(label=v3d_hint_txt, xalign=0.0)
        lbl_v3d_hint.get_style_context().add_class("dim-label")
        lbl_v3d_hint.set_line_wrap(True)
        v3d_box.pack_start(v3d_top, False, False, 0)
        v3d_box.pack_start(lbl_v3d_hint, False, False, 0)

        self.spin_v3d_freq = Gtk.SpinButton.new_with_range(800, 1300, 25)
        self.spin_v3d_freq.set_numeric(True)
        self.spin_v3d_freq.set_valign(Gtk.Align.START)
        self.spin_v3d_freq.connect("value-changed", self._on_custom_oc_changed)
        v3d_unit = Gtk.Label(label="MHz", xalign=0.0)
        v3d_unit.set_valign(Gtk.Align.START)
        v3d_unit.set_margin_top(6)
        v3d_unit.get_style_context().add_class("dim-label")

        oc_grid.attach(v3d_box, 0, 2, 1, 1)
        oc_grid.attach(self.spin_v3d_freq, 1, 2, 1, 1)
        oc_grid.attach(v3d_unit, 2, 2, 1, 1)

        oc_cust.pack_start(oc_grid, False, False, 0)
        self.oc_custom_rev.add(oc_cust)
        oc_row_box.pack_start(self.oc_custom_rev, False, False, 0)

        sec_oc.add_row(oc_row_box)
        page.pack_start(sec_oc, False, False, 0)

        # 3. PWM Fan Curve (gracefully adapts when passive/fanless)
        sec_fan = SettingsSection(_("PWM Fan Curve (pwmfan)"), badge_text="—", badge_style="lmde-pill-ok")
        self.fan_live_badge = sec_fan.badge_label

        if not self.fan_hw:
            passive_lbl = Gtk.Label(
                label=_("No PWM cooling fan (pwmfan) detected — system is running with passive cooling."),
                xalign=0.0,
            )
            passive_lbl.get_style_context().add_class("dim-label")
            passive_lbl.set_line_wrap(True)
            passive_lbl.get_style_context().add_class("lmde-row")
            sec_fan.add_row(passive_lbl)
            self.fan_btns = {}
            self._set_fan_btn = lambda _k: None
            self.fan_custom_rev = None
            self.fan_temp_spins = []
            self.fan_speed_spins = []
            self.spin_fan_hyst = None
        else:
            fan_box, self.fan_btns, self._set_fan_btn = make_linked_buttons(
                [
                    ("quiet", _("Quiet (55–78 °C)")),
                    ("standard", _("Standard (50–75 °C)")),
                    ("cool", _("Cool (42–68 °C)")),
                    ("custom", _("Custom")),
                ],
                self._on_fan_selected,
            )
            fan_row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            fan_row.get_style_context().add_class("lmde-row")
            top_f = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            f_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            f_t = Gtk.Label(label=_("Active Cooler Profile (dtparam=fan_temp0..3)"), xalign=0.0)
            f_s = Gtk.Label(
                label=_("Configures the 4 native Pi 5 Device Tree fan stages with adjustable hysteresis."),
                xalign=0.0,
            )
            f_s.get_style_context().add_class("dim-label")
            f_s.set_line_wrap(True)
            f_vbox.pack_start(f_t, False, False, 0)
            f_vbox.pack_start(f_s, False, False, 0)
            top_f.pack_start(f_vbox, True, True, 0)

            btn_test = Gtk.Button(label=_("Test Live (sysfs)"))
            btn_test.set_valign(Gtk.Align.CENTER)
            btn_test.connect("clicked", self._on_test_fan_live)
            top_f.pack_end(btn_test, False, False, 0)

            fan_row.pack_start(top_f, False, False, 0)
            fan_row.pack_start(fan_box, False, False, 2)

            # Collapsible 4-Stage Custom Fan Curve Editor
            self.fan_custom_rev = Gtk.Revealer()
            self.fan_custom_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
            self.fan_custom_rev.set_transition_duration(180)
            fan_cust = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            fan_cust.set_margin_top(6)
            fan_cust.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)

            fgrid = Gtk.Grid(column_spacing=12, row_spacing=6)
            h_stage = Gtk.Label(label=_("Stage"), xalign=0.0)
            h_temp = Gtk.Label(label=_("Temperature (°C)"), xalign=0.0)
            h_spd = Gtk.Label(label=_("Fan Speed (%)"), xalign=0.0)
            for hdr_lbl in (h_stage, h_temp, h_spd):
                hdr_lbl.get_style_context().add_class("dim-label")
            fgrid.attach(h_stage, 0, 0, 1, 1)
            fgrid.attach(h_temp, 1, 0, 1, 1)
            fgrid.attach(h_spd, 2, 0, 1, 1)

            self.fan_temp_spins = []
            self.fan_speed_spins = []
            for idx in range(4):
                st_lbl = Gtk.Label(label=_("Stage %(num)d") % {"num": idx + 1}, xalign=0.0)
                st_lbl.set_hexpand(True)
                sp_t = Gtk.SpinButton.new_with_range(30, 80, 1)
                sp_t.set_numeric(True)
                sp_t.connect("value-changed", self._on_custom_fan_changed, idx)
                sp_s = Gtk.SpinButton.new_with_range(60 if idx == 3 else 0, 100, 5)
                sp_s.set_numeric(True)
                sp_s.connect("value-changed", self._on_custom_fan_changed, idx)
                self.fan_temp_spins.append(sp_t)
                self.fan_speed_spins.append(sp_s)
                fgrid.attach(st_lbl, 0, idx + 1, 1, 1)
                fgrid.attach(sp_t, 1, idx + 1, 1, 1)
                fgrid.attach(sp_s, 2, idx + 1, 1, 1)

            hyst_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            hyst_lbl = Gtk.Label(label=_("Hysteresis (prevents rapid fan cycling)"), xalign=0.0)
            hyst_lbl.get_style_context().add_class("dim-label")
            self.spin_fan_hyst = Gtk.SpinButton.new_with_range(2, 10, 1)
            self.spin_fan_hyst.set_numeric(True)
            self.spin_fan_hyst.connect("value-changed", self._on_custom_fan_changed, -1)
            hyst_unit = Gtk.Label(label="°C", xalign=0.0)
            hyst_unit.get_style_context().add_class("dim-label")
            hyst_row.pack_start(hyst_lbl, True, True, 0)
            hyst_row.pack_end(hyst_unit, False, False, 0)
            hyst_row.pack_end(self.spin_fan_hyst, False, False, 0)

            fan_cust.pack_start(fgrid, False, False, 0)
            fan_cust.pack_start(hyst_row, False, False, 2)
            self.fan_custom_rev.add(fan_cust)
            fan_row.pack_start(self.fan_custom_rev, False, False, 0)

            sec_fan.add_row(fan_row)

        page.pack_start(sec_fan, False, False, 0)
        return page

    # ------------------------------------------------------------------
    # TAB 3: Standby (100% Universal rpi-suspend Controls)
    # ------------------------------------------------------------------
    def _build_standby_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)

        sec = SettingsSection(
            _("Standby Behavior & Power Saving (rpi-suspend)"),
            badge_text=_("Instant apply"),
            badge_style="lmde-pill-ok",
        )

        self.sw_wake_input = Gtk.Switch()
        self.sw_wake_input.connect("notify::active", self._on_suspend_changed)
        sec.add_row(
            make_settings_row(
                _("Wake on keyboard & mouse click"),
                "WAKE_ON_KEYBOARD · WAKE_ON_MOUSE_CLICK",
                control=self.sw_wake_input,
            )[0]
        )

        self.sw_sleep_radios = Gtk.Switch()
        self.sw_sleep_radios.connect("notify::active", self._on_suspend_changed)
        sec.add_row(
            make_settings_row(
                _("Disable Wi-Fi & Bluetooth during standby"),
                "SLEEP_WIFI_RFKILL · SLEEP_BLUETOOTH_RFKILL",
                control=self.sw_sleep_radios,
            )[0]
        )

        self.sw_sleep_fan = Gtk.Switch()
        self.sw_sleep_fan.connect("notify::active", self._on_suspend_changed)
        sec.add_row(
            make_settings_row(
                _("Keep PWM fan silent during standby"),
                "SLEEP_FAN_SILENT",
                control=self.sw_sleep_fan,
            )[0]
        )

        self.sw_sleep_nvme = Gtk.Switch()
        self.sw_sleep_nvme.connect("notify::active", self._on_suspend_changed)
        sec.add_row(
            make_settings_row(
                _("Deeper NVMe APST power saving in standby"),
                _("Saves ~0.4 W. Some budget NVMe controllers may not wake reliably."),
                control=self.sw_sleep_nvme,
            )[0]
        )

        self.sw_sleep_sd = Gtk.Switch()
        self.sw_sleep_sd.connect("notify::active", self._on_suspend_changed)
        sd_sub = (
            _("Blocked automatically: root filesystem (/) is mounted from microSD (/dev/mmcblk0).")
            if self.storage["root_on_sd"]
            else _("Only safe when booting from NVMe or USB (SLEEP_SD_SLOT_POWERSAVE).")
        )
        if self.storage["root_on_sd"]:
            self.sw_sleep_sd.set_sensitive(False)
        sec.add_row(
            make_settings_row(
                _("Power off SD card slot during standby"),
                sd_sub,
                control=self.sw_sleep_sd,
            )[0]
        )

        adj = Gtk.Adjustment(value=68, lower=60, upper=85, step_increment=1, page_increment=5)
        self.spin_thermal_wd = Gtk.SpinButton(adjustment=adj, climb_rate=1, digits=0)
        self.spin_thermal_wd.connect("value-changed", self._on_thermal_wd_changed)
        wd_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        wd_box.pack_start(self.spin_thermal_wd, False, False, 0)
        wd_box.pack_start(Gtk.Label(label="°C"), False, False, 0)
        sec.add_row(
            make_settings_row(
                _("Standby Thermal Watchdog Limit"),
                _("Safely shuts down the system if it overheats during standby."),
                control=wd_box,
            )[0]
        )

        if not self.suspend_cfg["installed"]:
            for w in (
                self.sw_wake_input,
                self.sw_sleep_radios,
                self.sw_sleep_fan,
                self.sw_sleep_nvme,
                self.sw_sleep_sd,
                self.spin_thermal_wd,
            ):
                w.set_sensitive(False)

        page.pack_start(sec, False, False, 0)
        return page

    # ------------------------------------------------------------------
    # TAB 4: Storage & PCIe
    # ------------------------------------------------------------------
    def _build_storage_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)

        if self.pcie_hw:
            sec_pcie = SettingsSection(
                _("PCIe & NVMe"),
                badge_text=_("Safe tryboot verification"),
                badge_style="lmde-pill-warn",
            )
            self.sw_pcie3 = Gtk.Switch()
            self.sw_pcie3.connect("notify::active", lambda sw, _p: self._set_boot_key("pcie_gen3", sw.get_active()))
            row, _pcie_title, self.pcie_sub_lbl = make_settings_row(
                _("Enable PCIe Gen 3 (8 GT/s)"),
                _("Writes dtparam=pciex1 and dtparam=pciex1_gen=3. Requires Gen 3 capable NVMe HAT/adapter."),
                control=self.sw_pcie3,
            )
            sec_pcie.add_row(row)
            page.pack_start(sec_pcie, False, False, 0)
        else:
            self.sw_pcie3 = None
            self.pcie_sub_lbl = None

        sec_mem = SettingsSection(_("ZRAM Swap & Filesystem"))
        zram_box, self.zram_btns, self._set_zram_btn = make_linked_buttons(
            [
                (4096, GLib.format_size_full(4096 * 1024 * 1024, GLib.FormatSizeFlags.IEC_UNITS)),
                (8192, GLib.format_size_full(8192 * 1024 * 1024, GLib.FormatSizeFlags.IEC_UNITS)),
                (12288, GLib.format_size_full(12288 * 1024 * 1024, GLib.FormatSizeFlags.IEC_UNITS)),
            ],
            self._on_zram_selected,
        )
        sec_mem.add_row(
            make_settings_row(
                _("ZRAM Size Limit (zstd)"),
                _("Synchronizes /etc/rpi/swap.conf.d/99-lmde-zram.conf and zram-generator.conf."),
                control=zram_box,
            )[0]
        )

        comp = self.storage["btrfs_compress"] or _("none")
        disc = " · discard=async" if self.storage["btrfs_discard"] else ""
        btrfs_lbl = Gtk.Label(
            label=f"{self.storage['root_fstype'] or '—'} ({comp}{disc})",
            xalign=1.0,
        )
        btrfs_lbl.get_style_context().add_class("lmde-mono")
        sec_mem.add_row(
            make_settings_row(
                _("Btrfs Compression & TRIM"),
                _("Automatically configured for NVMe (zstd:1) or SD/USB (zstd:3)."),
                control=btrfs_lbl,
            )[0]
        )

        tmp_txt = (
            _("Active (%(size)s)")
            % {"size": GLib.format_size_full(self.storage["tmp_size_bytes"], GLib.FormatSizeFlags.IEC_UNITS)}
            if self.storage["tmp_is_tmpfs"]
            else _("Disk-backed")
        )
        tmp_lbl = Gtk.Label(label=tmp_txt, xalign=1.0)
        tmp_lbl.get_style_context().add_class("lmde-mono")
        sec_mem.add_row(
            make_settings_row(
                _("RAM-backed /tmp (tmpfs)"),
                _("Reduces flash wear and speeds up temporary files."),
                control=tmp_lbl,
            )[0]
        )

        page.pack_start(sec_mem, False, False, 0)
        return page

    # ------------------------------------------------------------------
    # TAB 5: Interfaces & Firmware (+ Official Raspberry Pi Beta Repo!)
    # ------------------------------------------------------------------
    def _build_interfaces_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)

        # 1. GPIO Buses, LEDs & USB Power
        sec_bus = SettingsSection(
            _("GPIO Buses, LEDs & USB Power"),
            badge_text=_("Requires restart"),
            badge_style="lmde-pill-warn",
        )

        self.sw_i2c = Gtk.Switch()
        self.sw_i2c.connect("notify::active", lambda sw, _p: self._set_boot_key("i2c", sw.get_active()))
        sec_bus.add_row(make_settings_row(_("I²C Bus (dtparam=i2c_arm=on)"), _("Sensors, OLED displays, RTC modules."), control=self.sw_i2c)[0])

        self.sw_spi = Gtk.Switch()
        self.sw_spi.connect("notify::active", lambda sw, _p: self._set_boot_key("spi", sw.get_active()))
        sec_bus.add_row(make_settings_row(_("SPI Bus (dtparam=spi=on)"), _("SPI displays and expansion modules."), control=self.sw_spi)[0])

        self.sw_i2s = Gtk.Switch()
        self.sw_i2s.connect("notify::active", lambda sw, _p: self._set_boot_key("i2s", sw.get_active()))
        sec_bus.add_row(make_settings_row(_("I²S Audio HAT (dtparam=i2s=on)"), _("External DAC HATs (HDMI audio is always enabled)."), control=self.sw_i2s)[0])

        self.sw_uart0 = Gtk.Switch()
        self.sw_uart0.connect("notify::active", lambda sw, _p: self._set_boot_key("uart0", sw.get_active()))
        sec_bus.add_row(make_settings_row(_("UART0 Serial (dtparam=uart0=on)"), _("Pi 5 hardware UART on GPIO 14/15."), control=self.sw_uart0)[0])

        self.sw_leds_off = Gtk.Switch()
        self.sw_leds_off.connect("notify::active", lambda sw, _p: self._set_boot_key("leds_off", sw.get_active()))
        sec_bus.add_row(
            make_settings_row(
                _("Disable Status & Ethernet LEDs"),
                _("Turns off Pi 5 ACT/PWR (active-low safe) and RJ45 Ethernet LEDs while running."),
                control=self.sw_leds_off,
            )[0]
        )

        self.sw_usb5a = Gtk.Switch()
        self.sw_usb5a.connect("notify::active", lambda sw, _p: self._set_boot_key("usb_max_current", sw.get_active()))
        sec_bus.add_row(
            make_settings_row(
                _("Force 5A USB Current Limit (usb_max_current_enable)"),
                _("Allows 1.6 A USB peripheral power on supplies without USB-PD negotiation (tryboot)."),
                control=self.sw_usb5a,
            )[0]
        )

        # Read-only config.txt viewer & backup restore
        cfg_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_view_cfg = Gtk.Button(label=_("View config.txt"))
        btn_view_cfg.connect("clicked", self._on_view_config_txt)
        self.btn_restore_bak = Gtk.Button(label=_("Restore Backup"))
        self.btn_restore_bak.set_sensitive(self.boot_saved.get("has_backup", False))
        self.btn_restore_bak.connect("clicked", self._on_restore_backup)
        cfg_btn_box.pack_start(btn_view_cfg, False, False, 0)
        cfg_btn_box.pack_start(self.btn_restore_bak, False, False, 0)
        sec_bus.add_row(
            make_settings_row(
                _("Boot Configuration Backup"),
                _("Automatic Last-Known-Good backup stored at /boot/firmware/config.txt.lmde-lkg."),
                control=cfg_btn_box,
            )[0]
        )
        page.pack_start(sec_bus, False, False, 0)

        # 2. SPI-EEPROM Bootloader
        sec_eep = SettingsSection(_("SPI-EEPROM Bootloader & Boot Order"))

        self.combo_boot_order = Gtk.ComboBoxText()
        self.combo_boot_order.append("0xf416", _("NVMe → SD → USB (0xf416)"))
        self.combo_boot_order.append("0xf461", _("SD → NVMe → USB (0xf461)"))
        self.combo_boot_order.append("0xf164", _("USB → NVMe → SD (0xf164)"))
        if self.eeprom.get("boot_order_custom"):
            self.combo_boot_order.append(
                "keep", _("Custom (%(bo)s)") % {"bo": self.eeprom["boot_order_custom"]}
            )
        self.combo_boot_order.connect("changed", self._on_eeprom_changed)
        sec_eep.add_row(
            make_settings_row(
                _("Boot Order (BOOT_ORDER)"),
                _("Safe presets applied via rpi-eeprom-config --apply (sets PCIE_PROBE=1 for NVMe)."),
                control=self.combo_boot_order,
            )[0]
        )

        self.sw_power_off_halt = Gtk.Switch()
        self.sw_power_off_halt.connect("notify::active", self._on_eeprom_changed)
        sec_eep.add_row(
            make_settings_row(
                _("Power off PMIC on shutdown (POWER_OFF_ON_HALT)"),
                _("Lowers off-state power draw from ~1.2 W to ~0.01 W (power button remains active)."),
                control=self.sw_power_off_halt,
            )[0]
        )

        eep_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.btn_eep_check = Gtk.Button(label=_("Check for Updates"))
        self.btn_eep_check.connect("clicked", lambda _b: self._on_eeprom_update(apply_now=False))
        self.btn_eep_apply = Gtk.Button(label=_("Install Update"))
        self.btn_eep_apply.get_style_context().add_class("suggested-action")
        self.btn_eep_apply.set_no_show_all(True)
        self.btn_eep_apply.connect("clicked", lambda _b: self._on_eeprom_update(apply_now=True))
        eep_btns.pack_start(self.btn_eep_check, False, False, 0)
        eep_btns.pack_start(self.btn_eep_apply, False, False, 0)

        eep_row, _eep_title, self.eep_ver_lbl = make_settings_row(
            _("Bootloader Version"),
            self.eeprom["version"] or _("Not available"),
            control=eep_btns,
        )
        sec_eep.add_row(eep_row)

        if not self.eeprom["available"]:
            self.combo_boot_order.set_sensitive(False)
            self.sw_power_off_halt.set_sensitive(False)
            self.btn_eep_check.set_sensitive(False)

        page.pack_start(sec_eep, False, False, 0)

        # 3. Official Raspberry Pi OS Beta Repository (Drop-in)
        sec_beta = SettingsSection(
            _("Raspberry Pi Software Channel (Kernel, Mesa & Firmware)"),
            badge_text=_("Experimental"),
            badge_style="lmde-pill-warn",
        )
        self.sw_rpi_beta = Gtk.Switch()
        self.sw_rpi_beta.connect("notify::active", self._on_beta_repo_toggled)
        sec_beta.add_row(
            make_settings_row(
                _("Enable Raspberry Pi Beta Repository"),
                _(
                    "Enables the official archive.raspberrypi.com beta component for pre-release "
                    "firmware and Raspberry Pi OS packages (LMDE +c0pi5 Mesa and Firefox remain pinned). "
                    "Disabling stops new beta updates; installed beta packages remain until stable catches up."
                ),
                control=self.sw_rpi_beta,
            )[0]
        )

        self.beta_action_row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.beta_action_row_box.get_style_context().add_class("lmde-row")
        self.beta_status_lbl = Gtk.Label(
            label=_("Beta repository is enabled. Open Update Manager to review available updates."),
            xalign=0.0,
        )
        self.beta_status_lbl.set_line_wrap(True)
        btn_mintupdate = Gtk.Button(label=_("Open Update Manager…"))
        btn_mintupdate.get_style_context().add_class("suggested-action")
        btn_mintupdate.set_valign(Gtk.Align.CENTER)
        btn_mintupdate.connect("clicked", self._on_open_mintupdate)
        self.beta_action_row_box.pack_start(self.beta_status_lbl, True, True, 0)
        self.beta_action_row_box.pack_end(btn_mintupdate, False, False, 0)
        self.beta_action_row = sec_beta.add_row(self.beta_action_row_box)
        self.beta_action_row.set_no_show_all(True)

        page.pack_start(sec_beta, False, False, 0)
        return page

    # ------------------------------------------------------------------
    # State Synchronization & Adaptive Zero-Waste Sensor Polling
    # ------------------------------------------------------------------
    @staticmethod
    def _clone_boot_dict(src):
        return {k: copy.deepcopy(src[k]) for k in BOOT_KEYS}

    def _sync_controls_from_state(self):
        self._syncing_ui = True
        try:
            self._set_power_btn(self.power_client.active_profile)
            self._set_oc_btn(self.boot_pending["oc_preset"])
            self._set_fan_btn(self.boot_pending["fan_preset"])

            # 3A PSU OC lock
            psu_weak = (0 < self.psu_ma < 5000) and not (
                self.usb_5a_active or self.boot_pending["usb_max_current"]
            )
            if psu_weak:
                self._show_widget(self.oc_psu_warn)
            else:
                self.oc_psu_warn.hide()
            self.oc_btns["mild"].set_sensitive(not psu_weak)
            self.oc_btns["perf"].set_sensitive(not psu_weak)

            # Custom OC & V3D GPU controls
            is_cust_oc = self.boot_pending["oc_preset"] == "custom"
            self.oc_custom_rev.set_reveal_child(is_cust_oc)
            arm_max = 2400 if psu_weak else 3000
            self.spin_arm_freq.set_range(1800, arm_max)
            self.spin_arm_freq.set_value(min(int(self.boot_pending["custom_arm_freq"]), arm_max))
            self.spin_ov_mv.set_value(int(self.boot_pending["custom_ov_mv"]))
            v3d_on = bool(self.boot_pending["custom_v3d_enabled"]) and not psu_weak
            self.sw_v3d_custom.set_sensitive(not psu_weak)
            self.sw_v3d_custom.set_active(v3d_on)
            self.spin_v3d_freq.set_value(int(self.boot_pending["custom_v3d_freq"]))
            self.spin_v3d_freq.set_sensitive(v3d_on and not psu_weak)

            # Custom 4-stage PWM fan controls
            if self.fan_custom_rev is not None:
                is_cust_fan = self.boot_pending["fan_preset"] == "custom"
                self.fan_custom_rev.set_reveal_child(is_cust_fan)
                for idx in range(4):
                    self.fan_temp_spins[idx].set_value(int(self.boot_pending["custom_fan_temps"][idx]))
                    self.fan_speed_spins[idx].set_value(int(self.boot_pending["custom_fan_speeds"][idx]))
                self.spin_fan_hyst.set_value(int(self.boot_pending["custom_fan_hyst"]))

            if self.sw_pcie3 is not None:
                self.sw_pcie3.set_active(bool(self.boot_pending["pcie_gen3"]))
            self.sw_i2c.set_active(bool(self.boot_pending["i2c"]))
            self.sw_spi.set_active(bool(self.boot_pending["spi"]))
            self.sw_i2s.set_active(bool(self.boot_pending["i2s"]))
            self.sw_uart0.set_active(bool(self.boot_pending["uart0"]))
            self.sw_leds_off.set_active(bool(self.boot_pending["leds_off"]))
            self.sw_usb5a.set_active(bool(self.boot_pending["usb_max_current"]))

            # Standby controls
            self.sw_wake_input.set_active(
                bool(self.suspend_cfg["WAKE_ON_KEYBOARD"] or self.suspend_cfg["WAKE_ON_MOUSE_CLICK"])
            )
            self.sw_sleep_radios.set_active(
                bool(self.suspend_cfg["SLEEP_WIFI_RFKILL"] or self.suspend_cfg["SLEEP_BLUETOOTH_RFKILL"])
            )
            self.sw_sleep_fan.set_active(bool(self.suspend_cfg["SLEEP_FAN_SILENT"]))
            self.sw_sleep_nvme.set_active(bool(self.suspend_cfg["SLEEP_NVME_POWERSAVE"]))
            self.sw_sleep_sd.set_active(
                False if self.storage["root_on_sd"] else bool(self.suspend_cfg["SLEEP_SD_SLOT_POWERSAVE"])
            )
            self.spin_thermal_wd.set_value(int(round(self.suspend_cfg["WATCHDOG_THERMAL_TEMP_MC"] / 1000.0)))

            # ZRAM
            z_sel = self.zram_mib if self.zram_mib in (4096, 8192, 12288) else 8192
            self._set_zram_btn(z_sel)

            # EEPROM
            self.combo_boot_order.set_active_id(self.eeprom["boot_order"])
            self.sw_power_off_halt.set_active(bool(self.eeprom["power_off_on_halt"]))

            # Beta Repo
            self.sw_rpi_beta.set_active(bool(self.beta_enabled))
            if self.beta_enabled:
                self._show_widget(self.beta_action_row)
            else:
                self.beta_action_row.hide()
        finally:
            self._syncing_ui = False

    def _update_sensor_ui(self):
        s = self.sensors
        # SoC temp
        if s["soc_temp_c"] is not None:
            t = s["soc_temp_c"]
            self.tile_soc_val.set_text(f"{fmt_float(t, 1)}\u00a0°C")
            self.tile_soc_bar.set_fraction(max(0.0, min(1.0, (t - 25.0) / 60.0)))
            if t >= 80.0:
                self.tile_soc_sub.set_text(_("Throttled"))
            elif t >= 68.0:
                self.tile_soc_sub.set_text(_("Warm"))
            else:
                self.tile_soc_sub.set_text(_("Normal"))
        else:
            self.tile_soc_val.set_text("—")

        # CPU clock
        if s["cpu_freq_ghz"] is not None:
            self.tile_cpu_val.set_text(f"{fmt_float(s['cpu_freq_ghz'], 2)}\u00a0GHz")
            self.tile_cpu_sub.set_text(s["governor"] or "cpufreq")

        # Cooling
        if s["fan_present"] and s["fan_rpm"] is not None:
            rpm_txt = _("%(rpm)s RPM") % {"rpm": fmt_int(s["fan_rpm"])}
            self.tile_fan_val.set_text(rpm_txt)
            self.tile_fan_sub.set_text(f"pwmfan · {self._fan_preset_label(self.boot_saved['fan_preset'])}")
            if s["soc_temp_c"] is not None:
                self.fan_live_badge.set_text(f"{fmt_float(s['soc_temp_c'], 1)}\u00a0°C · {rpm_txt}")
        else:
            self.tile_fan_val.set_text(_("Passive"))
            self.tile_fan_sub.set_text(_("No PWM fan"))
            if s["soc_temp_c"] is not None:
                self.fan_live_badge.set_text(f"{fmt_float(s['soc_temp_c'], 1)}\u00a0°C · {_('Passive')}")

        # NVMe & RP1
        if s["nvme_temp_c"] is not None:
            self.tile_aux_val.set_text(f"{fmt_float(s['nvme_temp_c'], 1)}\u00a0°C")
            rp1_s = f"RP1: {fmt_float(s['rp1_temp_c'], 1)}\u00a0°C" if s["rp1_temp_c"] is not None else s["nvme_link_speed"]
            self.tile_aux_sub.set_text(rp1_s)
        elif s["rp1_temp_c"] is not None:
            self.tile_aux_val.set_text(f"{fmt_float(s['rp1_temp_c'], 1)}\u00a0°C")
            self.tile_aux_sub.set_text("RP1")
        else:
            self.tile_aux_val.set_text("—")
            self.tile_aux_sub.set_text("")

        # PCIe link speed hint on Storage page
        if self.pcie_sub_lbl is not None and s["nvme_link_speed"]:
            self.pcie_sub_lbl.set_text(
                _("Current link speed: %(speed)s · Writes dtparam=pciex1 + dtparam=pciex1_gen=3.")
                % {"speed": s["nvme_link_speed"]}
            )

        # RAM & ZRAM summary
        ram_str = GLib.format_size_full(s["ram_total_bytes"], GLib.FormatSizeFlags.IEC_UNITS) if s["ram_total_bytes"] else "—"
        z_str = GLib.format_size_full(s["zram_total_bytes"], GLib.FormatSizeFlags.IEC_UNITS) if s["zram_total_bytes"] else f"{self.zram_mib // 1024} GiB"
        ratio_str = f", {fmt_float(s['zram_ratio'], 1)}×" if s["zram_ratio"] else ""
        self.ov_ram_lbl.set_text(f"{ram_str} RAM · {z_str} ZRAM ({s.get('zram_algo', 'zstd')}{ratio_str})")

        # Rootfs summary
        comp = self.storage["btrfs_compress"]
        disc = " + discard=async" if self.storage["btrfs_discard"] else ""
        self.ov_root_lbl.set_text(
            f"{self.storage['root_source']} · {self.storage['root_fstype']}"
            + (f" {comp}{disc}" if comp else "")
        )

        # Health / PSU / Throttling banner
        ctx = self.health_banner.get_style_context()
        for cls in ("lmde-banner-ok", "lmde-banner-warn", "lmde-banner-err"):
            ctx.remove_class(cls)

        th = self.throttled
        undervolt_now = bool(th is not None and (th & 0x1))
        throttled_now = bool(th is not None and (th & 0x4))
        undervolt_ever = bool(th is not None and (th & 0x10000))
        psu_label = (
            _("5V / 5A USB-PD (%(ma)d mA)") % {"ma": self.psu_ma}
            if self.psu_ma >= 5000
            else (
                _("5V / 3A PSU (%(ma)d mA · USB current limited)") % {"ma": self.psu_ma}
                if self.psu_ma > 0
                else _("PSU current unknown")
            )
        )
        if undervolt_now or throttled_now:
            ctx.add_class("lmde-banner-err")
            self.health_icon.set_from_icon_name("dialog-error-symbolic", Gtk.IconSize.MENU)
            self.health_lbl.set_text(_("Warning: Under-voltage or thermal throttling active! · %(psu)s") % {"psu": psu_label})
        elif undervolt_ever or (0 < self.psu_ma < 5000) or is_in_tryboot():
            ctx.add_class("lmde-banner-warn")
            self.health_icon.set_from_icon_name("dialog-warning-symbolic", Gtk.IconSize.MENU)
            extra = _("Past under-voltage recorded") if undervolt_ever else (_("Running in tryboot mode") if is_in_tryboot() else _("Overclocking locked on 3A PSU"))
            self.health_lbl.set_text(f"{extra} · {psu_label}")
        else:
            ctx.add_class("lmde-banner-ok")
            self.health_icon.set_from_icon_name("object-select-symbolic", Gtk.IconSize.MENU)
            self.health_lbl.set_text(_("System healthy · No throttling · %(psu)s") % {"psu": psu_label})

        self.health_code_lbl.set_text(f"throttled=0x{th:x}" if th is not None else "")

    def _reschedule_polling(self):
        if self._poll_id is not None:
            GLib.source_remove(self._poll_id)
            self._poll_id = None

        cur_tab = self.stack.get_visible_child_name()
        if self._window_iconified or cur_tab not in ("overview", "perf"):
            return  # 0 Hz / 0% CPU when minimized or on non-sensor pages!

        interval = 2 if self._window_active else 5
        self._poll_id = GLib.timeout_add_seconds(interval, self._on_poll_tick)

    def _on_poll_tick(self):
        self.sensors = get_live_sensors()
        self._update_sensor_ui()
        return True

    def _on_tab_changed(self, *_args):
        if self.stack.get_visible_child_name() in ("overview", "perf"):
            self.sensors = get_live_sensors()
            self._update_sensor_ui()
        self._reschedule_polling()

    def _on_window_state(self, _win, event):
        mask = Gdk.WindowState.ICONIFIED | Gdk.WindowState.WITHDRAWN
        self._window_iconified = bool(event.new_window_state & mask)
        self._reschedule_polling()
        return False

    def _on_focus_changed(self, *_args):
        self._window_active = self.is_active()
        self._reschedule_polling()

    def _on_key_press(self, _win, event):
        if event.keyval == Gdk.KEY_F5:
            self.sensors = get_live_sensors()
            self.throttled = get_throttled_flags()
            self._update_sensor_ui()
            self._show_toast(_("Sensors refreshed."), Gtk.MessageType.INFO)
            return True
        if (event.state & Gdk.ModifierType.CONTROL_MASK) and event.keyval in (Gdk.KEY_q, Gdk.KEY_Q):
            self.close()
            return True
        return False

    def _on_destroy(self, *_args):
        if self._poll_id is not None:
            GLib.source_remove(self._poll_id)
            self._poll_id = None
        if self._wd_debounce_id is not None:
            GLib.source_remove(self._wd_debounce_id)
            self._wd_debounce_id = None

    @staticmethod
    def _fan_preset_label(preset):
        return {
            "quiet": _("Quiet"),
            "standard": _("Standard"),
            "cool": _("Cool"),
            "custom": _("Custom"),
        }.get(preset, preset)

    @staticmethod
    def _power_profile_label(profile):
        return {
            "power-saver": _("Power Saver"),
            "balanced": _("Balanced"),
            "performance": _("Performance"),
        }.get(profile, profile)

    # ------------------------------------------------------------------
    # Helper Runner (Non-blocking Thread + XApp Taskbar Progress)
    # ------------------------------------------------------------------
    def _set_busy(self, delta):
        self._busy_count = max(0, self._busy_count + delta)
        if HAS_XAPP:
            try:
                self.set_progress_pulse(self._busy_count > 0)
            except Exception:
                pass

    def _run_helper_async(self, payload, on_done):
        self._set_busy(+1)

        def worker():
            res = call_helper(payload)
            GLib.idle_add(finish, res)

        def finish(res):
            self._set_busy(-1)
            on_done(res)
            return False

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _show_widget(widget):
        widget.set_no_show_all(False)
        widget.show_all()
        widget.set_no_show_all(True)

    def _show_toast(self, message, msg_type=Gtk.MessageType.INFO):
        self.toast_bar.set_message_type(msg_type)
        self.toast_lbl.set_text(message)
        self._show_widget(self.toast_bar)

    # ------------------------------------------------------------------
    # Boot Config Pending State & tryboot InfoBar
    # ------------------------------------------------------------------
    def _boot_diff_info(self):
        oc_custom_keys = ("custom_arm_freq", "custom_ov_mv", "custom_v3d_enabled", "custom_v3d_freq")
        fan_custom_keys = ("custom_fan_temps", "custom_fan_speeds", "custom_fan_hyst")
        changed = []
        for k in BOOT_KEYS:
            if k in oc_custom_keys and self.boot_pending["oc_preset"] != "custom":
                continue
            if k in fan_custom_keys and self.boot_pending["fan_preset"] != "custom":
                continue
            if self.boot_pending[k] != self.boot_saved[k]:
                changed.append(k)
        risky_changed = any(
            (k == "oc_preset" and self.boot_pending["oc_preset"] != "stock")
            or (k in oc_custom_keys and self.boot_pending["oc_preset"] == "custom")
            or (k in ("pcie_gen3", "usb_max_current") and bool(self.boot_pending[k]))
            for k in changed
        )
        return changed, risky_changed

    def _set_boot_key(self, key, value):
        if self._syncing_ui:
            return
        self.boot_pending[key] = value
        if key == "usb_max_current":
            self._sync_controls_from_state()
        self._update_reboot_bar()

    def _update_reboot_bar(self):
        changed, needs_tryboot = self._boot_diff_info()
        if not changed:
            self.reboot_bar.hide()
            return

        if needs_tryboot:
            self.reboot_bar_lbl.set_text(
                _(
                    "Pending hardware changes will be verified safely via Pi 5 tryboot "
                    "(60-second confirmation with automatic rollback to config.txt)."
                )
            )
            self.btn_apply_boot.set_label(_("_Test Boot (tryboot)"))
        else:
            self.reboot_bar_lbl.set_text(
                _("Pending boot configuration changes will take effect after restarting.")
            )
            self.btn_apply_boot.set_label(_("_Save & Restart…"))
        self._show_widget(self.reboot_bar)

    def _on_reboot_bar_response(self, _bar, response_id):
        if response_id == Gtk.ResponseType.CANCEL:
            self.boot_pending = self._clone_boot_dict(self.boot_saved)
            self._sync_controls_from_state()
            self._update_reboot_bar()
            self._show_toast(_("Pending boot changes reverted."), Gtk.MessageType.INFO)
            return

        if response_id == Gtk.ResponseType.APPLY:
            _changed, needs_tryboot = self._boot_diff_info()
            dlg = Gtk.MessageDialog(
                transient_for=self,
                modal=True,
                message_type=Gtk.MessageType.QUESTION,
                buttons=Gtk.ButtonsType.NONE,
                text=_("Start Pi 5 Test Boot (tryboot)?") if needs_tryboot else _("Save changes and restart now?"),
            )
            if needs_tryboot:
                dlg.format_secondary_text(
                    _(
                        "The new settings will be written to /boot/firmware/tryboot.txt while keeping "
                        "config.txt untouched. After login, you will have 60 seconds to confirm before "
                        "automatic rollback."
                    )
                )
                dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
                ok_btn = dlg.add_button(_("_Test Boot Now"), Gtk.ResponseType.OK)
            else:
                dlg.format_secondary_text(
                    _("Your updated settings will be saved atomically to /boot/firmware/config.txt.")
                )
                dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
                dlg.add_button(_("Save Only (Restart Later)"), Gtk.ResponseType.ACCEPT)
                ok_btn = dlg.add_button(_("_Save & Restart"), Gtk.ResponseType.OK)
            ok_btn.get_style_context().add_class("suggested-action")

            resp = dlg.run()
            dlg.destroy()
            if resp not in (Gtk.ResponseType.OK, Gtk.ResponseType.ACCEPT):
                return

            payload = {"action": "apply_boot_config", "mode": "tryboot" if needs_tryboot else "commit"}
            payload.update(self.boot_pending)
            payload["reboot_now"] = resp == Gtk.ResponseType.OK

            def done(res):
                if res.get("ok"):
                    if not payload["reboot_now"]:
                        self.boot_saved = parse_boot_config()
                        self.boot_pending = self._clone_boot_dict(self.boot_saved)
                        self.btn_restore_bak.set_sensitive(self.boot_saved.get("has_backup", False))
                        self._sync_controls_from_state()
                        self._update_reboot_bar()
                        self._show_toast(_("Saved to /boot/firmware/config.txt. Restart to apply."), Gtk.MessageType.INFO)
                elif not res.get("cancelled"):
                    self._show_toast(res.get("error") or _("Failed to apply boot settings."), Gtk.MessageType.ERROR)

            self._run_helper_async(payload, done)

    # ------------------------------------------------------------------
    # Control Callbacks
    # ------------------------------------------------------------------
    def _on_copy_report(self, _btn):
        report = build_system_report(
            self.sensors,
            self.storage,
            self.eeprom,
            self.throttled,
            self.psu_ma,
            self.lmde_pkgs,
            self.power_client.active_profile,
            v3d_info=self.v3d_info,
        )
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_text(report, -1)
        self._show_toast(_("System report copied to clipboard."), Gtk.MessageType.INFO)

    def _on_dbus_power_changed(self, profile, _degraded):
        def _upd():
            self._syncing_ui = True
            self._set_power_btn(profile)
            self._syncing_ui = False
            return False

        GLib.idle_add(_upd)

    def _on_power_profile_selected(self, profile):
        if self._syncing_ui:
            return
        ok_flag, err = self.power_client.set_profile(profile)
        if ok_flag:
            self._show_toast(
                _("Power profile switched to '%(profile)s'.") % {"profile": self._power_profile_label(profile)},
                Gtk.MessageType.INFO,
            )
        else:
            self._sync_controls_from_state()
            self._show_toast(err or _("Failed to switch power profile."), Gtk.MessageType.ERROR)

    def _on_oc_selected(self, preset):
        if self._syncing_ui:
            return
        prev = self.boot_pending["oc_preset"]
        if preset == "custom" and prev in OC_PRESET_DEFAULTS and self.boot_saved["oc_preset"] != "custom":
            arm_def, ov_def = OC_PRESET_DEFAULTS[prev]
            self.boot_pending["custom_arm_freq"] = arm_def
            self.boot_pending["custom_ov_mv"] = ov_def
        self.boot_pending["oc_preset"] = preset
        self._sync_controls_from_state()
        self._update_reboot_bar()

    def _on_custom_oc_changed(self, *_args):
        if self._syncing_ui:
            return
        self.boot_pending["oc_preset"] = "custom"
        self.boot_pending["custom_arm_freq"] = int(self.spin_arm_freq.get_value())
        self.boot_pending["custom_ov_mv"] = int(self.spin_ov_mv.get_value())
        v3d_on = bool(self.sw_v3d_custom.get_active())
        self.boot_pending["custom_v3d_enabled"] = v3d_on
        self.boot_pending["custom_v3d_freq"] = int(self.spin_v3d_freq.get_value())
        self.spin_v3d_freq.set_sensitive(v3d_on and self.sw_v3d_custom.get_sensitive())
        self._update_reboot_bar()

    def _on_fan_selected(self, preset):
        if self._syncing_ui:
            return
        prev = self.boot_pending["fan_preset"]
        if preset == "custom" and prev in FAN_PRESET_DEFAULTS and self.boot_saved["fan_preset"] != "custom":
            t_def, s_def, h_def = FAN_PRESET_DEFAULTS[prev]
            self.boot_pending["custom_fan_temps"] = list(t_def)
            self.boot_pending["custom_fan_speeds"] = list(s_def)
            self.boot_pending["custom_fan_hyst"] = h_def
        self.boot_pending["fan_preset"] = preset
        self._sync_controls_from_state()
        self._update_reboot_bar()

    def _on_custom_fan_changed(self, _widget, changed_idx):
        if self._syncing_ui:
            return
        temps = [int(sp.get_value()) for sp in self.fan_temp_spins]
        speeds = [int(sp.get_value()) for sp in self.fan_speed_spins]
        hyst = int(self.spin_fan_hyst.get_value())

        # Keep temperatures strictly ascending (>= 2 C step) within 30..80 C
        if 0 <= changed_idx < 4:
            for i in range(changed_idx + 1, 4):
                if temps[i] < temps[i - 1] + 2:
                    temps[i] = min(80, temps[i - 1] + 2)
            for i in range(changed_idx - 1, -1, -1):
                if temps[i] > temps[i + 1] - 2:
                    temps[i] = max(30, temps[i + 1] - 2)
            # Final forward/backward clamp so all 4 stages always stay strictly ordered
            for i in range(1, 4):
                if temps[i] < temps[i - 1] + 2:
                    temps[i] = min(80, temps[i - 1] + 2)
            for i in range(2, -1, -1):
                if temps[i] > temps[i + 1] - 2:
                    temps[i] = max(30, temps[i + 1] - 2)

            # Keep speeds non-decreasing with Stage 4 thermal safety floor >= 60%
            speeds[3] = max(60, speeds[3])
            for i in range(changed_idx + 1, 4):
                if speeds[i] < speeds[i - 1]:
                    speeds[i] = speeds[i - 1]
            for i in range(changed_idx - 1, -1, -1):
                if speeds[i] > speeds[i + 1]:
                    speeds[i] = speeds[i + 1]

        self._syncing_ui = True
        try:
            for i in range(4):
                self.fan_temp_spins[i].set_value(temps[i])
                self.fan_speed_spins[i].set_value(speeds[i])
        finally:
            self._syncing_ui = False

        self.boot_pending["fan_preset"] = "custom"
        self.boot_pending["custom_fan_temps"] = temps
        self.boot_pending["custom_fan_speeds"] = speeds
        self.boot_pending["custom_fan_hyst"] = hyst
        self._update_reboot_bar()

    def _on_test_fan_live(self, _btn):
        preset = self.boot_pending["fan_preset"]
        payload = {"action": "test_fan_live", "fan_preset": preset}
        if preset == "custom":
            payload["custom_fan_temps"] = list(self.boot_pending["custom_fan_temps"])
            payload["custom_fan_speeds"] = list(self.boot_pending["custom_fan_speeds"])
            payload["custom_fan_hyst"] = int(self.boot_pending["custom_fan_hyst"])

        def done(res):
            if res.get("ok"):
                self._show_toast(
                    _("Fan curve '%(preset)s' applied live via sysfs (save & restart to persist).")
                    % {"preset": self._fan_preset_label(preset)},
                    Gtk.MessageType.INFO,
                )
            elif not res.get("cancelled"):
                self._show_toast(res.get("error") or _("Failed to update live fan trip points."), Gtk.MessageType.ERROR)

        self._run_helper_async(payload, done)

    def _on_thermal_wd_changed(self, *_args):
        if self._syncing_ui:
            return
        # Debounce rapid SpinButton +/- clicks so we never trigger concurrent pkexec prompts
        if self._wd_debounce_id is not None:
            GLib.source_remove(self._wd_debounce_id)
        self._wd_debounce_id = GLib.timeout_add(650, self._flush_thermal_wd)

    def _flush_thermal_wd(self):
        self._wd_debounce_id = None
        self._on_suspend_changed()
        return False

    def _on_suspend_changed(self, *_args):
        if self._syncing_ui:
            return
        wake_in = self.sw_wake_input.get_active()
        radios = self.sw_sleep_radios.get_active()
        settings = {
            "WAKE_ON_KEYBOARD": wake_in,
            "WAKE_ON_MOUSE_CLICK": wake_in,
            "SLEEP_WIFI_RFKILL": radios,
            "SLEEP_BLUETOOTH_RFKILL": radios,
            "SLEEP_FAN_SILENT": self.sw_sleep_fan.get_active(),
            "SLEEP_NVME_POWERSAVE": self.sw_sleep_nvme.get_active(),
            "SLEEP_SD_SLOT_POWERSAVE": False if self.storage["root_on_sd"] else self.sw_sleep_sd.get_active(),
            "WATCHDOG_THERMAL_ENABLE": True,
            "WATCHDOG_THERMAL_TEMP_MC": int(self.spin_thermal_wd.get_value()) * 1000,
        }

        def done(res):
            if res.get("ok"):
                self.suspend_cfg.update(settings)
                self._show_toast(_("Standby settings saved."), Gtk.MessageType.INFO)
            else:
                self.suspend_cfg = parse_suspend_config()
                self._sync_controls_from_state()
                if not res.get("cancelled"):
                    self._show_toast(res.get("error") or _("Failed to save standby settings."), Gtk.MessageType.ERROR)

        self._run_helper_async({"action": "apply_suspend", "settings": settings}, done)

    def _on_zram_selected(self, max_mib):
        if self._syncing_ui:
            return

        def done(res):
            if res.get("ok"):
                self.zram_mib = max_mib
                msg = (
                    _("ZRAM limit set to %(gb)d GB (applied immediately).")
                    if res.get("applied_live")
                    else _("ZRAM limit set to %(gb)d GB (takes effect after restart).")
                ) % {"gb": max_mib // 1024}
                self._show_toast(msg, Gtk.MessageType.INFO)
            else:
                self._sync_controls_from_state()
                if not res.get("cancelled"):
                    self._show_toast(res.get("error") or _("Failed to update ZRAM configuration."), Gtk.MessageType.ERROR)

        self._run_helper_async({"action": "apply_zram", "max_mib": max_mib}, done)

    def _on_eeprom_changed(self, *_args):
        if self._syncing_ui:
            return
        boot_order = self.combo_boot_order.get_active_id() or "keep"
        poh = self.sw_power_off_halt.get_active()

        def done(res):
            if res.get("ok"):
                self.eeprom["boot_order"] = boot_order
                self.eeprom["power_off_on_halt"] = poh
                eff_bo = res.get("boot_order") or self.eeprom.get("boot_order_custom") or boot_order
                self._show_toast(
                    _("EEPROM configuration staged (BOOT_ORDER=%(bo)s). Restart to apply.") % {"bo": eff_bo},
                    Gtk.MessageType.INFO,
                )
            else:
                self._sync_controls_from_state()
                if not res.get("cancelled"):
                    self._show_toast(res.get("error") or _("Failed to update EEPROM configuration."), Gtk.MessageType.ERROR)

        self._run_helper_async(
            {"action": "apply_eeprom", "boot_order": boot_order, "power_off_on_halt": poh},
            done,
        )

    def _on_eeprom_update(self, apply_now=False):
        self.btn_eep_check.set_sensitive(False)
        self.btn_eep_apply.set_sensitive(False)

        def done(res):
            self.btn_eep_check.set_sensitive(True)
            self.btn_eep_apply.set_sensitive(True)
            if not res.get("ok"):
                if not res.get("cancelled"):
                    self._show_toast(res.get("error") or _("EEPROM check failed."), Gtk.MessageType.ERROR)
                return
            if apply_now:
                self.btn_eep_apply.hide()
                self._show_toast(_("EEPROM bootloader update staged. Restart to flash."), Gtk.MessageType.INFO)
            elif res.get("update_available"):
                self._show_widget(self.btn_eep_apply)
                self._show_toast(_("A newer SPI-EEPROM bootloader update is available."), Gtk.MessageType.WARNING)
            else:
                self.btn_eep_apply.hide()
                self._show_toast(_("SPI-EEPROM bootloader is already up to date."), Gtk.MessageType.INFO)

        self._run_helper_async({"action": "eeprom_update", "apply": apply_now}, done)

    def _on_beta_repo_toggled(self, sw, _pspec):
        if self._syncing_ui:
            return
        desired = sw.get_active()
        sw.set_sensitive(False)
        self._show_toast(
            _("Updating APT package lists…"),
            Gtk.MessageType.INFO,
        )

        def done(res):
            sw.set_sensitive(True)
            if res.get("ok"):
                self.beta_enabled = desired
                if desired:
                    self._show_widget(self.beta_action_row)
                    self._show_toast(
                        _("Raspberry Pi Beta repository enabled and APT lists updated."),
                        Gtk.MessageType.INFO,
                    )
                else:
                    self.beta_action_row.hide()
                    self._show_toast(
                        _("Raspberry Pi Beta repository disabled. New updates will use the stable channel again."),
                        Gtk.MessageType.INFO,
                    )
            else:
                self._syncing_ui = True
                sw.set_active(self.beta_enabled)
                self._syncing_ui = False
                if not res.get("cancelled"):
                    self._show_toast(res.get("error") or _("Failed to update APT sources."), Gtk.MessageType.ERROR)

        self._run_helper_async({"action": "set_rpi_beta_repo", "enabled": desired}, done)

    def _on_open_mintupdate(self, _btn):
        cmd = shutil.which("mintupdate") or "/usr/bin/mintupdate"
        if os.path.isfile(cmd):
            subprocess.Popen([cmd], start_new_session=True)
        else:
            self._show_toast(_("Linux Mint Update Manager (mintupdate) is not installed."), Gtk.MessageType.WARNING)

    def _on_view_config_txt(self, _btn):
        cfg = parse_boot_config()
        dlg = Gtk.Dialog(
            title="/boot/firmware/config.txt",
            transient_for=self,
            modal=True,
        )
        dlg.set_default_size(640, 440)
        dlg.add_button(_("_Close"), Gtk.ResponseType.CLOSE)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_monospace(True)
        tv.set_left_margin(10)
        tv.set_right_margin(10)
        tv.set_top_margin(8)
        tv.set_bottom_margin(8)
        tv.get_buffer().set_text(cfg.get("raw_text") or _("(File not found)"))
        sw.add(tv)
        dlg.get_content_area().pack_start(sw, True, True, 0)
        dlg.show_all()
        dlg.run()
        dlg.destroy()

    def _on_restore_backup(self, _btn):
        dlg = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.YES_NO,
            text=_("Restore Last-Known-Good config.txt backup?"),
        )
        dlg.format_secondary_text(
            _("This replaces /boot/firmware/config.txt with /boot/firmware/config.txt.lmde-lkg.")
        )
        resp = dlg.run()
        dlg.destroy()
        if resp != Gtk.ResponseType.YES:
            return

        def done(res):
            if res.get("ok"):
                self.boot_saved = parse_boot_config()
                self.boot_pending = self._clone_boot_dict(self.boot_saved)
                self._sync_controls_from_state()
                self._update_reboot_bar()
                self._show_toast(_("Backup restored. Restart to apply."), Gtk.MessageType.INFO)
            elif not res.get("cancelled"):
                self._show_toast(res.get("error") or _("Failed to restore backup."), Gtk.MessageType.ERROR)

        self._run_helper_async({"action": "restore_boot_backup"}, done)


class PiSettingsApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.win = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        init_i18n()
        init_theme_and_icons()

    def do_activate(self):
        if self.win is None:
            self.win = PiSettingsWindow(self)
            self.win.show_all()
            self.win._sync_controls_from_state()
            self.win._update_reboot_bar()
        self.win.present()


def run_app(argv):
    app = PiSettingsApp()
    return app.run(argv)
