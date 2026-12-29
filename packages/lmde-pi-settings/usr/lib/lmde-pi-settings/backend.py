# SPDX-License-Identifier: GPL-2.0-or-later
"""
Unprivileged read-only hardware/config reader + Polkit helper JSON client
and UPower PowerProfiles D-Bus client for lmde-pi-settings.
"""

import glob
import json
import os
import platform
import re
import shutil
import struct
import subprocess

HELPER_PATH = "/usr/libexec/lmde-pi-settings-helper"
BOOT_DIR = "/boot/firmware"
CONFIG_TXT = os.path.join(BOOT_DIR, "config.txt")
TRYBOOT_TXT = os.path.join(BOOT_DIR, "tryboot.txt")
LKG_BACKUP = os.path.join(BOOT_DIR, "config.txt.lmde-lkg")
TRYBOOT_HANDLED = "/run/lmde-pi-tryboot-handled"

BLOCK_BEGIN = "# --- BEGIN LMDE-PI-SETTINGS (managed) ---"
BLOCK_END = "# --- END LMDE-PI-SETTINGS ---"

SUSPEND_CONF = "/etc/rpi-suspend.conf"
SUSPEND_CONF_DIR = "/etc/rpi-suspend.conf.d"
SUSPEND_DROPIN = os.path.join(SUSPEND_CONF_DIR, "90-lmde-pi-settings.conf")
RPI_SWAP_CONF = "/etc/rpi/swap.conf.d/99-lmde-zram.conf"
ZRAM_GEN_CONF = "/etc/systemd/zram-generator.conf"
RASPI_SOURCES = "/etc/apt/sources.list.d/raspi.sources"
BETA_SOURCES = "/etc/apt/sources.list.d/lmde-raspi-beta.sources"


def _read_text(path, default=""):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fp:
            return fp.read().strip()
    except OSError:
        return default


def _read_be_u32(path, default=0):
    try:
        with open(path, "rb") as fp:
            data = fp.read(4)
        if len(data) == 4:
            return struct.unpack(">I", data)[0]
    except OSError:
        pass
    return default


def is_in_tryboot():
    return _read_be_u32("/proc/device-tree/chosen/bootloader/tryboot", default=0) == 1


def get_board_model():
    raw = _read_text("/sys/firmware/devicetree/base/model", "")
    raw = raw.replace("\x00", "").strip()
    return raw or "Raspberry Pi 5"


def get_kernel_info():
    rel = platform.release()
    ver = platform.version()
    preempt = "PREEMPT" in ver.upper()
    return rel, preempt


def get_psu_max_current_ma():
    return _read_be_u32("/sys/firmware/devicetree/base/chosen/power/max_current", default=0)


def get_usb_max_current_active():
    return _read_be_u32("/proc/device-tree/chosen/power/usb_max_current_enable", default=0) == 1


def get_throttled_flags():
    """One-shot vcgencmd get_throttled (never called inside fast poll loop)."""
    vc = shutil.which("vcgencmd") or "/usr/bin/vcgencmd"
    if not os.path.isfile(vc):
        return None
    try:
        out = subprocess.check_output([vc, "get_throttled"], text=True, timeout=3)
        m = re.search(r"0x([0-9a-fA-F]+)", out)
        if m:
            return int(m.group(1), 16)
    except Exception:
        pass
    return None


def get_v3d_clock_info():
    """One-shot unprivileged VideoCore VII V3D clock query via vcgencmd."""
    info = {"configured_mhz": None, "live_mhz": None}
    vc = shutil.which("vcgencmd") or "/usr/bin/vcgencmd"
    if not os.path.isfile(vc):
        return info
    try:
        out = subprocess.check_output([vc, "get_config", "v3d_freq"], text=True, timeout=3)
        m = re.search(r"v3d_freq\s*=\s*(\d+)", out)
        if m:
            val = int(m.group(1))
            if val > 0:
                info["configured_mhz"] = val
    except Exception:
        pass
    try:
        out = subprocess.check_output([vc, "measure_clock", "v3d"], text=True, timeout=3)
        m = re.search(r"=\s*(\d+)", out)
        if m:
            hz = int(m.group(1))
            if hz > 0:
                info["live_mhz"] = int(round(hz / 1_000_000.0))
    except Exception:
        pass
    return info


