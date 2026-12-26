#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""
Thin standalone Cinnamon 6.6 Control Center module for lmde-pi-settings.
Registers a native 'Raspberry Pi' tile under Hardware in cinnamon-settings
without modifying any file owned by the cinnamon package.
"""

import gettext

from gi.repository import Gio

from bin.SettingsWidgets import SidePage

# Use module-local gettext so we never rely on Cinnamon's global _() builtin
_t = gettext.translation("lmde-pi-settings", "/usr/share/locale", fallback=True)
_pi = _t.gettext


class Module:
    name = "raspberrypi"
    category = "hardware"
    comment = _pi("Configure Raspberry Pi hardware, cooling, power profiles, standby, and firmware")

    def __init__(self, content_box):
        keywords = _pi(
            "raspberry;pi;pi5;cooling;fan;power;performance;undervolt;overclock;"
            "standby;suspend;nvme;pcie;zram;btrfs;eeprom;gpio;i2c;spi;uart;beta"
        )
        sidePage = PiStandaloneSidePage(
            _pi("Raspberry Pi"),
            "lmde-pi-settings",
            keywords,
            content_box,
            module=self,
        )
        self.sidePage = sidePage

    def on_module_selected(self):
        pass


class PiStandaloneSidePage(SidePage):
    def __init__(self, name, icon, keywords, content_box, module=None):
        super().__init__(
            name,
            icon,
            keywords,
            content_box,
            is_standalone=True,
            module=module,
        )

    def build(self):
        # Always launch/present the single-instance Gtk.Application on every tile click
        try:
            Gio.Subprocess.new(["/usr/bin/lmde-pi-settings"], Gio.SubprocessFlags.NONE)
        except Exception:
            pass
