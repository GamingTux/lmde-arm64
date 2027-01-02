# SPDX-License-Identifier: GPL-2.0-or-later
"""Main native Linux Mint 7 (GTK3 + XApp + xapp.SettingsWidgets) app for lmde-pi-settings 2.0."""

import copy
import os
import re
import shutil
import subprocess
import threading

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from __init__ import APP_ID
from backend import (
    CPU_PRESET_VALUES,
    PowerProfilesClient,
    build_system_report,
    call_helper,
    get_board_model,
    get_configured_zram_mib,
    get_eeprom_info,
    get_graphics_info,
    get_kernel_4k_info,
    get_kernel_info,
    get_live_sensors,
    get_lmde_kernel_catalog,
    get_lmde_pkg_count,
    get_psu_max_current_ma,
    get_soc_stepping_info,
    get_storage_info,
    get_throttled_flags,
    get_usb_max_current_active,
    get_v3d_clock_info,
    get_zram_plan,
    has_pcie_bus,
    has_pwm_fan,
    is_in_tryboot,
    is_rpi_beta_repo_enabled,
    match_cpu_preset,
    match_v3d_preset,
    parse_boot_config,
    parse_suspend_config,
)
from i18n import _, fmt_float, fmt_int, init_i18n
from widgets import (
    HAS_XAPP,
    ClampBox,
    FanCurveWidget,
    XApp,
    Xs,
    add_section,
    apply_tabular_numerals,
    init_theme_and_icons,
    make_linked_buttons,
    make_page,
    make_row,
    make_slider_row,
    make_symbolic_icon,
)

BOOT_KEYS = (
    "oc_preset",
    "custom_arm_freq",
    "custom_ov_mv",
    "v3d_preset",
    "v3d_freq",
    "fan_preset",
    "custom_fan_temps",
    "custom_fan_speeds",
    "custom_fan_hyst",
    "pcie_gen3",
    "i2c",
    "spi",
    "i2s",
    "uart0",
    "camera_auto_detect",
    "display_auto_detect",
    "onboard_wifi",
    "onboard_bt",
    "leds_off",
    "usb_max_current",
    "kernel_variant",
)

FAN_PRESET_DEFAULTS = {
    "quiet": ([55, 65, 72, 78], [29, 49, 69, 98], 5),
    "standard": ([50, 60, 68, 75], [29, 49, 69, 98], 5),
    "cool": ([42, 52, 60, 68], [37, 59, 78, 100], 5),
}