def _find_hwmon_by_name(target_name):
    for name_path in sorted(glob.glob("/sys/class/hwmon/hwmon*/name")):
        if _read_text(name_path) == target_name:
            return os.path.dirname(name_path)
    return None


def has_pwm_fan():
    return _find_hwmon_by_name("pwmfan") is not None


def has_pcie_bus():
    return bool(
        glob.glob("/proc/device-tree/axi/pcie@*")
        or glob.glob("/sys/bus/pci/devices/*")
        or glob.glob("/sys/class/nvme/nvme*")
    )


def get_live_sensors():
    """Fast pure-sysfs/procfs telemetry read with ZERO subprocess forks."""
    data = {
        "soc_temp_c": None,
        "cpu_freq_ghz": None,
        "governor": "",
        "fan_present": False,
        "fan_rpm": None,
        "nvme_temp_c": None,
        "nvme_link_speed": "",
        "rp1_temp_c": None,
        "ram_total_bytes": 0,
        "zram_total_bytes": 0,
        "zram_orig_bytes": 0,
        "zram_compr_bytes": 0,
        "zram_ratio": None,
        "zram_algo": "zstd",
    }

    # SoC temperature (prefer cpu-thermal)
    temp_path = "/sys/class/thermal/thermal_zone0/temp"
    for z in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
        if _read_text(os.path.join(z, "type")) == "cpu-thermal":
            temp_path = os.path.join(z, "temp")
            break
    raw_t = _read_text(temp_path)
    if raw_t.isdigit():
        data["soc_temp_c"] = int(raw_t) / 1000.0

    # CPU frequency & governor
    freq_raw = _read_text("/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq")
    if freq_raw.isdigit():
        data["cpu_freq_ghz"] = int(freq_raw) / 1_000_000.0
    data["governor"] = _read_text("/sys/devices/system/cpu/cpufreq/policy0/scaling_governor")

    # PWM fan
    fan_dir = _find_hwmon_by_name("pwmfan")
    if fan_dir:
        data["fan_present"] = True
        rpm_raw = _read_text(os.path.join(fan_dir, "fan1_input"))
        if rpm_raw.isdigit():
            data["fan_rpm"] = int(rpm_raw)

    # NVMe temperature & PCIe link speed
    nvme_dir = _find_hwmon_by_name("nvme")
    if nvme_dir:
        nt = _read_text(os.path.join(nvme_dir, "temp1_input"))
        if nt.isdigit():
            data["nvme_temp_c"] = int(nt) / 1000.0
    for ls_path in sorted(glob.glob("/sys/class/nvme/nvme*/device/current_link_speed")):
        val = _read_text(ls_path)
        if val:
            data["nvme_link_speed"] = val
            break

    # RP1 southbridge temperature
    rp1_dir = _find_hwmon_by_name("rp1_adc")
    if rp1_dir:
        rt = _read_text(os.path.join(rp1_dir, "temp1_input"))
        if rt.isdigit():
            data["rp1_temp_c"] = int(rt) / 1000.0

    # RAM total
    meminfo = _read_text("/proc/meminfo")
    m_mem = re.search(r"^MemTotal:\s+(\d+)\s+kB", meminfo, re.MULTILINE)
    if m_mem:
        data["ram_total_bytes"] = int(m_mem.group(1)) * 1024

    # ZRAM stats
    z_disk = _read_text("/sys/block/zram0/disksize")
    if z_disk.isdigit():
        data["zram_total_bytes"] = int(z_disk)
    mm_stat = _read_text("/sys/block/zram0/mm_stat").split()
    if len(mm_stat) >= 2 and mm_stat[0].isdigit() and mm_stat[1].isdigit():
        orig = int(mm_stat[0])
        compr = int(mm_stat[1])
        data["zram_orig_bytes"] = orig
        data["zram_compr_bytes"] = compr
        if compr > 0 and orig > 0:
            data["zram_ratio"] = orig / float(compr)
    comp_raw = _read_text("/sys/block/zram0/comp_algorithm")
    m_algo = re.search(r"\[([^\]]+)\]", comp_raw)
    if m_algo:
        primary_algo = m_algo.group(1).strip()
        recomp_raw = _read_text("/sys/block/zram0/recomp_algorithm")
        if primary_algo == "lz4" and "zstd" in recomp_raw:
            data["zram_algo"] = "lz4+zstd"
        else:
            data["zram_algo"] = primary_algo

    return data


def get_storage_info():
    """One-shot rootfs & /tmp mount inspection."""
    info = {
        "root_source": "",
        "root_fstype": "",
        "root_options": "",
        "root_on_sd": False,
        "btrfs_compress": "",
        "btrfs_discard": False,
        "tmp_is_tmpfs": False,
        "tmp_size_bytes": 0,
    }
    try:
        out = subprocess.check_output(
            ["/usr/bin/findmnt", "-n", "-o", "SOURCE,FSTYPE,OPTIONS", "/"],
            text=True,
            timeout=5,
        ).strip()
        parts = out.split(None, 2)
        if len(parts) >= 2:
            src = parts[0].split("[", 1)[0]
            info["root_source"] = src
            info["root_fstype"] = parts[1]
            info["root_options"] = parts[2] if len(parts) > 2 else ""
            info["root_on_sd"] = os.path.basename(src).startswith("mmcblk0")
            m_comp = re.search(r"compress=([^,]+)", info["root_options"])
            if m_comp:
                info["btrfs_compress"] = m_comp.group(1)
            info["btrfs_discard"] = "discard=async" in info["root_options"]
    except Exception:
        pass

    try:
        out = subprocess.check_output(
            ["/usr/bin/findmnt", "-n", "-o", "FSTYPE", "/tmp"],
            text=True,
            timeout=5,
        ).strip()
        if out == "tmpfs":
            info["tmp_is_tmpfs"] = True
            st = os.statvfs("/tmp")
            info["tmp_size_bytes"] = st.f_blocks * st.f_frsize
    except Exception:
        pass
    return info


def get_lmde_pkg_count():
    try:
        out = subprocess.check_output(
            ["/usr/bin/dpkg-query", "-W", "-f=${Version}\n"],
            text=True,
            timeout=8,
        )
        return sum(1 for line in out.splitlines() if "pi5" in line)
    except Exception:
        return 0