class PiSettingsWindow(XApp.GtkWindow if HAS_XAPP else Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=_("Raspberry Pi Settings"))
        self.set_default_size(920, 640)
        self.set_size_request(740, 500)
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
        self.gfx_info = get_graphics_info()
        self.kernel_4k = get_kernel_4k_info()
        self.kernel_catalog = get_lmde_kernel_catalog()
        self.eeprom = get_eeprom_info()
        self.lmde_pkgs = get_lmde_pkg_count()
        self.fan_hw = has_pwm_fan()
        self.pcie_hw = has_pcie_bus()

        # First pass parse to know if v3d_freq= is explicitly set, then resolve stepping
        pre_boot = parse_boot_config()
        self.stepping = get_soc_stepping_info(
            config_v3d_explicit=pre_boot["v3d_explicit"],
            v3d_info=self.v3d_info,
        )
        self.boot_saved = parse_boot_config(stepping_info=self.stepping)
        self.boot_pending = self._clone_boot_dict(self.boot_saved)

        self.suspend_cfg = parse_suspend_config()
        self.zram_mib = get_configured_zram_mib()
        self.beta_enabled = is_rpi_beta_repo_enabled()
        self.sensors = get_live_sensors()
        self.zram_plan = get_zram_plan(self.sensors["ram_total_bytes"], current_mib=self.zram_mib)

        self.power_client = PowerProfilesClient(on_change_cb=self._on_dbus_power_changed)

        self._build_ui()
        self._sync_controls_from_state()
        self._update_sensor_ui()
        self._update_reboot_bar()

        self.connect("window-state-event", self._on_window_state)
        self.connect("notify::is-active", self._on_focus_changed)
        self.connect("key-press-event", self._on_key_press)
        self.connect("destroy", self._on_destroy)

        self._reschedule_polling()

    # ------------------------------------------------------------------
    # Top-level Chrome (Mint-Y SSD Window + XApp.StackSidebar)
    # ------------------------------------------------------------------
    def _build_ui(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(root)

        # 1. Top Reboot / tryboot InfoBar
        self.reboot_bar = Gtk.InfoBar()
        self.reboot_bar.set_message_type(Gtk.MessageType.WARNING)
        self.reboot_bar.set_no_show_all(True)

        rb_content = self.reboot_bar.get_content_area()
        rb_icon = make_symbolic_icon(["xsi-reboot-symbolic", "system-reboot-symbolic"], Gtk.IconSize.MENU)
        self.reboot_bar_lbl = Gtk.Label(xalign=0.0)
        self.reboot_bar_lbl.set_line_wrap(True)
        rb_content.pack_start(rb_icon, False, False, 0)
        rb_content.pack_start(self.reboot_bar_lbl, True, True, 0)

        self.btn_revert = self.reboot_bar.add_button(_("_Revert"), Gtk.ResponseType.CANCEL)
        self.btn_apply_boot = self.reboot_bar.add_button(_("_Restart Now…"), Gtk.ResponseType.APPLY)
        self.btn_apply_boot.get_style_context().add_class("suggested-action")
        self.reboot_bar.connect("response", self._on_reboot_bar_response)
        root.pack_start(self.reboot_bar, False, False, 0)

        # 2. Inline transient toast bar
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
        self.stack.set_transition_duration(140)
        self.stack.connect("notify::visible-child-name", self._on_tab_changed)

        self.sidebar = XApp.StackSidebar() if HAS_XAPP else Gtk.StackSidebar()
        self.sidebar.set_stack(self.stack)
        self.sidebar.set_size_request(215, -1)

        main_hbox.pack_start(self.sidebar, False, False, 0)
        main_hbox.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        main_hbox.pack_start(self.stack, True, True, 0)

        eep_has_upd = bool(
            self.eeprom.get("stable_update_available") or self.eeprom.get("beta_update_available")
        )
        boot_title = f"{_('Bootloader')}  ●" if eep_has_upd else _("Bootloader")

        self._add_stack_page("overview", _("Overview"), "computer-symbolic", self._build_overview_page())
        self._add_stack_page("cpu", _("CPU"), "xsi-cpu-symbolic", self._build_cpu_page())
        self._add_stack_page("gpu", _("GPU"), "xsi-video-display-symbolic", self._build_gpu_page())
        self._add_stack_page("fan", _("Fan"), "lmde-pi-fan-symbolic", self._build_fan_page())
        self._add_stack_page("standby", _("Standby"), "xsi-night-light-symbolic", self._build_standby_page())
        self._add_stack_page("storage", _("Storage"), "xsi-drive-harddisk-solidstate-symbolic", self._build_storage_page())
        self._add_stack_page("interfaces", _("Interfaces"), "xsi-usb-symbolic", self._build_interfaces_page())
        self._add_stack_page("kernel", _("Kernel & Updates"), "xsi-applications-system-symbolic", self._build_kernel_page())
        self._add_stack_page("bootloader", boot_title, "xsi-boot-menu-symbolic", self._build_bootloader_page())

    def _add_stack_page(self, name, title, icon_name, content_page):
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        clamp = ClampBox(max_width=740)
        clamp.add(content_page)
        sw.add(clamp)

        self.stack.add_titled(sw, name, title)
        self.stack.child_set_property(sw, "icon-name", icon_name)

    # ------------------------------------------------------------------
    # TAB 1: Overview
    # ------------------------------------------------------------------
    def _build_overview_page(self):
        page = make_page()

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        model_lbl = Gtk.Label(xalign=0.0)
        model_lbl.set_markup(f"<b>{GLib.markup_escape_text(get_board_model())}</b>")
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
            _("SoC Temperature"), icon_names=["xsi-temperature-symbolic", "lmde-pi-temp-symbolic"], with_bar=True
        )
        tile_cpu, self.tile_cpu_val, self.tile_cpu_sub, _u1 = self._make_sensor_tile(
            _("CPU Clock"), icon_names=["xsi-cpu-symbolic", "lmde-pi-chip-symbolic"]
        )
        tile_fan, self.tile_fan_val, self.tile_fan_sub, _u2 = self._make_sensor_tile(
            _("Cooling"), icon_names=["lmde-pi-fan-symbolic", "weather-windy-symbolic"]
        )
        tile_aux, self.tile_aux_val, self.tile_aux_sub, _u3 = self._make_sensor_tile(
            _("NVMe & RP1"), icon_names=["xsi-drive-harddisk-solidstate-symbolic", "drive-harddisk-symbolic"]
        )

        grid.attach(tile_soc, 0, 0, 1, 1)
        grid.attach(tile_cpu, 1, 0, 1, 1)
        grid.attach(tile_fan, 2, 0, 1, 1)
        grid.attach(tile_aux, 3, 0, 1, 1)
        page.pack_start(grid, False, False, 0)

        sec = add_section(page, _("System & Storage"))
        self.ov_ram_lbl = Gtk.Label(xalign=1.0)
        self.ov_ram_lbl.get_style_context().add_class("dim-label")
        self.ov_ram_lbl.get_style_context().add_class("lmde-mono")
        apply_tabular_numerals(self.ov_ram_lbl)
        sec.add_row(make_row(_("Memory & ZRAM"), control=self.ov_ram_lbl)[0])

        self.ov_root_lbl = Gtk.Label(xalign=1.0)
        self.ov_root_lbl.get_style_context().add_class("dim-label")
        self.ov_root_lbl.get_style_context().add_class("lmde-mono")
        sec.add_row(make_row(_("Boot Drive & Filesystem"), control=self.ov_root_lbl)[0])

        preempt_lbl = Gtk.Label(
            label=_("CONFIG_PREEMPT=y (built-in)") if preempt else _("Standard"),
            xalign=1.0,
        )
        preempt_lbl.get_style_context().add_class("dim-label")
        preempt_lbl.get_style_context().add_class("lmde-mono")
        sec.add_row(make_row(_("Kernel Preemption"), control=preempt_lbl)[0])

        pkgs_lbl = Gtk.Label(
            label=_("%(count)d packages (+c0pi5)") % {"count": self.lmde_pkgs},
            xalign=1.0,
        )
        pkgs_lbl.get_style_context().add_class("dim-label")
        pkgs_lbl.get_style_context().add_class("lmde-mono")
        sec.add_row(make_row(_("Optimized LMDE Packages"), control=pkgs_lbl)[0])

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
        lbl_s.set_ellipsize(3)
        box.pack_start(lbl_s, False, False, 0)

        frame.add(box)
        return frame, lbl_v, lbl_s, bar

    # ------------------------------------------------------------------
    # TAB 2: CPU
    # ------------------------------------------------------------------
    def _build_cpu_page(self):
        page = make_page()

        # Section 1: Power Profile (instant, D-Bus)
        sec_prof = add_section(page, 
            _("Power Profile"),
            _("Instant · no password · synced with Cinnamon Power Applet"),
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
            make_row(
                _("Active Power Profile"),
                _("Controls CPU governor and boost behavior via rpi-power-profiles."),
                control=prof_box,
            )[0]
        )

        # 3A PSU safety warning banner
        self.cpu_psu_warn = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.cpu_psu_warn.get_style_context().add_class("lmde-banner-err")
        self.cpu_psu_warn.set_no_show_all(True)
        self.cpu_psu_warn.pack_start(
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
        self.cpu_psu_warn.pack_start(warn_lbl, True, True, 0)
        page.pack_start(self.cpu_psu_warn, False, False, 0)

        # Section 2: Clock & Voltage (always-visible sliders + two-way preset sync)
        sec_oc = add_section(page, 
            _("Clock & Voltage"),
            _("Protected via Pi 5 tryboot (60-second confirmation with automatic rollback)"),
        )

        self.combo_cpu_preset = Gtk.ComboBoxText()
        self.combo_cpu_preset.append("stock", _("Standard (2.4 GHz · 0 mV)"))
        self.combo_cpu_preset.append("undervolt", _("Undervolt (2.4 GHz · −20 mV)"))
        self.combo_cpu_preset.append("mild", _("Moderate (2.6 GHz · 0 mV)"))
        self.combo_cpu_preset.append("perf", _("Performance (2.8 GHz · +25 mV)"))
        self.combo_cpu_preset.append("custom", _("Custom"))
        self.combo_cpu_preset.connect("changed", self._on_cpu_preset_changed)
        sec_oc.add_row(
            make_row(
                _("Clock & Voltage Profile"),
                _("Preserves DVFS (never writes legacy over_voltage)."),
                control=self.combo_cpu_preset,
            )[0]
        )

        row_freq, self.scale_arm_freq, self.lbl_arm_freq, _sf = make_slider_row(
            _("CPU Maximum Clock (arm_freq)"),
            _("Default: 2400 MHz · Range: 1800–3200 MHz (50 MHz steps)"),
            1800,
            3200,
            50,
            "MHz",
            self._on_cpu_slider_changed,
            signed=False,
        )
        sec_oc.add_row(row_freq)

        row_ov, self.scale_ov_mv, self.lbl_ov_mv, _so = make_slider_row(
            _("Voltage Offset (over_voltage_delta)"),
            _("Range: −50 to +60 mV (5 mV steps) · Firmware safely caps VDD_CORE at 1.00 V"),
            -50,
            60,
            5,
            "mV",
            self._on_cpu_slider_changed,
            signed=True,
        )
        sec_oc.add_row(row_ov)

        self.cpu_hint_lbl = sec_oc.add_note("")
        self.cpu_hint_lbl.get_style_context().add_class("dim-label")
        self.cpu_hint_lbl.set_no_show_all(True)

        return page

    # ------------------------------------------------------------------
    # TAB 3: GPU
    # ------------------------------------------------------------------
    def _build_gpu_page(self):
        page = make_page()
        sp = self.stepping

        # Section 1: VideoCore VII Status
        sec_st = add_section(page, 
            _("VideoCore VII Status"),
            _("Detected SoC stepping, stock clock, and active graphics stack"),
        )
        step_lbl = Gtk.Label(
            label=_("BCM2712 %(step)s (%(rev)s) · Stock %(mhz)d MHz")
            % {"step": sp["stepping"], "rev": sp["rev_label"], "mhz": sp["stock_v3d_mhz"]},
            xalign=1.0,
        )
        step_lbl.get_style_context().add_class("dim-label")
        step_lbl.get_style_context().add_class("lmde-mono")
        sec_st.add_row(make_row(_("Detected SoC Stepping"), control=step_lbl)[0])

        cur_v3d = self.v3d_info.get("configured_mhz") or self.v3d_info.get("live_mhz") or sp["stock_v3d_mhz"]
        v3d_lbl = Gtk.Label(
            label=_("%(mhz)d MHz") % {"mhz": cur_v3d},
            xalign=1.0,
        )
        v3d_lbl.get_style_context().add_class("dim-label")
        v3d_lbl.get_style_context().add_class("lmde-mono")
        sec_st.add_row(make_row(_("Active V3D 3D Clock"), control=v3d_lbl)[0])

        mesa_lbl = Gtk.Label(label=self.gfx_info["mesa"], xalign=1.0)
        mesa_lbl.get_style_context().add_class("dim-label")
        mesa_lbl.get_style_context().add_class("lmde-mono")
        sec_st.add_row(make_row(_("Graphics Driver"), control=mesa_lbl)[0])

        gtk4_lbl = Gtk.Label(label=self.gfx_info["gtk4_renderer"], xalign=1.0)
        gtk4_lbl.get_style_context().add_class("dim-label")
        gtk4_lbl.get_style_context().add_class("lmde-mono")
        sec_st.add_row(make_row(_("GTK4 Renderer"), control=gtk4_lbl)[0])

        # 3A PSU warning banner
        self.gpu_psu_warn = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.gpu_psu_warn.get_style_context().add_class("lmde-banner-err")
        self.gpu_psu_warn.set_no_show_all(True)
        self.gpu_psu_warn.pack_start(
            make_symbolic_icon(["dialog-warning-symbolic"], Gtk.IconSize.MENU), False, False, 0
        )
        gwarn = Gtk.Label(
            label=_("3A power supply detected (< 5000 mA): GPU overclocking above stock clock is disabled."),
            xalign=0.0,
        )
        gwarn.set_line_wrap(True)
        self.gpu_psu_warn.pack_start(gwarn, True, True, 0)
        page.pack_start(self.gpu_psu_warn, False, False, 0)

        # Section 2: 3D GPU Clock (v3d_freq)
        sec_gpu = add_section(page, 
            _("3D GPU Clock (v3d_freq)"),
            _("Only sets v3d_freq (never legacy gpu_freq) · Core, ISP & HEVC remain untouched · tryboot"),
        )

        p = sp["v3d_presets"]
        self.combo_v3d_preset = Gtk.ComboBoxText()
        self.combo_v3d_preset.append("stock", _("Standard (%(mhz)d MHz · Firmware)") % {"mhz": p["stock"]})
        self.combo_v3d_preset.append("mild", _("Moderate (%(mhz)d MHz)") % {"mhz": p["mild"]})
        self.combo_v3d_preset.append("perf", _("Performance (%(mhz)d MHz)") % {"mhz": p["perf"]})
        self.combo_v3d_preset.append("custom", _("Custom"))
        self.combo_v3d_preset.connect("changed", self._on_v3d_preset_changed)
        sec_gpu.add_row(
            make_row(
                _("3D GPU Profile"),
                _("Automatically tailored to your detected BCM2712 stepping."),
                control=self.combo_v3d_preset,
            )[0]
        )

        row_v3d, self.scale_v3d_freq, self.lbl_v3d_freq, _sv = make_slider_row(
            _("3D GPU Clock (v3d_freq)"),
            _("Stock: %(stock)d MHz · Range: 800–%(max)d MHz (25 MHz steps)")
            % {"stock": sp["stock_v3d_mhz"], "max": sp["v3d_max_mhz"]},
            800,
            sp["v3d_max_mhz"],
            25,
            "MHz",
            self._on_v3d_slider_changed,
            signed=False,
        )
        sec_gpu.add_row(row_v3d)

        self.gpu_hint_lbl = sec_gpu.add_note("")
        self.gpu_hint_lbl.get_style_context().add_class("dim-label")
        self.gpu_hint_lbl.set_no_show_all(True)

        return page

    # ------------------------------------------------------------------
    # TAB 4: Fan
    # ------------------------------------------------------------------
    def _build_fan_page(self):
        page = make_page()

        if not self.fan_hw:
            sec = add_section(page, _("Cooling"))
            passive_lbl = Gtk.Label(
                label=_("No PWM cooling fan (pwmfan) detected — system is running with passive cooling."),
                xalign=0.0,
            )
            passive_lbl.get_style_context().add_class("dim-label")
            passive_lbl.set_line_wrap(True)
            row = Xs.SettingsWidget()
            row.set_border_width(8)
            row.pack_start(passive_lbl, True, True, 0)
            sec.add_row(row)
            self.fan_live_lbl = None
            self.combo_fan_preset = None
            self.fan_curve_widget = None
            self.fan_custom_rev = None
            self.fan_temp_spins = []
            self.fan_speed_spins = []
            self.spin_fan_hyst = None
            return page

        # Section 1: Cooling Status & Live Test
        sec_st = add_section(page, 
            _("Cooling Status & Live Test"),
            _("Live readings from the Raspberry Pi Active Cooler (pwmfan)"),
        )
        btn_test = Gtk.Button(label=_("Test Live (sysfs)"))
        btn_test.connect("clicked", self._on_test_fan_live)
        row_live, _tl, self.fan_live_lbl = make_row(
            _("Current Temperature & Fan Speed"),
            "—",
            control=btn_test,
        )
        sec_st.add_row(row_live)

        # Section 2: PWM Fan Curve + Cairo Graph + Collapsible 4-Stage Editor
        sec_fan = add_section(page, 
            _("PWM Fan Curve (pwmfan)"),
            _("Configures the 4 native Pi 5 Device Tree fan stages (dtparam=fan_temp0..3)"),
        )

        self.combo_fan_preset = Gtk.ComboBoxText()
        self.combo_fan_preset.append("quiet", _("Quiet (55–78 °C)"))
        self.combo_fan_preset.append("standard", _("Standard (50–75 °C)"))
        self.combo_fan_preset.append("cool", _("Cool (42–68 °C)"))
        self.combo_fan_preset.append("custom", _("Custom"))
        self.combo_fan_preset.connect("changed", self._on_fan_preset_changed)
        sec_fan.add_row(
            make_row(
                _("Fan Profile"),
                _("Choose a balanced preset or customize all 4 temperature stages."),
                control=self.combo_fan_preset,
            )[0]
        )

        # Native Cairo Fan Curve Visualizer
        curve_row = Xs.SettingsWidget()
        curve_row.set_border_width(8)
        curve_row.set_margin_left(10)
        curve_row.set_margin_right(10)
        self.fan_curve_widget = FanCurveWidget()
        curve_row.pack_start(self.fan_curve_widget, True, True, 0)
        sec_fan.add_row(curve_row)

        # Collapsible 4-stage editor via native Xs.SettingsRevealer
        self.fan_custom_rev = Xs.SettingsRevealer()
        fan_editor = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        fan_editor.set_margin_top(6)
        fan_editor.set_margin_bottom(6)
        fan_editor.set_margin_start(14)
        fan_editor.set_margin_end(14)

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

        fan_editor.pack_start(fgrid, False, False, 0)
        fan_editor.pack_start(hyst_row, False, False, 2)
        sec_fan.add_reveal_row(fan_editor, revealer=self.fan_custom_rev)

        return page

    # ------------------------------------------------------------------
    # TAB 5: Standby
    # ------------------------------------------------------------------
    def _build_standby_page(self):
        page = make_page()

        sec = add_section(page, 
            _("Standby Behavior & Power Saving (rpi-suspend)"),
            _("Changes are saved immediately"),
        )

        self.sw_wake_input = Gtk.Switch()
        self.sw_wake_input.connect("notify::active", self._on_suspend_changed)
        sec.add_row(
            make_row(
                _("Wake on keyboard & mouse click"),
                "WAKE_ON_KEYBOARD · WAKE_ON_MOUSE_CLICK",
                control=self.sw_wake_input,
            )[0]
        )

        self.sw_sleep_radios = Gtk.Switch()
        self.sw_sleep_radios.connect("notify::active", self._on_suspend_changed)
        sec.add_row(
            make_row(
                _("Disable Wi-Fi & Bluetooth during standby"),
                "SLEEP_WIFI_RFKILL · SLEEP_BLUETOOTH_RFKILL",
                control=self.sw_sleep_radios,
            )[0]
        )

        self.sw_sleep_fan = Gtk.Switch()
        self.sw_sleep_fan.connect("notify::active", self._on_suspend_changed)
        sec.add_row(
            make_row(
                _("Keep PWM fan silent during standby"),
                "SLEEP_FAN_SILENT",
                control=self.sw_sleep_fan,
            )[0]
        )

        self.sw_sleep_nvme = Gtk.Switch()
        self.sw_sleep_nvme.connect("notify::active", self._on_suspend_changed)
        sec.add_row(
            make_row(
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
            make_row(
                _("Power off SD card slot during standby"),
                sd_sub,
                control=self.sw_sleep_sd,
            )[0]
        )

        sec_wd = add_section(page, _("Thermal Protection"))
        adj = Gtk.Adjustment(value=68, lower=60, upper=85, step_increment=1, page_increment=5)
        self.spin_thermal_wd = Gtk.SpinButton(adjustment=adj, climb_rate=1, digits=0)
        self.spin_thermal_wd.connect("value-changed", self._on_thermal_wd_changed)
        wd_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        wd_box.pack_start(self.spin_thermal_wd, False, False, 0)
        wd_box.pack_start(Gtk.Label(label="°C"), False, False, 0)
        sec_wd.add_row(
            make_row(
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

        return page

    # ------------------------------------------------------------------
    # TAB 6: Storage
    # ------------------------------------------------------------------
    def _build_storage_page(self):
        page = make_page()

        if self.pcie_hw:
            sec_pcie = add_section(page, 
                _("PCIe & NVMe"),
                _("Protected via Pi 5 tryboot (60-second confirmation with automatic rollback)"),
            )
            self.sw_pcie3 = Gtk.Switch()
            self.sw_pcie3.connect("notify::active", lambda sw, _p: self._set_boot_key("pcie_gen3", sw.get_active()))
            row, _t, self.pcie_sub_lbl = make_row(
                _("Enable PCIe Gen 3 (8 GT/s)"),
                _("Writes dtparam=pciex1 and dtparam=pciex1_gen=3. Requires Gen 3 capable NVMe HAT/adapter."),
                control=self.sw_pcie3,
            )
            sec_pcie.add_row(row)
        else:
            self.sw_pcie3 = None
            self.pcie_sub_lbl = None

        sec_mem = add_section(page, 
            _("ZRAM Swap & Filesystem"),
            _("Multi-comp ZRAM (lz4 primary + zstd idle recompression)"),
        )
        self.combo_zram = Gtk.ComboBoxText()
        for mib in self.zram_plan["options"]:
            if mib == 0:
                lbl = _("Disabled")
            else:
                size_str = GLib.format_size_full(mib * 1024 * 1024, GLib.FormatSizeFlags.IEC_UNITS)
                lbl = (
                    _("%(size)s (Recommended)") % {"size": size_str}
                    if mib == self.zram_plan["recommended_mib"]
                    else size_str
                )
            self.combo_zram.append(str(mib), lbl)
        self.combo_zram.connect("changed", self._on_zram_changed)
        sec_mem.add_row(
            make_row(
                _("ZRAM Size Limit (lz4 + zstd)"),
                _("%(ram)d GiB RAM detected · uses memory only when swapping (rpi-swap & zram-generator).")
                % {"ram": self.zram_plan["ram_gib"]},
                control=self.combo_zram,
            )[0]
        )

        comp = self.storage["btrfs_compress"] or _("none")
        disc = " · discard=async" if self.storage["btrfs_discard"] else ""
        btrfs_lbl = Gtk.Label(
            label=f"{self.storage['root_fstype'] or '—'} ({comp}{disc})",
            xalign=1.0,
        )
        btrfs_lbl.get_style_context().add_class("dim-label")
        btrfs_lbl.get_style_context().add_class("lmde-mono")
        sec_mem.add_row(
            make_row(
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
        tmp_lbl.get_style_context().add_class("dim-label")
        tmp_lbl.get_style_context().add_class("lmde-mono")
        sec_mem.add_row(
            make_row(
                _("RAM-backed /tmp (tmpfs)"),
                _("Reduces flash wear and speeds up temporary files."),
                control=tmp_lbl,
            )[0]
        )

        self.zram_hint_lbl = sec_mem.add_note("")
        self.zram_hint_lbl.get_style_context().add_class("dim-label")
        self.zram_hint_lbl.set_no_show_all(True)

        return page

    # ------------------------------------------------------------------
    # TAB 7: Interfaces
    # ------------------------------------------------------------------
    def _build_interfaces_page(self):
        page = make_page()

        # Section 1: GPIO Buses
        sec_gpio = add_section(page, 
            _("GPIO Buses"),
            _("Changes to config.txt take effect after restarting"),
        )
        self.sw_i2c = Gtk.Switch()
        self.sw_i2c.connect("notify::active", lambda sw, _p: self._set_boot_key("i2c", sw.get_active()))
        sec_gpio.add_row(make_row(_("I²C Bus (dtparam=i2c_arm=on)"), _("Sensors, OLED displays, RTC modules."), control=self.sw_i2c)[0])

        self.sw_spi = Gtk.Switch()
        self.sw_spi.connect("notify::active", lambda sw, _p: self._set_boot_key("spi", sw.get_active()))
        sec_gpio.add_row(make_row(_("SPI Bus (dtparam=spi=on)"), _("SPI displays and expansion modules."), control=self.sw_spi)[0])

        self.sw_i2s = Gtk.Switch()
        self.sw_i2s.connect("notify::active", lambda sw, _p: self._set_boot_key("i2s", sw.get_active()))
        sec_gpio.add_row(make_row(_("I²S Audio HAT (dtparam=i2s=on)"), _("External DAC HATs (HDMI audio is always enabled)."), control=self.sw_i2s)[0])

        self.sw_uart0 = Gtk.Switch()
        self.sw_uart0.connect("notify::active", lambda sw, _p: self._set_boot_key("uart0", sw.get_active()))
        sec_gpio.add_row(make_row(_("UART0 Serial (dtparam=uart0=on)"), _("Pi 5 hardware UART on GPIO 14/15."), control=self.sw_uart0)[0])

        # Section 2: Onboard Hardware & Auto-Detection
        sec_hw = add_section(page, 
            _("Onboard Hardware & Auto-Detection"),
            _("Requires restart · saves boot time and idle power when unused"),
        )
        self.sw_cam_auto = Gtk.Switch()
        self.sw_cam_auto.connect("notify::active", lambda sw, _p: self._set_boot_key("camera_auto_detect", sw.get_active()))
        sec_hw.add_row(
            make_row(
                _("Camera Auto-Detect (CSI)"),
                _("Scans MIPI-CSI ports at boot (camera_auto_detect). USB webcams always work."),
                control=self.sw_cam_auto,
            )[0]
        )

        self.sw_disp_auto = Gtk.Switch()
        self.sw_disp_auto.connect("notify::active", lambda sw, _p: self._set_boot_key("display_auto_detect", sw.get_active()))
        sec_hw.add_row(
            make_row(
                _("DSI Display Auto-Detect"),
                _("Scans MIPI-DSI ports for touchscreens (display_auto_detect). HDMI always works."),
                control=self.sw_disp_auto,
            )[0]
        )

        self.sw_wifi = Gtk.Switch()
        self.sw_wifi.connect("notify::active", lambda sw, _p: self._set_boot_key("onboard_wifi", sw.get_active()))
        sec_hw.add_row(
            make_row(
                _("Onboard Wi-Fi"),
                _("Disabling powers off the Wi-Fi chip in hardware (dtoverlay=disable-wifi-pi5)."),
                control=self.sw_wifi,
            )[0]
        )

        self.sw_bt = Gtk.Switch()
        self.sw_bt.connect("notify::active", lambda sw, _p: self._set_boot_key("onboard_bt", sw.get_active()))
        sec_hw.add_row(
            make_row(
                _("Onboard Bluetooth"),
                _("Disabling powers off Bluetooth in hardware (dtoverlay=disable-bt-pi5)."),
                control=self.sw_bt,
            )[0]
        )

        # Section 3: LEDs & USB Power
        sec_led = add_section(page, _("LEDs & USB Power"))
        self.sw_leds_off = Gtk.Switch()
        self.sw_leds_off.connect("notify::active", lambda sw, _p: self._set_boot_key("leds_off", sw.get_active()))
        sec_led.add_row(
            make_row(
                _("Disable Status & Ethernet LEDs"),
                _("Turns off Pi 5 ACT/PWR (active-low safe) and RJ45 Ethernet LEDs while running."),
                control=self.sw_leds_off,
            )[0]
        )

        self.sw_usb5a = Gtk.Switch()
        self.sw_usb5a.connect("notify::active", lambda sw, _p: self._set_boot_key("usb_max_current", sw.get_active()))
        sec_led.add_row(
            make_row(
                _("Force 5A USB Current Limit (usb_max_current_enable)"),
                _("Allows 1.6 A USB peripheral power on supplies without USB-PD negotiation (tryboot)."),
                control=self.sw_usb5a,
            )[0]
        )

        return page

    # ------------------------------------------------------------------
    # TAB 8: Kernel & Updates
    # ------------------------------------------------------------------
    def _build_kernel_page(self):
        page = make_page()

        # Section 1: Unified LMDE Pi 5 Kernel List (Activate via tryboot / Install / Remove)
        sec_k = add_section(
            page,
            _("LMDE Pi 5 Kernels"),
            _("Install, remove, or activate curated Cortex-A76 kernels · switching is protected via Pi 5 tryboot"),
        )
        rel, _preempt = get_kernel_info()
        k_lbl = Gtk.Label(
            label=_("%(kernel)s · %(ps)d KB pages")
            % {"kernel": rel, "ps": self.kernel_4k["page_size_kb"]},
            xalign=1.0,
        )
        k_lbl.get_style_context().add_class("dim-label")
        k_lbl.get_style_context().add_class("lmde-mono")
        sec_k.add_row(make_row(_("Active Kernel"), control=k_lbl)[0])

        self.kpkg_widgets = {}
        action_sg = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        kpkg_meta = [
            (
                "16k",
                _("16K Standard Kernel"),
                _("Maximum desktop performance · default fallback kernel"),
            ),
            (
                "4k",
                _("4K Compatibility Kernel"),
                _("Cortex-A76 4 KB page kernel for Steam, Box64 & x86 emulation"),
            ),
            (
                "exp",
                _("Experimental Kernel (7.3 LTS)"),
                _("Newer 7.3 LTS branch · faster Btrfs I/O & lower vc4 overhead"),
            ),
        ]
        for vid, title, subtitle in kpkg_meta:
            row = Xs.SettingsWidget()
            row.set_spacing(12)

            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            vbox.set_valign(Gtk.Align.CENTER)

            title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            title_lbl = Gtk.Label(label=title, xalign=0.0)
            ver_pill = Gtk.Label(xalign=0.5)
            ver_pill.get_style_context().add_class("lmde-pill-muted")
            ver_pill.set_valign(Gtk.Align.CENTER)
            ver_pill.set_no_show_all(True)
            title_row.pack_start(title_lbl, False, False, 0)
            title_row.pack_start(ver_pill, False, False, 0)
            vbox.pack_start(title_row, False, False, 0)

            sub_lbl = Gtk.Label(label=subtitle, xalign=0.0)
            sub_lbl.get_style_context().add_class("dim-label")
            sub_lbl.set_line_wrap(True)
            sub_lbl.set_max_width_chars(64)
            vbox.pack_start(sub_lbl, False, False, 0)
            row.pack_start(vbox, True, True, 0)

            ctrl_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            ctrl_box.set_valign(Gtk.Align.CENTER)

            active_pill = Gtk.Label(label=_("Active"))
            active_pill.get_style_context().add_class("lmde-pill-ok")
            active_pill.set_halign(Gtk.Align.END)
            active_pill.set_valign(Gtk.Align.CENTER)
            active_pill.set_no_show_all(True)

            action_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            action_box.set_valign(Gtk.Align.CENTER)
            action_box.set_no_show_all(True)
            action_sg.add_widget(action_box)

            btn_activate = Gtk.Button(label=_("Activate"))
            btn_activate.set_hexpand(True)
            btn_activate.set_no_show_all(True)
            btn_activate.connect("clicked", self._on_kernel_activate_clicked, vid)

            btn_install = Gtk.Button(label=_("Install"))
            btn_install.get_style_context().add_class("suggested-action")
            btn_install.set_hexpand(True)
            btn_install.set_no_show_all(True)
            btn_install.connect("clicked", self._on_kernel_pkg_clicked, vid, "install")

            action_box.pack_start(btn_activate, True, True, 0)
            action_box.pack_start(btn_install, True, True, 0)

            remove_slot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            remove_slot.set_size_request(34, -1)
            remove_slot.set_valign(Gtk.Align.CENTER)
            remove_slot.set_no_show_all(True)
            btn_remove = Gtk.Button.new_from_icon_name("user-trash-symbolic", Gtk.IconSize.BUTTON)
            btn_remove.set_relief(Gtk.ReliefStyle.NONE)
            btn_remove.get_style_context().add_class("lmde-icon-danger")
            btn_remove.set_tooltip_text(_("Remove"))
            btn_remove.set_no_show_all(True)
            btn_remove.connect("clicked", self._on_kernel_pkg_clicked, vid, "remove")
            remove_slot.pack_start(btn_remove, True, False, 0)

            ctrl_box.pack_start(active_pill, False, False, 0)
            ctrl_box.pack_start(action_box, False, False, 0)
            ctrl_box.pack_start(remove_slot, False, False, 0)
            row.pack_end(ctrl_box, False, False, 0)

            sec_k.add_row(row)
            self.kpkg_widgets[vid] = {
                "ver": ver_pill,
                "active": active_pill,
                "action_box": action_box,
                "remove_slot": remove_slot,
                "activate": btn_activate,
                "install": btn_install,
                "remove": btn_remove,
            }

        self._refresh_kernel_ui()

        # Section 2: Raspberry Pi Software Channel (synced with raspi-beta.sources)
        sec_beta = add_section(page, 
            _("Raspberry Pi Software Channel"),
            _("Directly toggles Enabled: yes/no in raspi-beta.sources (synced with Software Sources)"),
        )
        self.sw_rpi_beta = Gtk.Switch()
        self.sw_rpi_beta.connect("notify::active", self._on_beta_repo_toggled)
        sec_beta.add_row(
            make_row(
                _("Enable Raspberry Pi OS (Beta)"),
                _(
                    "Enables the official archive.raspberrypi.com beta component for pre-release "
                    "firmware and Raspberry Pi OS packages (LMDE +c0pi5 Mesa and Firefox remain pinned)."
                ),
                control=self.sw_rpi_beta,
            )[0]
        )

        self.beta_action_rev = Xs.SettingsRevealer()
        btn_mintupdate = Gtk.Button(label=_("Open Update Manager…"))
        btn_mintupdate.get_style_context().add_class("suggested-action")
        btn_mintupdate.connect("clicked", self._on_open_mintupdate)
        beta_row = make_row(
            _("Beta repository is active"),
            _("Open Update Manager to review available updates."),
            control=btn_mintupdate,
        )[0]
        sec_beta.add_reveal_row(beta_row, revealer=self.beta_action_rev)

        return page

    # ------------------------------------------------------------------
    # TAB 9: Bootloader
    # ------------------------------------------------------------------
    def _build_bootloader_page(self):
        page = make_page()

        # Section 1: Bootloader Firmware (auto-checked without password!)
        sec_fw = add_section(page, 
            _("Bootloader Firmware"),
            _("Checked automatically without password via rpi-eeprom (Stable & Beta)"),
        )

        cur_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.eep_cur_lbl = Gtk.Label(
            label=self.eeprom["version_date"] or self.eeprom["version"] or _("Not available"),
            xalign=1.0,
        )
        self.eep_cur_lbl.get_style_context().add_class("dim-label")
        self.eep_cur_lbl.get_style_context().add_class("lmde-mono")
        self.eep_badge_lbl = Gtk.Label()
        cur_box.pack_start(self.eep_cur_lbl, False, False, 0)
        cur_box.pack_start(self.eep_badge_lbl, False, False, 0)
        sec_fw.add_row(make_row(_("Installed Version"), control=cur_box)[0])

        self.btn_eep_stable = Gtk.Button(label=_("Install Stable"))
        self.btn_eep_stable.get_style_context().add_class("suggested-action")
        self.btn_eep_stable.set_no_show_all(True)
        self.btn_eep_stable.connect("clicked", lambda _b: self._on_eeprom_install("default"))
        row_st, _ts, self.eep_stable_sub = make_row(
            _("Stable Channel (default)"),
            "—",
            control=self.btn_eep_stable,
        )
        sec_fw.add_row(row_st)

        self.btn_eep_beta = Gtk.Button(label=_("Install Beta"))
        self.btn_eep_beta.set_no_show_all(True)
        self.btn_eep_beta.connect("clicked", lambda _b: self._on_eeprom_install("latest"))
        row_bt, _tb, self.eep_beta_sub = make_row(
            _("Beta Channel (latest)"),
            "—",
            control=self.btn_eep_beta,
        )
        sec_fw.add_row(row_bt)

        # Section 2: EEPROM Settings
        sec_eep = add_section(page, 
            _("EEPROM Settings"),
            _("Preserved automatically across bootloader firmware updates"),
        )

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
            make_row(
                _("Boot Order (BOOT_ORDER)"),
                _("Safe presets applied via rpi-eeprom-config --apply (sets PCIE_PROBE=1 for NVMe)."),
                control=self.combo_boot_order,
            )[0]
        )

        self.combo_psu_max = Gtk.ComboBoxText()
        self.combo_psu_max.append("auto", _("Automatic (USB-PD)"))
        self.combo_psu_max.append("5000", _("5000 mA (Force 5A)"))
        self.combo_psu_max.append("3000", _("3000 mA (3A · skip PD timeout)"))
        if self.eeprom.get("psu_max_current_custom"):
            self.combo_psu_max.append(
                "keep", _("Custom (%(ma)s mA)") % {"ma": self.eeprom["psu_max_current_custom"]}
            )
        self.combo_psu_max.connect("changed", self._on_eeprom_changed)
        sec_eep.add_row(
            make_row(
                _("PSU Current Limit (PSU_MAX_CURRENT)"),
                _("Skips USB-PD negotiation in the bootloader (e.g. 5000 mA for non-PD 5A or PoE/GPIO)."),
                control=self.combo_psu_max,
            )[0]
        )

        self.sw_power_off_halt = Gtk.Switch()
        self.sw_power_off_halt.connect("notify::active", self._on_eeprom_changed)
        sec_eep.add_row(
            make_row(
                _("Power off PMIC on shutdown (POWER_OFF_ON_HALT)"),
                _("Lowers off-state power draw from ~1.2 W to ~0.01 W (power button remains active)."),
                control=self.sw_power_off_halt,
            )[0]
        )

        if not self.eeprom["available"]:
            self.combo_boot_order.set_sensitive(False)
            self.combo_psu_max.set_sensitive(False)
            self.sw_power_off_halt.set_sensitive(False)

        # Section 3: Boot Configuration Backup
        sec_cfg = add_section(page, _("Boot Configuration"))
        cfg_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_view_cfg = Gtk.Button(label=_("View config.txt"))
        btn_view_cfg.connect("clicked", self._on_view_config_txt)
        self.btn_restore_bak = Gtk.Button(label=_("Restore Backup"))
        self.btn_restore_bak.set_sensitive(self.boot_saved.get("has_backup", False))
        self.btn_restore_bak.connect("clicked", self._on_restore_backup)
        cfg_btn_box.pack_start(btn_view_cfg, False, False, 0)
        cfg_btn_box.pack_start(self.btn_restore_bak, False, False, 0)
        sec_cfg.add_row(
            make_row(
                _("config.txt & Backup"),
                _("Automatic Last-Known-Good backup stored at /boot/firmware/config.txt.lmde-lkg."),
                control=cfg_btn_box,
            )[0]
        )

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

            # 3A PSU safety lock
            psu_weak = (0 < self.psu_ma < 5000) and not (
                self.usb_5a_active or self.boot_pending["usb_max_current"]
            )
            if psu_weak:
                self._show_widget(self.cpu_psu_warn)
                self._show_widget(self.gpu_psu_warn)
            else:
                self.cpu_psu_warn.hide()
                self.gpu_psu_warn.hide()

            # CPU always-visible sliders + two-way preset sync
            arm_max = 2400 if psu_weak else 3200
            ov_max = 0 if psu_weak else 60
            self.scale_arm_freq.set_range(1800, arm_max)
            self.scale_ov_mv.set_range(-50, ov_max)
            if self.boot_pending["custom_arm_freq"] > arm_max:
                self.boot_pending["custom_arm_freq"] = arm_max
            if self.boot_pending["custom_ov_mv"] > ov_max:
                self.boot_pending["custom_ov_mv"] = ov_max
            self.boot_pending["oc_preset"] = match_cpu_preset(
                self.boot_pending["custom_arm_freq"],
                self.boot_pending["custom_ov_mv"],
            )
            self.combo_cpu_preset.set_active_id(self.boot_pending["oc_preset"])
            self.scale_arm_freq.set_value(self.boot_pending["custom_arm_freq"])
            self.lbl_arm_freq.set_text(f"{self.boot_pending['custom_arm_freq']} MHz")
            ov = self.boot_pending["custom_ov_mv"]
            self.scale_ov_mv.set_value(ov)
            self.lbl_ov_mv.set_text(f"{'+' if ov > 0 else ''}{ov} mV")
            self._update_cpu_hint()

            # GPU stepping-aware always-visible slider + two-way preset sync
            sp = self.stepping
            v3d_max = sp["stock_v3d_mhz"] if psu_weak else sp["v3d_max_mhz"]
            self.scale_v3d_freq.set_range(800, v3d_max)
            if self.boot_pending["v3d_freq"] > v3d_max:
                self.boot_pending["v3d_freq"] = v3d_max
            self.boot_pending["v3d_preset"] = match_v3d_preset(self.boot_pending["v3d_freq"], sp)
            self.combo_v3d_preset.set_active_id(self.boot_pending["v3d_preset"])
            self.scale_v3d_freq.set_value(self.boot_pending["v3d_freq"])
            self.lbl_v3d_freq.set_text(f"{self.boot_pending['v3d_freq']} MHz")
            self._update_gpu_hint()

            # Fan
            if self.combo_fan_preset is not None:
                self.combo_fan_preset.set_active_id(self.boot_pending["fan_preset"])
                is_cust_fan = self.boot_pending["fan_preset"] == "custom"
                self.fan_custom_rev.set_reveal_child(is_cust_fan)
                for idx in range(4):
                    self.fan_temp_spins[idx].set_value(int(self.boot_pending["custom_fan_temps"][idx]))
                    self.fan_speed_spins[idx].set_value(int(self.boot_pending["custom_fan_speeds"][idx]))
                self.spin_fan_hyst.set_value(int(self.boot_pending["custom_fan_hyst"]))
                self.fan_curve_widget.set_curve(
                    self.boot_pending["custom_fan_temps"],
                    self.boot_pending["custom_fan_speeds"],
                    self.boot_pending["custom_fan_hyst"],
                )

            # Storage & Interfaces
            if self.sw_pcie3 is not None:
                self.sw_pcie3.set_active(bool(self.boot_pending["pcie_gen3"]))
            self.sw_i2c.set_active(bool(self.boot_pending["i2c"]))
            self.sw_spi.set_active(bool(self.boot_pending["spi"]))
            self.sw_i2s.set_active(bool(self.boot_pending["i2s"]))
            self.sw_uart0.set_active(bool(self.boot_pending["uart0"]))
            self.sw_cam_auto.set_active(bool(self.boot_pending["camera_auto_detect"]))
            self.sw_disp_auto.set_active(bool(self.boot_pending["display_auto_detect"]))
            self.sw_wifi.set_active(bool(self.boot_pending["onboard_wifi"]))
            self.sw_bt.set_active(bool(self.boot_pending["onboard_bt"]))
            self.sw_leds_off.set_active(bool(self.boot_pending["leds_off"]))
            self.sw_usb5a.set_active(bool(self.boot_pending["usb_max_current"]))

            # Kernel & Beta
            self.sw_rpi_beta.set_active(bool(self.beta_enabled))
            self.beta_action_rev.set_reveal_child(bool(self.beta_enabled))

            # Standby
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
            z_sel = self.zram_mib if self.zram_mib in self.zram_plan["options"] else self.zram_plan["recommended_mib"]
            self.combo_zram.set_active_id(str(z_sel))
            self._update_zram_hint()

            # EEPROM
            self.combo_boot_order.set_active_id(self.eeprom["boot_order"])
            self.combo_psu_max.set_active_id(self.eeprom["psu_max_current"])
            self.sw_power_off_halt.set_active(bool(self.eeprom["power_off_on_halt"]))
            self._sync_eeprom_firmware_ui()
        finally:
            self._syncing_ui = False

    def _update_cpu_hint(self):
        hints = []
        if self.boot_pending["custom_arm_freq"] > 2800:
            hints.append(
                _("Above 2.8 GHz depends heavily on silicon quality — active cooling and stress testing recommended.")
            )
        if self.boot_pending["custom_ov_mv"] >= 50:
            hints.append(_("Pi 5 firmware safely caps VDD_CORE at 1.00 V."))
        if hints:
            self.cpu_hint_lbl.set_text(" ".join(hints))
            self._show_widget(self.cpu_hint_lbl)
        else:
            self.cpu_hint_lbl.hide()

    def _update_zram_hint(self):
        ram_gib = self.zram_plan["ram_gib"]
        if ram_gib <= 2:
            self.zram_hint_lbl.set_text(
                _("ZRAM cannot be disabled on 1–2 GB models to prevent out-of-memory crashes.")
            )
            self._show_widget(self.zram_hint_lbl)
        elif self.zram_mib == 0 and ram_gib <= 4:
            self.zram_hint_lbl.set_text(
                _("Disabling ZRAM on 4 GB RAM may cause out-of-memory errors with heavy browser usage.")
            )
            self._show_widget(self.zram_hint_lbl)
        else:
            self.zram_hint_lbl.hide()

    def _update_gpu_hint(self):
        sp = self.stepping
        freq = self.boot_pending["v3d_freq"]
        if freq < sp["stock_v3d_mhz"]:
            self.gpu_hint_lbl.set_text(
                _("Lower than stock clock (%(stock)d MHz) — 3D GPU will be underclocked.")
                % {"stock": sp["stock_v3d_mhz"]}
            )
            self._show_widget(self.gpu_hint_lbl)
        elif freq > sp["v3d_perf_limit"]:
            self.gpu_hint_lbl.set_text(
                _("Above %(limit)d MHz depends on silicon quality — CPU and V3D share VDD_CORE (max 1.00 V).")
                % {"limit": sp["v3d_perf_limit"]}
            )
            self._show_widget(self.gpu_hint_lbl)
        else:
            self.gpu_hint_lbl.hide()

    def _sync_eeprom_firmware_ui(self):
        e = self.eeprom
        has_any = bool(e.get("stable_update_available") or e.get("beta_update_available"))
        ctx = self.eep_badge_lbl.get_style_context()
        for cls in ("lmde-pill-ok", "lmde-pill-warn"):
            ctx.remove_class(cls)
        if not e["available"]:
            self.eep_badge_lbl.hide()
            self.eep_stable_sub.set_text(_("Not available"))
            self.eep_beta_sub.set_text(_("Not available"))
            self.btn_eep_stable.hide()
            self.btn_eep_beta.hide()
            return

        if has_any:
            ctx.add_class("lmde-pill-warn")
            self.eep_badge_lbl.set_text(_("Update available"))
        else:
            ctx.add_class("lmde-pill-ok")
            self.eep_badge_lbl.set_text(_("Up to date"))
        self.eep_badge_lbl.show()

        if e.get("stable_update_available"):
            self.eep_stable_sub.set_text(
                _("%(ver)s · new Stable update available") % {"ver": e["stable_version"]}
            )
            self._show_widget(self.btn_eep_stable)
        else:
            self.eep_stable_sub.set_text(
                _("%(ver)s · up to date") % {"ver": e["stable_version"] or e["version_date"] or "—"}
            )
            self.btn_eep_stable.hide()

        if e.get("beta_update_available"):
            self.eep_beta_sub.set_text(
                _("%(ver)s · new Beta update available") % {"ver": e["beta_version"]}
            )
            self._show_widget(self.btn_eep_beta)
        else:
            self.eep_beta_sub.set_text(
                _("%(ver)s · up to date") % {"ver": e["beta_version"] or e["version_date"] or "—"}
            )
            self.btn_eep_beta.hide()

    def _update_sensor_ui(self):
        s = self.sensors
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
            if self.fan_curve_widget is not None:
                self.fan_curve_widget.set_live_temp(t)
        else:
            self.tile_soc_val.set_text("—")

        if s["cpu_freq_ghz"] is not None:
            self.tile_cpu_val.set_text(f"{fmt_float(s['cpu_freq_ghz'], 2)}\u00a0GHz")
            self.tile_cpu_sub.set_text(s["governor"] or "cpufreq")

        if s["fan_present"] and s["fan_rpm"] is not None:
            rpm_txt = _("%(rpm)s RPM") % {"rpm": fmt_int(s["fan_rpm"])}
            self.tile_fan_val.set_text(rpm_txt)
            self.tile_fan_sub.set_text(f"pwmfan · {self._fan_preset_label(self.boot_saved['fan_preset'])}")
            if self.fan_live_lbl is not None:
                t_str = f"{fmt_float(s['soc_temp_c'], 1)}\u00a0°C · " if s["soc_temp_c"] is not None else ""
                self.fan_live_lbl.set_text(
                    f"{t_str}{rpm_txt} · {self._fan_preset_label(self.boot_pending['fan_preset'])}"
                )
        else:
            self.tile_fan_val.set_text(_("Passive"))
            self.tile_fan_sub.set_text(_("No PWM fan"))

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

        if self.pcie_sub_lbl is not None and s["nvme_link_speed"]:
            self.pcie_sub_lbl.set_text(
                _("Current link speed: %(speed)s · Writes dtparam=pciex1 + dtparam=pciex1_gen=3.")
                % {"speed": s["nvme_link_speed"]}
            )

        ram_str = GLib.format_size_full(s["ram_total_bytes"], GLib.FormatSizeFlags.IEC_UNITS) if s["ram_total_bytes"] else "—"
        if self.zram_mib == 0 and not s["zram_total_bytes"]:
            self.ov_ram_lbl.set_text(f"{ram_str} RAM · {_('ZRAM disabled')}")
        else:
            z_str = GLib.format_size_full(s["zram_total_bytes"], GLib.FormatSizeFlags.IEC_UNITS) if s["zram_total_bytes"] else f"{self.zram_mib // 1024} GiB"
            ratio_str = f", {fmt_float(s['zram_ratio'], 1)}×" if s["zram_ratio"] else ""
            self.ov_ram_lbl.set_text(f"{ram_str} RAM · {z_str} ZRAM ({s.get('zram_algo', 'lz4+zstd')}{ratio_str})")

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
            extra = (
                _("Past under-voltage recorded")
                if undervolt_ever
                else (_("Running in tryboot mode") if is_in_tryboot() else _("Overclocking locked on 3A PSU"))
            )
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
        if self._window_iconified or cur_tab not in ("overview", "fan"):
            return

        interval = 2 if self._window_active else 5
        self._poll_id = GLib.timeout_add_seconds(interval, self._on_poll_tick)

    def _on_poll_tick(self):
        self.sensors = get_live_sensors()
        self._update_sensor_ui()
        return True

    def _on_tab_changed(self, *_args):
        if self.stack.get_visible_child_name() in ("overview", "fan"):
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
        areas = []
        risky = False
        if (
            self.boot_pending["custom_arm_freq"] != self.boot_saved["custom_arm_freq"]
            or self.boot_pending["custom_ov_mv"] != self.boot_saved["custom_ov_mv"]
        ):
            areas.append(_("CPU"))
            if self.boot_pending["custom_arm_freq"] != 2400 or self.boot_pending["custom_ov_mv"] != 0:
                risky = True

        if self.boot_pending["v3d_freq"] != self.boot_saved["v3d_freq"]:
            areas.append(_("GPU"))
            if self.boot_pending["v3d_freq"] != self.stepping["stock_v3d_mhz"]:
                risky = True

        fan_changed = self.boot_pending["fan_preset"] != self.boot_saved["fan_preset"] or (
            self.boot_pending["fan_preset"] == "custom"
            and (
                self.boot_pending["custom_fan_temps"] != self.boot_saved["custom_fan_temps"]
                or self.boot_pending["custom_fan_speeds"] != self.boot_saved["custom_fan_speeds"]
                or self.boot_pending["custom_fan_hyst"] != self.boot_saved["custom_fan_hyst"]
            )
        )
        if fan_changed:
            areas.append(_("Fan"))

        if self.boot_pending["pcie_gen3"] != self.boot_saved["pcie_gen3"]:
            areas.append(_("Storage"))
            if self.boot_pending["pcie_gen3"]:
                risky = True

        if_keys = (
            "i2c",
            "spi",
            "i2s",
            "uart0",
            "camera_auto_detect",
            "display_auto_detect",
            "onboard_wifi",
            "onboard_bt",
            "leds_off",
            "usb_max_current",
        )
        if any(self.boot_pending[k] != self.boot_saved[k] for k in if_keys):
            areas.append(_("Interfaces"))
            if self.boot_pending["usb_max_current"] and not self.boot_saved["usb_max_current"]:
                risky = True

        return areas, risky

    def _set_boot_key(self, key, value):
        if self._syncing_ui:
            return
        self.boot_pending[key] = value
        if key == "usb_max_current":
            self._sync_controls_from_state()
        self._update_reboot_bar()

    def _update_reboot_bar(self):
        areas, needs_tryboot = self._boot_diff_info()
        if not areas:
            self.reboot_bar.hide()
            return

        area_txt = " · ".join(areas)
        if needs_tryboot:
            self.reboot_bar_lbl.set_text(
                _(
                    "Pending hardware changes (%(areas)s) will be verified safely via Pi 5 tryboot "
                    "(60-second confirmation with automatic rollback)."
                )
                % {"areas": area_txt}
            )
            self.btn_apply_boot.set_label(_("_Test Boot (tryboot)"))
        else:
            self.reboot_bar_lbl.set_text(
                _("Pending boot configuration changes (%(areas)s) will take effect after restarting.")
                % {"areas": area_txt}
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
            _areas, needs_tryboot = self._boot_diff_info()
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
            payload["v3d_enabled"] = self.boot_pending["v3d_freq"] != self.stepping["stock_v3d_mhz"]
            payload["reboot_now"] = resp == Gtk.ResponseType.OK

            def done(res):
                if res.get("ok"):
                    if not payload["reboot_now"]:
                        self.boot_saved = parse_boot_config(stepping_info=self.stepping)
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
            stepping_info=self.stepping,
            kernel_4k=self.kernel_4k,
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

    def _on_cpu_preset_changed(self, combo):
        if self._syncing_ui:
            return
        preset = combo.get_active_id() or "stock"
        psu_weak = (0 < self.psu_ma < 5000) and not (
            self.usb_5a_active or self.boot_pending["usb_max_current"]
        )
        if psu_weak and preset in ("mild", "perf"):
            self._sync_controls_from_state()
            return
        if preset in CPU_PRESET_VALUES:
            arm_def, ov_def = CPU_PRESET_VALUES[preset]
            self.boot_pending["custom_arm_freq"] = arm_def
            self.boot_pending["custom_ov_mv"] = ov_def
        self.boot_pending["oc_preset"] = preset
        self._sync_controls_from_state()
        self._update_reboot_bar()

    def _on_cpu_slider_changed(self, _val):
        if self._syncing_ui:
            return
        self.boot_pending["custom_arm_freq"] = int(round(self.scale_arm_freq.get_value() / 50.0) * 50)
        self.boot_pending["custom_ov_mv"] = int(round(self.scale_ov_mv.get_value() / 5.0) * 5)
        self.boot_pending["oc_preset"] = match_cpu_preset(
            self.boot_pending["custom_arm_freq"],
            self.boot_pending["custom_ov_mv"],
        )
        self._syncing_ui = True
        self.combo_cpu_preset.set_active_id(self.boot_pending["oc_preset"])
        self._syncing_ui = False
        self._update_cpu_hint()
        self._update_reboot_bar()

    def _on_v3d_preset_changed(self, combo):
        if self._syncing_ui:
            return
        preset = combo.get_active_id() or "stock"
        psu_weak = (0 < self.psu_ma < 5000) and not (
            self.usb_5a_active or self.boot_pending["usb_max_current"]
        )
        if psu_weak and preset in ("mild", "perf"):
            self._sync_controls_from_state()
            return
        presets = self.stepping["v3d_presets"]
        if preset in presets:
            self.boot_pending["v3d_freq"] = presets[preset]
        self.boot_pending["v3d_preset"] = preset
        self._sync_controls_from_state()
        self._update_reboot_bar()

    def _on_v3d_slider_changed(self, _val):
        if self._syncing_ui:
            return
        self.boot_pending["v3d_freq"] = int(round(self.scale_v3d_freq.get_value() / 25.0) * 25)
        self.boot_pending["v3d_preset"] = match_v3d_preset(self.boot_pending["v3d_freq"], self.stepping)
        self._syncing_ui = True
        self.combo_v3d_preset.set_active_id(self.boot_pending["v3d_preset"])
        self._syncing_ui = False
        self._update_gpu_hint()
        self._update_reboot_bar()

    def _on_fan_preset_changed(self, combo):
        if self._syncing_ui:
            return
        preset = combo.get_active_id() or "standard"
        if preset in FAN_PRESET_DEFAULTS:
            t_def, s_def, h_def = FAN_PRESET_DEFAULTS[preset]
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

        if 0 <= changed_idx < 4:
            for i in range(changed_idx + 1, 4):
                if temps[i] < temps[i - 1] + 2:
                    temps[i] = min(80, temps[i - 1] + 2)
            for i in range(changed_idx - 1, -1, -1):
                if temps[i] > temps[i + 1] - 2:
                    temps[i] = max(30, temps[i + 1] - 2)
            for i in range(1, 4):
                if temps[i] < temps[i - 1] + 2:
                    temps[i] = min(80, temps[i - 1] + 2)
            for i in range(2, -1, -1):
                if temps[i] > temps[i + 1] - 2:
                    temps[i] = max(30, temps[i + 1] - 2)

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
        self.fan_curve_widget.set_curve(temps, speeds, hyst)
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

    def _set_kernel_btns_sensitive(self, enabled):
        for w in self.kpkg_widgets.values():
            w["activate"].set_sensitive(enabled)
            w["install"].set_sensitive(enabled)
            w["remove"].set_sensitive(enabled)

    def _refresh_kernel_ui(self):
        for item in self.kernel_catalog:
            vid = item["id"]
            w = self.kpkg_widgets.get(vid)
            if not w:
                continue

            ver_short = item["installed_kver"].split("-", 1)[0] if item["installed_kver"] else ""
            if item["installed"]:
                w["ver"].set_text(ver_short or _("Installed"))
            else:
                w["ver"].set_text(_("Available") if item["available_in_apt"] else _("Not installed"))
            w["ver"].show()

            if item["running"]:
                w["active"].show()
                w["action_box"].hide()
                w["remove_slot"].hide()
                w["activate"].hide()
                w["install"].hide()
                w["remove"].hide()
            else:
                w["active"].hide()
                w["action_box"].show()
                w["remove_slot"].show()
                w["remove"].show()
                if item["installed"]:
                    w["activate"].set_sensitive(True)
                    w["activate"].show()
                    w["install"].hide()
                    w["remove"].set_sensitive(bool(item["can_remove"]))
                    w["remove"].set_tooltip_text(
                        _("Remove") if item["can_remove"] else _("Default fallback kernel cannot be removed")
                    )
                else:
                    w["activate"].hide()
                    w["install"].set_sensitive(True)
                    w["install"].show()
                    w["remove"].set_sensitive(False)
                    w["remove"].set_tooltip_text(_("Not installed"))

    def _on_kernel_activate_clicked(self, _btn, variant):
        item = next((i for i in self.kernel_catalog if i["id"] == variant), None)
        if not item or not item["installed"] or item["running"]:
            return
        kname = item["installed_kver"] or item["meta_pkg"]
        dlg = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.NONE,
            text=_("Switch to %(kernel)s via tryboot?") % {"kernel": kname},
        )
        dlg.format_secondary_text(
            _(
                "The selected kernel will be written to /boot/firmware/tryboot.txt while keeping "
                "config.txt untouched. After login, you will have 60 seconds to confirm before "
                "automatic rollback."
            )
        )
        dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
        ok_btn = dlg.add_button(_("_Test Boot Now"), Gtk.ResponseType.OK)
        ok_btn.get_style_context().add_class("suggested-action")
        resp = dlg.run()
        dlg.destroy()
        if resp != Gtk.ResponseType.OK:
            return

        self._set_kernel_btns_sensitive(False)
        payload = {"action": "apply_boot_config", "mode": "tryboot", "reboot_now": True}
        payload.update(self.boot_saved)
        payload["kernel_variant"] = variant
        payload["v3d_enabled"] = self.boot_saved["v3d_freq"] != self.stepping["stock_v3d_mhz"]

        def done(res):
            if not res.get("ok"):
                self._refresh_kernel_ui()
                if not res.get("cancelled"):
                    self._show_toast(res.get("error") or _("Failed to apply boot settings."), Gtk.MessageType.ERROR)

        self._run_helper_async(payload, done)

    def _on_kernel_pkg_clicked(self, _btn, variant, op):
        item = next((i for i in self.kernel_catalog if i["id"] == variant), None)
        pkg_name = item["meta_pkg"] if item else f"linux-image-lmde-pi5-{variant}"

        dlg = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.NONE,
            text=_("Install kernel package?") if op == "install" else _("Remove kernel package?"),
        )
        if op == "install":
            dlg.format_secondary_text(
                _("Package %(pkg)s will be installed from the signed LMDE APT repository. Your active kernel remains unchanged until you switch via tryboot.")
                % {"pkg": pkg_name}
            )
            dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
            ok_btn = dlg.add_button(_("_Install"), Gtk.ResponseType.OK)
            ok_btn.get_style_context().add_class("suggested-action")
        else:
            dlg.format_secondary_text(
                _("Package %(pkg)s and its staged boot files will be removed.")
                % {"pkg": pkg_name}
            )
            dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
            ok_btn = dlg.add_button(_("_Remove"), Gtk.ResponseType.OK)
            ok_btn.get_style_context().add_class("destructive-action")

        resp = dlg.run()
        dlg.destroy()
        if resp != Gtk.ResponseType.OK:
            return

        self._set_kernel_btns_sensitive(False)
        self._show_toast(
            _("Installing %(pkg)s… this may take a minute.") % {"pkg": pkg_name}
            if op == "install"
            else _("Removing %(pkg)s…") % {"pkg": pkg_name},
            Gtk.MessageType.INFO,
        )

        def done(res):
            self.kernel_4k = get_kernel_4k_info()
            self.kernel_catalog = get_lmde_kernel_catalog()
            self.boot_saved = parse_boot_config(stepping_info=self.stepping)
            self.boot_pending = self._clone_boot_dict(self.boot_saved)
            self._refresh_kernel_ui()
            self._sync_controls_from_state()
            self._update_reboot_bar()
            if res.get("ok"):
                self._show_toast(
                    _("Kernel package %(pkg)s installed. Click Activate to boot it via tryboot.") % {"pkg": pkg_name}
                    if op == "install"
                    else _("Kernel package %(pkg)s removed.") % {"pkg": pkg_name},
                    Gtk.MessageType.INFO,
                )
            elif not res.get("cancelled"):
                self._show_toast(
                    res.get("error") or _("Kernel package operation failed."),
                    Gtk.MessageType.ERROR,
                )

        self._run_helper_async({"action": "manage_kernel_pkg", "variant": variant, "op": op}, done)

    def _on_thermal_wd_changed(self, *_args):
        if self._syncing_ui:
            return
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

    def _on_zram_changed(self, combo):
        if self._syncing_ui:
            return
        raw = combo.get_active_id()
        if not raw or not raw.isdigit():
            return
        max_mib = int(raw)

        def done(res):
            if res.get("ok"):
                self.zram_mib = max_mib
                self._update_zram_hint()
                if max_mib == 0:
                    msg = (
                        _("ZRAM disabled (applied immediately).")
                        if res.get("applied_live")
                        else _("ZRAM disabled (takes effect after restart).")
                    )
                else:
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
        psu_max = self.combo_psu_max.get_active_id() or "keep"
        poh = self.sw_power_off_halt.get_active()

        def done(res):
            if res.get("ok"):
                self.eeprom["boot_order"] = boot_order
                self.eeprom["psu_max_current"] = psu_max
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
            {
                "action": "apply_eeprom",
                "boot_order": boot_order,
                "psu_max_current": psu_max,
                "power_off_on_halt": poh,
            },
            done,
        )

    def _on_eeprom_install(self, channel):
        self.btn_eep_stable.set_sensitive(False)
        self.btn_eep_beta.set_sensitive(False)

        def done(res):
            self.btn_eep_stable.set_sensitive(True)
            self.btn_eep_beta.set_sensitive(True)
            if not res.get("ok"):
                if not res.get("cancelled"):
                    self._show_toast(res.get("error") or _("EEPROM update failed."), Gtk.MessageType.ERROR)
                return
            self.btn_eep_stable.hide()
            self.btn_eep_beta.hide()
            self._show_toast(_("EEPROM bootloader update staged. Restart to flash."), Gtk.MessageType.INFO)

        self._run_helper_async({"action": "eeprom_update", "apply": True, "channel": channel}, done)

    def _on_beta_repo_toggled(self, sw, _pspec):
        if self._syncing_ui:
            return
        desired = sw.get_active()
        sw.set_sensitive(False)
        self._show_toast(_("Updating APT package lists…"), Gtk.MessageType.INFO)

        def done(res):
            sw.set_sensitive(True)
            if res.get("ok"):
                self.beta_enabled = desired
                self.beta_action_rev.set_reveal_child(desired)
                if desired:
                    self._show_toast(
                        _("Raspberry Pi Beta repository enabled and APT lists updated."),
                        Gtk.MessageType.INFO,
                    )
                else:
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
        cfg = parse_boot_config(stepping_info=self.stepping)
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
                self.boot_saved = parse_boot_config(stepping_info=self.stepping)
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