def parse_boot_config(path=None):
    """Parse current effective boot settings from /boot/firmware/config.txt (or tryboot.txt)."""
    target = path or (TRYBOOT_TXT if is_in_tryboot() and os.path.isfile(TRYBOOT_TXT) else CONFIG_TXT)
    cfg = {
        "oc_preset": "stock",
        "custom_arm_freq": 2400,
        "custom_ov_mv": 0,
        "custom_v3d_enabled": False,
        "custom_v3d_freq": 1150,
        "fan_preset": "standard",
        "custom_fan_temps": [50, 60, 68, 75],
        "custom_fan_speeds": [30, 50, 75, 100],
        "custom_fan_hyst": 5,
        "pcie_gen3": False,
        "i2c": False,
        "spi": False,
        "i2s": False,
        "uart0": False,
        "leds_off": False,
        "usb_max_current": False,
        "has_backup": os.path.isfile(LKG_BACKUP),
        "raw_text": "",
    }
    text = _read_text(target, "")
    cfg["raw_text"] = text
    if not text:
        return cfg

    arm_freq = 0
    ov_delta = 0
    v3d_freq = 0
    fan_temps_mc = [None, None, None, None]
    fan_speeds_pwm = [None, None, None, None]
    fan_hysts_mc = [None, None, None, None]
    pwr_off = False
    act_off = False

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith("["):
            continue
        if line.startswith("arm_freq="):
            try:
                arm_freq = int(line.split("=", 1)[1].strip())
            except ValueError:
                pass
        elif line.startswith("over_voltage_delta="):
            try:
                ov_delta = int(line.split("=", 1)[1].strip())
            except ValueError:
                pass
        elif line.startswith("v3d_freq="):
            try:
                v3d_freq = int(line.split("=", 1)[1].strip())
            except ValueError:
                pass
        elif line == "usb_max_current_enable=1":
            cfg["usb_max_current"] = True
        elif line.startswith("dtparam="):
            tokens = [t.strip() for t in line[8:].split(",") if t.strip()]
            for tok in tokens:
                if tok == "pciex1_gen=3":
                    cfg["pcie_gen3"] = True
                elif tok in ("i2c_arm=on", "i2c=on", "i2c_arm"):
                    cfg["i2c"] = True
                elif tok in ("spi=on", "spi"):
                    cfg["spi"] = True
                elif tok in ("i2s=on", "i2s"):
                    cfg["i2s"] = True
                elif tok in ("uart0=on", "uart0"):
                    cfg["uart0"] = True
                elif tok == "pwr_led_activelow=off":
                    pwr_off = True
                elif tok == "act_led_activelow=off":
                    act_off = True
                else:
                    m_ft = re.fullmatch(r"fan_temp([0-3])=(\d+)", tok)
                    if m_ft:
                        fan_temps_mc[int(m_ft.group(1))] = int(m_ft.group(2))
                        continue
                    m_fs = re.fullmatch(r"fan_temp([0-3])_speed=(\d+)", tok)
                    if m_fs:
                        fan_speeds_pwm[int(m_fs.group(1))] = int(m_fs.group(2))
                        continue
                    m_fh = re.fullmatch(r"fan_temp([0-3])_hyst=(\d+)", tok)
                    if m_fh:
                        fan_hysts_mc[int(m_fh.group(1))] = int(m_fh.group(2))

    # Populate custom OC fields from parsed values
    if 1800 <= arm_freq <= 3000:
        cfg["custom_arm_freq"] = arm_freq
    elif arm_freq > 0:
        cfg["custom_arm_freq"] = max(1800, min(3000, arm_freq))
    cfg["custom_ov_mv"] = max(-50, min(50, int(round(ov_delta / 1000.0))))
    if v3d_freq > 0:
        cfg["custom_v3d_enabled"] = True
        cfg["custom_v3d_freq"] = max(800, min(1300, v3d_freq))

    # Match exact OC preset or fall back to "custom"
    if v3d_freq > 0:
        cfg["oc_preset"] = "custom"
    elif arm_freq in (0, 2400) and ov_delta == 0:
        cfg["oc_preset"] = "stock"
    elif arm_freq in (0, 2400) and ov_delta == -20000:
        cfg["oc_preset"] = "undervolt"
    elif arm_freq == 2600 and ov_delta == 15000:
        cfg["oc_preset"] = "mild"
    elif arm_freq == 2800 and ov_delta == 30000:
        cfg["oc_preset"] = "perf"
    else:
        cfg["oc_preset"] = "custom"

    # Match fan preset or populate custom 4-stage curve
    if any(t is not None for t in fan_temps_mc):
        default_t = [50000, 60000, 67500, 75000]
        default_s = [75, 125, 175, 250]
        eff_t = [fan_temps_mc[i] if fan_temps_mc[i] is not None else default_t[i] for i in range(4)]
        eff_s = [fan_speeds_pwm[i] if fan_speeds_pwm[i] is not None else default_s[i] for i in range(4)]
        eff_h = next((h for h in fan_hysts_mc if h is not None), 5000)

        cfg["custom_fan_temps"] = [max(30, min(80, int(round(t / 1000.0)))) for t in eff_t]
        cfg["custom_fan_speeds"] = [max(0, min(100, int(round(s * 100.0 / 255.0)))) for s in eff_s]
        cfg["custom_fan_speeds"][3] = max(60, cfg["custom_fan_speeds"][3])
        cfg["custom_fan_hyst"] = max(2, min(10, int(round(eff_h / 1000.0))))

        if eff_t == [55000, 65000, 72000, 78000] and eff_s == [75, 125, 175, 250] and eff_h == 5000:
            cfg["fan_preset"] = "quiet"
        elif eff_t == [42000, 52000, 60000, 68000] and eff_s == [95, 150, 200, 255] and eff_h == 5000:
            cfg["fan_preset"] = "cool"
        elif eff_t == [50000, 60000, 67500, 75000] and eff_s == [75, 125, 175, 250] and eff_h == 5000:
            cfg["fan_preset"] = "standard"
        else:
            cfg["fan_preset"] = "custom"
    else:
        cfg["fan_preset"] = "standard"

    cfg["leds_off"] = pwr_off and act_off
    return cfg


def get_tryboot_managed_lines():
    """Extract managed settings & LMDE Pi 5 kernel lines from tryboot.txt for confirmation display."""
    text = _read_text(TRYBOOT_TXT, "")
    out = []
    inside = False
    kernel_begin = "# --- BEGIN LMDE-PI5-KERNEL (managed) ---"
    kernel_end = "# --- END LMDE-PI5-KERNEL ---"
    for line in text.splitlines():
        s = line.strip()
        if s in (BLOCK_BEGIN, kernel_begin):
            inside = True
            continue
        if s in (BLOCK_END, kernel_end):
            inside = False
            continue
        if inside and s and s not in ("[all]", "[pi5]"):
            if s.startswith("os_prefix=lmde-pi5"):
                out.append(f"Kernel: {os.uname().release} ({s})")
            else:
                out.append(s)
    return out


def parse_suspend_config():
    """Read effective universal rpi-suspend knobs (defaults -> main -> drop-ins)."""
    cfg = {
        "installed": os.path.isfile("/usr/bin/rpi-suspend"),
        "WAKE_ON_KEYBOARD": True,
        "WAKE_ON_MOUSE_CLICK": True,
        "SLEEP_WIFI_RFKILL": False,
        "SLEEP_BLUETOOTH_RFKILL": False,
        "SLEEP_FAN_SILENT": True,
        "SLEEP_NVME_POWERSAVE": False,
        "SLEEP_SD_SLOT_POWERSAVE": False,
        "WATCHDOG_THERMAL_ENABLE": True,
        "WATCHDOG_THERMAL_TEMP_MC": 68000,
    }
    files = []
    if os.path.isfile(SUSPEND_CONF):
        files.append(SUSPEND_CONF)
    files.extend(sorted(glob.glob(os.path.join(SUSPEND_CONF_DIR, "*.conf"))))

    for path in files:
        for raw_line in _read_text(path, "").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k == "WATCHDOG_THERMAL_TEMP_MC":
                try:
                    cfg[k] = max(60000, min(85000, int(v)))
                except ValueError:
                    pass
            elif k in cfg and isinstance(cfg[k], bool):
                cfg[k] = v.lower() in ("true", "1", "yes", "on")
    return cfg


def get_configured_zram_mib():
    """Read configured ZRAM cap from rpi-swap drop-in or zram-generator.conf."""
    txt = _read_text(RPI_SWAP_CONF, "")
    m = re.search(r"^\s*MaxSizeMiB\s*=\s*(\d+)", txt, re.MULTILINE)
    if m:
        return int(m.group(1))
    txt2 = _read_text(ZRAM_GEN_CONF, "")
    m2 = re.search(r"min\s*\(\s*ram\s*,\s*(\d+)\s*\)", txt2)
    if m2:
        return int(m2.group(1))
    return 8192


def get_eeprom_info():
    """Unprivileged read-only EEPROM version & config via vcgencmd."""
    info = {
        "available": False,
        "version": "",
        "boot_order": "0xf461",
        "boot_order_custom": "",
        "power_off_on_halt": False,
    }
    vc = shutil.which("vcgencmd") or "/usr/bin/vcgencmd"
    if not os.path.isfile(vc):
        return info
    try:
        ver_out = subprocess.check_output([vc, "bootloader_version"], text=True, timeout=4).strip()
        if ver_out:
            info["available"] = True
            info["version"] = ver_out.splitlines()[0].strip()
    except Exception:
        pass
    try:
        cfg_out = subprocess.check_output([vc, "bootloader_config"], text=True, timeout=4)
        for line in cfg_out.splitlines():
            s = line.strip()
            if s.startswith("BOOT_ORDER="):
                bo = s.split("=", 1)[1].strip().lower()
                if bo in ("0xf416", "0xf461", "0xf164"):
                    info["boot_order"] = bo
                    info["boot_order_custom"] = ""
                elif bo:
                    info["boot_order"] = "keep"
                    info["boot_order_custom"] = bo
            elif s.startswith("POWER_OFF_ON_HALT="):
                info["power_off_on_halt"] = s.split("=", 1)[1].strip() == "1"
    except Exception:
        pass
    return info


def is_rpi_beta_repo_enabled():
    if os.path.isfile(BETA_SOURCES):
        return True
    # Also detect manual 'beta' component in any archive.raspberrypi.com *.sources / *.list file
    for path in sorted(glob.glob("/etc/apt/sources.list.d/*.sources") + glob.glob("/etc/apt/sources.list.d/*.list")):
        txt = _read_text(path, "")
        if "archive.raspberrypi.com" not in txt:
            continue
        if path.endswith(".sources"):
            for line in txt.splitlines():
                s = line.strip()
                if s.startswith("Components:") and "beta" in s.split(":", 1)[1].split():
                    return True
        else:
            for line in txt.splitlines():
                s = line.split("#", 1)[0].strip()
                if s.startswith("deb ") and "archive.raspberrypi.com" in s and " beta" in f" {s} ":
                    return True
    return False


def call_helper(payload):
    """Invoke the hardened root helper via pkexec using JSON over stdin."""
    if not os.path.isfile(HELPER_PATH):
        return {"ok": False, "error": f"Helper not found: {HELPER_PATH}"}
    try:
        proc = subprocess.run(
            ["/usr/bin/pkexec", HELPER_PATH],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            timeout=140,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Operation timed out"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    stdout = (proc.stdout or "").strip()
    if stdout:
        try:
            return json.loads(stdout.splitlines()[-1])
        except json.JSONDecodeError:
            pass

    # pkexec returns 126 when user dismisses the Polkit authentication dialog
    if proc.returncode == 126:
        return {"ok": False, "cancelled": True, "error": "Authentication cancelled"}
    err = (proc.stderr or stdout or f"Helper exited with code {proc.returncode}").strip()
    return {"ok": False, "error": err}


def request_logind_reboot():
    """Request a standard passwordless reboot via systemd-logind D-Bus (active local session)."""
    try:
        import dbus
        bus = dbus.SystemBus()
        obj = bus.get_object("org.freedesktop.login1", "/org/freedesktop/login1")
        mgr = dbus.Interface(obj, "org.freedesktop.login1.Manager")
        mgr.Reboot(False)
        return True
    except Exception:
        try:
            subprocess.Popen(["/usr/bin/systemctl", "reboot"])
            return True
        except Exception:
            return False


class PowerProfilesClient:
    """Event-driven D-Bus client for rpi-power-profiles (org.freedesktop.UPower.PowerProfiles)."""

    BUS_NAME = "org.freedesktop.UPower.PowerProfiles"
    OBJ_PATH = "/org/freedesktop/UPower/PowerProfiles"
    IFACE = "org.freedesktop.UPower.PowerProfiles"
    PROPS_IFACE = "org.freedesktop.DBus.Properties"

    def __init__(self, on_change_cb=None):
        self.available = False
        self.active_profile = "balanced"
        self.degraded = ""
        self._on_change_cb = on_change_cb
        self._props = None
        self._connect()

    def _connect(self):
        try:
            import dbus
            from dbus.mainloop.glib import DBusGMainLoop
            DBusGMainLoop(set_as_default=True)
            bus = dbus.SystemBus()
            obj = bus.get_object(self.BUS_NAME, self.OBJ_PATH)
            self._props = dbus.Interface(obj, self.PROPS_IFACE)
            all_p = self._props.GetAll(self.IFACE)
            self.active_profile = str(all_p.get("ActiveProfile", "balanced"))
            self.degraded = str(all_p.get("PerformanceDegraded", ""))
            self.available = True
            bus.add_signal_receiver(
                self._on_properties_changed,
                signal_name="PropertiesChanged",
                dbus_interface=self.PROPS_IFACE,
                bus_name=self.BUS_NAME,
                path=self.OBJ_PATH,
            )
        except Exception:
            self.available = False

    def _on_properties_changed(self, iface, changed, _invalidated):
        if iface != self.IFACE:
            return
        updated = False
        if "ActiveProfile" in changed:
            self.active_profile = str(changed["ActiveProfile"])
            updated = True
        if "PerformanceDegraded" in changed:
            self.degraded = str(changed["PerformanceDegraded"])
            updated = True
        if updated and self._on_change_cb:
            self._on_change_cb(self.active_profile, self.degraded)

    def set_profile(self, profile):
        if not self.available or self._props is None:
            return False, "Power profiles daemon unavailable"
        try:
            import dbus
            self._props.Set(self.IFACE, "ActiveProfile", dbus.String(profile))
            self.active_profile = profile
            return True, ""
        except Exception as exc:
            return False, str(exc)


def build_system_report(sensors, storage, eeprom, throttled, psu_ma, lmde_pkgs, power_profile, v3d_info=None):
    rel, preempt = get_kernel_info()
    v3d_str = ""
    if isinstance(v3d_info, dict):
        if v3d_info.get("configured_mhz"):
            v3d_str = f"{v3d_info['configured_mhz']} MHz (config)"
        elif v3d_info.get("live_mhz"):
            v3d_str = f"{v3d_info['live_mhz']} MHz (live)"
    lines = [
        "=== LMDE 7 ARM64 Raspberry Pi System Report ===",
        f"Model:          {get_board_model()}",
        f"Kernel:         {rel} ({'PREEMPT' if preempt else 'standard'})",
        f"Power Profile:  {power_profile}",
        f"PSU Max:        {psu_ma} mA" if psu_ma else "PSU Max:        unknown",
        f"Throttled:      0x{throttled:x}" if throttled is not None else "Throttled:      n/a",
        f"SoC Temp:       {sensors['soc_temp_c']:.1f} C" if sensors["soc_temp_c"] is not None else "SoC Temp:       n/a",
        f"CPU Clock:      {sensors['cpu_freq_ghz']:.2f} GHz ({sensors['governor']})" if sensors["cpu_freq_ghz"] is not None else "CPU Clock:      n/a",
        *( [f"V3D GPU Clock:  {v3d_str}"] if v3d_str else [] ),
        f"PWM Fan:        {sensors['fan_rpm']} RPM" if sensors["fan_rpm"] is not None else ("PWM Fan:        passive/none"),
        f"NVMe Temp/Link: {sensors['nvme_temp_c']:.1f} C / {sensors['nvme_link_speed']}" if sensors["nvme_temp_c"] is not None else f"NVMe Link:      {sensors['nvme_link_speed'] or 'none'}",
        f"RP1 Temp:       {sensors['rp1_temp_c']:.1f} C" if sensors["rp1_temp_c"] is not None else "RP1 Temp:       n/a",
        f"Root FS:        {storage['root_source']} ({storage['root_fstype']}, compress={storage['btrfs_compress'] or 'none'}, discard={'async' if storage['btrfs_discard'] else 'off'})",
        f"ZRAM Config:    {get_configured_zram_mib()} MiB",
        f"EEPROM:         {eeprom['version'] or 'n/a'} (BOOT_ORDER={eeprom['boot_order']}, POWER_OFF_ON_HALT={int(eeprom['power_off_on_halt'])})",
        f"RPi Beta Repo:  {'enabled' if is_rpi_beta_repo_enabled() else 'disabled'}",
        f"LMDE +c0pi5 Pkgs:{lmde_pkgs}",
    ]
    return "\n".join(lines) + "\n"
