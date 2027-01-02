# SPDX-License-Identifier: GPL-2.0-or-later
"""
Unprivileged read-only hardware/config reader + Polkit helper JSON client
and UPower PowerProfiles D-Bus client for lmde-pi-settings 2.0.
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
RASPI_BETA_SOURCES = "/etc/apt/sources.list.d/raspi-beta.sources"
EEPROM_FW_DIR = "/lib/firmware/raspberrypi/bootloader-2712"

CPU_PRESET_VALUES = {
    "stock": (2400, 0),
    "undervolt": (2400, -20),
    "mild": (2600, 0),
    "perf": (2800, 25),
}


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


def get_board_revision_int():
    """Read Raspberry Pi new-style hardware revision code as integer."""
    cpuinfo = _read_text("/proc/cpuinfo", "")
    m = re.search(r"^Revision\s*:\s*([0-9a-fA-F]+)", cpuinfo, re.MULTILINE)
    if m:
        try:
            return int(m.group(1), 16)
        except ValueError:
            pass
    return _read_be_u32("/sys/firmware/devicetree/base/system/linux,revision", default=0)


def get_soc_stepping_info(config_v3d_explicit=False, v3d_info=None):
    """
    Detect BCM2712 C1 (Rev 1.0 -> 960 MHz V3D) vs D0 (Rev 1.1+ / Pi 500 / CM5 -> 1150 MHz V3D).
    Cross-checks live firmware default when v3d_freq= is not explicitly set in config.txt.
    """
    rev = get_board_revision_int()
    model_type = (rev >> 4) & 0xFF if rev else 0x17
    pcb_rev = rev & 0xF if rev else 1

    # Pi 500 (0x19), CM5 (0x18), CM5 Lite (0x1A), and Pi 5B Rev 1.1+ (pcb_rev >= 1) use D0
    is_d0 = (model_type in (0x18, 0x19, 0x1A)) or (pcb_rev >= 1)

    if is_d0:
        info = {
            "stepping": "D0",
            "rev_label": f"Rev 1.{pcb_rev}" if rev else "Rev 1.1",
            "stock_v3d_mhz": 1150,
            "v3d_max_mhz": 1400,
            "v3d_perf_limit": 1250,
            "v3d_presets": {"stock": 1150, "mild": 1200, "perf": 1250},
        }
    else:
        info = {
            "stepping": "C1",
            "rev_label": "Rev 1.0",
            "stock_v3d_mhz": 960,
            "v3d_max_mhz": 1300,
            "v3d_perf_limit": 1100,
            "v3d_presets": {"stock": 960, "mild": 1025, "perf": 1100},
        }

    # If config.txt does NOT override v3d_freq, trust actual firmware stock clock
    if not config_v3d_explicit and isinstance(v3d_info, dict):
        fw_mhz = v3d_info.get("configured_mhz")
        if fw_mhz in (910, 960) and info["stock_v3d_mhz"] != fw_mhz:
            info["stock_v3d_mhz"] = fw_mhz
            info["v3d_max_mhz"] = 1300
            info["v3d_perf_limit"] = 1100
            info["v3d_presets"] = {"stock": fw_mhz, "mild": 1025, "perf": 1100}
        elif fw_mhz == 1150 and info["stock_v3d_mhz"] != 1150:
            info["stock_v3d_mhz"] = 1150
            info["v3d_max_mhz"] = 1400
            info["v3d_perf_limit"] = 1250
            info["v3d_presets"] = {"stock": 1150, "mild": 1200, "perf": 1250}

    return info


def get_kernel_info():
    rel = platform.release()
    ver = platform.version()
    preempt = "PREEMPT" in ver.upper()
    return rel, preempt


def get_kernel_4k_info():
    """Detect active page size and which kernel variants (16K, 4K, Experimental) are staged."""
    try:
        page_size_kb = os.sysconf("SC_PAGE_SIZE") // 1024
    except Exception:
        page_size_kb = 16

    lmde_dir = os.path.join(BOOT_DIR, "lmde-pi5")
    exp_dir = os.path.join(BOOT_DIR, "lmde-pi5-exp")
    has_lmde_16k = (
        os.path.isfile(os.path.join(lmde_dir, "kernel_2712.img"))
        and os.path.isfile(os.path.join(lmde_dir, "initramfs_2712"))
    )
    kver_16k = _read_text(os.path.join(lmde_dir, ".kver"), "") if has_lmde_16k else ""
    available_exp = (
        os.path.isfile(os.path.join(exp_dir, "kernel_2712.img"))
        and os.path.isfile(os.path.join(exp_dir, "initramfs_2712"))
    )
    kver_exp = _read_text(os.path.join(exp_dir, ".kver"), "") if available_exp else ""

    available_4k = False
    source_4k = None
    kver_4k = ""
    if (
        os.path.isfile(os.path.join(lmde_dir, "kernel8.img"))
        and os.path.isfile(os.path.join(lmde_dir, "initramfs8"))
    ):
        available_4k = True
        source_4k = "lmde-pi5"
        kver_4k = _read_text(os.path.join(lmde_dir, ".kver-4k"), "")
    elif (
        os.path.isfile(os.path.join(BOOT_DIR, "kernel8.img"))
        and os.path.isfile(os.path.join(BOOT_DIR, "initramfs8"))
    ):
        available_4k = True
        source_4k = "firmware-root"

    return {
        "page_size_kb": page_size_kb,
        "available_4k": available_4k,
        "source_4k": source_4k,
        "kver_4k": kver_4k,
        "has_lmde_16k": has_lmde_16k,
        "kver_16k": kver_16k,
        "available_exp": available_exp,
        "kver_exp": kver_exp,
    }


KERNEL_CATALOG = (
    {
        "id": "16k",
        "meta_pkg": "linux-image-lmde-pi5",
        "headers_meta": "linux-headers-lmde-pi5",
        "suffix": "-lmde-pi5",
        "removable": False,
    },
    {
        "id": "4k",
        "meta_pkg": "linux-image-lmde-pi5-4k",
        "headers_meta": "linux-headers-lmde-pi5-4k",
        "suffix": "-lmde-pi5-4k",
        "removable": True,
    },
    {
        "id": "exp",
        "meta_pkg": "linux-image-lmde-pi5-exp",
        "headers_meta": "linux-headers-lmde-pi5-exp",
        "suffix": "-lmde-pi5-exp",
        "removable": True,
    },
)


def get_lmde_kernel_catalog():
    """Return status of all 3 curated LMDE Pi 5 kernel packages (installed, running, APT candidate)."""
    k4 = get_kernel_4k_info()
    running_kver = platform.release()

    installed_pkgs = {}
    try:
        out = subprocess.check_output(
            ["/usr/bin/dpkg-query", "-W", "-f=${Package}\t${Status}\t${Version}\n", "linux-image-*lmde-pi5*"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=8,
        )
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) == 3 and "install ok installed" in parts[1]:
                installed_pkgs[parts[0].strip()] = parts[2].strip()
    except Exception:
        pass

    apt_candidates = {}
    try:
        meta_names = [item["meta_pkg"] for item in KERNEL_CATALOG]
        out = subprocess.check_output(
            ["/usr/bin/apt-cache", "policy", *meta_names],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=8,
        )
        cur_pkg = ""
        for raw in out.splitlines():
            if raw and not raw[0].isspace() and raw.endswith(":"):
                cur_pkg = raw[:-1].strip()
            elif cur_pkg and raw.strip().startswith("Candidate:"):
                cand = raw.split(":", 1)[1].strip()
                if cand and cand != "(none)":
                    apt_candidates[cur_pkg] = cand
    except Exception:
        pass

    staged_kvers = {
        "16k": k4.get("kver_16k", ""),
        "4k": k4.get("kver_4k", ""),
        "exp": k4.get("kver_exp", ""),
    }

    catalog = []
    for item in KERNEL_CATALOG:
        vid = item["id"]
        suffix = item["suffix"]
        meta_pkg = item["meta_pkg"]
        kver = staged_kvers.get(vid, "")
        has_pkg = meta_pkg in installed_pkgs or any(
            p.startswith("linux-image-") and p.endswith(suffix) for p in installed_pkgs
        )
        if not kver:
            for p in sorted(installed_pkgs):
                if p.startswith("linux-image-") and p != meta_pkg and p.endswith(suffix):
                    kver = p[len("linux-image-"):]
                    break
        installed = bool(has_pkg or (vid == "16k" and k4.get("has_lmde_16k")) or (vid == "exp" and k4.get("available_exp")) or (vid == "4k" and k4.get("source_4k") == "lmde-pi5"))
        running = running_kver.endswith(suffix)
        cand = apt_candidates.get(meta_pkg, "")
        catalog.append({
            "id": vid,
            "meta_pkg": meta_pkg,
            "installed": installed,
            "installed_kver": kver,
            "candidate_ver": cand,
            "available_in_apt": bool(cand),
            "running": running,
            "removable": item["removable"],
            "can_remove": bool(installed and not running and item["removable"]),
        })
    return catalog


def get_graphics_info():
    """Fast read-only Mesa & GTK4 renderer summary."""
    mesa_ver = ""
    try:
        out = subprocess.check_output(
            ["/usr/bin/dpkg-query", "-W", "-f=${Version}", "libgl1-mesa-dri"],
            text=True,
            timeout=5,
        ).strip()
        if out:
            mesa_ver = f"Mesa {out}"
    except Exception:
        pass
    if not mesa_ver:
        mesa_ver = "Mesa V3D / V3DV Vulkan 1.3"

    gsk = os.environ.get("GSK_RENDERER", "").strip().lower()
    if not gsk:
        env_txt = _read_text("/etc/environment.d/99-lmde.conf", "")
        m = re.search(r"^\s*GSK_RENDERER\s*=\s*(\S+)", env_txt, re.MULTILINE)
        if m:
            gsk = m.group(1).strip().lower()

    if gsk == "vulkan":
        gtk4_renderer = "Vulkan (v3dv)"
    elif gsk:
        gtk4_renderer = gsk
    else:
        gtk4_renderer = "Default"

    return {
        "mesa": mesa_ver,
        "gtk4_renderer": gtk4_renderer,
    }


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
        "zram_algo": "lz4+zstd",
    }

    temp_path = "/sys/class/thermal/thermal_zone0/temp"
    for z in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
        if _read_text(os.path.join(z, "type")) == "cpu-thermal":
            temp_path = os.path.join(z, "temp")
            break
    raw_t = _read_text(temp_path)
    if raw_t.isdigit():
        data["soc_temp_c"] = int(raw_t) / 1000.0

    freq_raw = _read_text("/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq")
    if freq_raw.isdigit():
        data["cpu_freq_ghz"] = int(freq_raw) / 1_000_000.0
    data["governor"] = _read_text("/sys/devices/system/cpu/cpufreq/policy0/scaling_governor")

    fan_dir = _find_hwmon_by_name("pwmfan")
    if fan_dir:
        data["fan_present"] = True
        rpm_raw = _read_text(os.path.join(fan_dir, "fan1_input"))
        if rpm_raw.isdigit():
            data["fan_rpm"] = int(rpm_raw)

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

    rp1_dir = _find_hwmon_by_name("rp1_adc")
    if rp1_dir:
        rt = _read_text(os.path.join(rp1_dir, "temp1_input"))
        if rt.isdigit():
            data["rp1_temp_c"] = int(rt) / 1000.0

    meminfo = _read_text("/proc/meminfo")
    m_mem = re.search(r"^MemTotal:\s+(\d+)\s+kB", meminfo, re.MULTILINE)
    if m_mem:
        data["ram_total_bytes"] = int(m_mem.group(1)) * 1024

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


def match_cpu_preset(arm_freq, ov_mv):
    for key, (f_val, ov_val) in CPU_PRESET_VALUES.items():
        if arm_freq == f_val and ov_mv == ov_val:
            return key
    return "custom"


def match_v3d_preset(v3d_freq, stepping_info):
    presets = stepping_info.get("v3d_presets", {"stock": 1150, "mild": 1200, "perf": 1250})
    for key, val in presets.items():
        if v3d_freq == val:
            return key
    return "custom"


def parse_boot_config(path=None, stepping_info=None):
    """Parse current effective boot settings from /boot/firmware/config.txt (or tryboot.txt)."""
    target = path or (TRYBOOT_TXT if is_in_tryboot() and os.path.isfile(TRYBOOT_TXT) else CONFIG_TXT)
    stock_v3d = stepping_info["stock_v3d_mhz"] if stepping_info else 1150
    cfg = {
        "oc_preset": "stock",
        "custom_arm_freq": 2400,
        "custom_ov_mv": 0,
        "v3d_explicit": False,
        "v3d_preset": "stock",
        "v3d_freq": stock_v3d,
        "fan_preset": "standard",
        "custom_fan_temps": [50, 60, 68, 75],
        "custom_fan_speeds": [29, 49, 69, 98],
        "custom_fan_hyst": 5,
        "pcie_gen3": False,
        "i2c": False,
        "spi": False,
        "i2s": False,
        "uart0": False,
        "camera_auto_detect": True,
        "display_auto_detect": True,
        "onboard_wifi": True,
        "onboard_bt": True,
        "leds_off": False,
        "usb_max_current": False,
        "kernel_variant": "16k",
        "has_backup": os.path.isfile(LKG_BACKUP),
        "raw_text": "",
    }
    text = _read_text(target, "")
    cfg["raw_text"] = text
    if not text:
        return cfg

    arm_freq = 2400
    ov_delta = 0
    v3d_freq = 0
    fan_temps_mc = [None, None, None, None]
    fan_speeds_pwm = [None, None, None, None]
    fan_hysts_mc = [None, None, None, None]
    pwr_off = False
    act_off = False
    eff_kernel = ""
    eff_os_prefix = ""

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
        elif line.startswith("camera_auto_detect="):
            val = line.split("=", 1)[1].strip()
            cfg["camera_auto_detect"] = val != "0"
        elif line.startswith("display_auto_detect="):
            val = line.split("=", 1)[1].strip()
            cfg["display_auto_detect"] = val != "0"
        elif line.startswith("dtoverlay="):
            ovl = line.split("=", 1)[1].strip().split(",", 1)[0].strip()
            if ovl in ("disable-wifi-pi5", "disable-wifi"):
                cfg["onboard_wifi"] = False
            elif ovl in ("disable-bt-pi5", "disable-bt"):
                cfg["onboard_bt"] = False
        elif line.startswith("kernel="):
            eff_kernel = line.split("=", 1)[1].strip()
        elif line.startswith("os_prefix="):
            eff_os_prefix = line.split("=", 1)[1].strip().rstrip("/")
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

    # CPU clock & voltage
    cfg["custom_arm_freq"] = max(1800, min(3200, arm_freq))
    cfg["custom_ov_mv"] = max(-50, min(60, int(round(ov_delta / 1000.0))))
    cfg["oc_preset"] = match_cpu_preset(cfg["custom_arm_freq"], cfg["custom_ov_mv"])

    # GPU V3D clock (independent of CPU!)
    if v3d_freq > 0:
        cfg["v3d_explicit"] = True
        cfg["v3d_freq"] = max(800, min(1400, v3d_freq))
    else:
        cfg["v3d_explicit"] = False
        cfg["v3d_freq"] = stock_v3d
    if stepping_info:
        cfg["v3d_preset"] = match_v3d_preset(cfg["v3d_freq"], stepping_info)
    else:
        cfg["v3d_preset"] = "stock" if not cfg["v3d_explicit"] else "custom"

    # Fan curve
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
    if eff_kernel == "kernel8.img":
        cfg["kernel_variant"] = "4k"
    elif eff_os_prefix in ("lmde-pi5-exp", "lmde-pi5-exp-next"):
        cfg["kernel_variant"] = "exp"
    else:
        cfg["kernel_variant"] = "16k"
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
    """Read configured ZRAM cap from rpi-swap drop-in or zram-generator.conf (0 = disabled)."""
    txt = _read_text(RPI_SWAP_CONF, "")
    if txt:
        if re.search(r"^\s*Mechanism\s*=\s*none\b", txt, re.MULTILINE | re.IGNORECASE):
            return 0
        m = re.search(r"^\s*MaxSizeMiB\s*=\s*(\d+)", txt, re.MULTILINE)
        if m:
            return int(m.group(1))
    txt2 = _read_text(ZRAM_GEN_CONF, "")
    if txt2:
        if "[zram0]" not in txt2:
            return 0
        m2 = re.search(r"min\s*\(\s*ram\s*,\s*(\d+)\s*\)", txt2)
        if m2:
            return int(m2.group(1))
    return 8192


def get_zram_plan(ram_bytes, current_mib=None):
    """Return RAM-aware ZRAM options and recommended cap in MiB (0 = disabled)."""
    ram_gib = max(1, int(round(ram_bytes / (1024 ** 3)))) if ram_bytes > 0 else 8
    if ram_gib <= 1:
        options = [1024]
        rec = 1024
    elif ram_gib <= 2:
        options = [1024, 2048]
        rec = 2048
    elif ram_gib <= 4:
        options = [2048, 4096, 0]
        rec = 4096
    elif ram_gib <= 8:
        options = [4096, 8192, 0]
        rec = 8192
    else:
        options = [4096, 8192, 12288, 0]
        rec = 8192

    if current_mib in (0, 1024, 2048, 4096, 8192, 12288) and current_mib not in options:
        options.append(current_mib)
    return {
        "ram_gib": ram_gib,
        "options": options,
        "recommended_mib": rec,
    }


def _read_local_eeprom_catalog(fw_dir=EEPROM_FW_DIR):
    """
    Unprivileged, instant (<5 ms) scan of rpi-eeprom Stable (default) & Beta (latest)
    firmware releases from /lib/firmware/raspberrypi/bootloader-2712/versions.txt.
    """
    stable_ver, stable_epoch = "", 0
    beta_ver, beta_epoch = "", 0

    versions_txt = os.path.join(fw_dir, "versions.txt")
    if os.path.isfile(versions_txt):
        for raw in _read_text(versions_txt, "").splitlines():
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            ver, epoch_s, _git, rel = parts[0], parts[1], parts[2], parts[3]
            if not epoch_s.isdigit():
                continue
            epoch = int(epoch_s)
            if rel == "default" and epoch > stable_epoch:
                stable_ver, stable_epoch = ver, epoch
            if rel in ("default", "latest") and epoch > beta_epoch:
                beta_ver, beta_epoch = ver, epoch

    # Fallback: scan filenames if versions.txt was unavailable
    if not stable_ver:
        bins = sorted(glob.glob(os.path.join(fw_dir, "default", "pieeprom-*.bin")))
        if bins:
            m = re.search(r"pieeprom-(\d{4}-\d{2}-\d{2})\.bin$", bins[-1])
            if m:
                stable_ver = m.group(1)
    if not beta_ver:
        bins = sorted(glob.glob(os.path.join(fw_dir, "latest", "pieeprom-*.bin")))
        if bins:
            m = re.search(r"pieeprom-(\d{4}-\d{2}-\d{2})\.bin$", bins[-1])
            if m:
                beta_ver = m.group(1)

    return stable_ver, stable_epoch, beta_ver, beta_epoch


def get_eeprom_info():
    """Unprivileged read-only EEPROM version, Stable/Beta update check & config via vcgencmd."""
    info = {
        "available": False,
        "version": "",
        "version_date": "",
        "timestamp": 0,
        "stable_version": "",
        "stable_epoch": 0,
        "stable_update_available": False,
        "beta_version": "",
        "beta_epoch": 0,
        "beta_update_available": False,
        "boot_order": "0xf461",
        "boot_order_custom": "",
        "psu_max_current": "auto",
        "psu_max_current_custom": "",
        "power_off_on_halt": False,
    }
    vc = shutil.which("vcgencmd") or "/usr/bin/vcgencmd"
    if not os.path.isfile(vc):
        return info
    try:
        ver_out = subprocess.check_output([vc, "bootloader_version"], text=True, timeout=4).strip()
        if ver_out:
            info["available"] = True
            first = ver_out.splitlines()[0].strip()
            info["version"] = first
            m_date = re.search(r"(\d{4})/(\d{2})/(\d{2})", first)
            if m_date:
                info["version_date"] = f"{m_date.group(1)}-{m_date.group(2)}-{m_date.group(3)}"
            m_ts = re.search(r"^timestamp\s+(\d+)", ver_out, re.MULTILINE)
            if m_ts:
                info["timestamp"] = int(m_ts.group(1))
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
            elif s.startswith("PSU_MAX_CURRENT="):
                pmc = s.split("=", 1)[1].strip()
                if pmc in ("3000", "5000"):
                    info["psu_max_current"] = pmc
                    info["psu_max_current_custom"] = ""
                elif pmc:
                    info["psu_max_current"] = "keep"
                    info["psu_max_current_custom"] = pmc
            elif s.startswith("POWER_OFF_ON_HALT="):
                info["power_off_on_halt"] = s.split("=", 1)[1].strip() == "1"
    except Exception:
        pass

    s_ver, s_ep, b_ver, b_ep = _read_local_eeprom_catalog()
    info["stable_version"] = s_ver
    info["stable_epoch"] = s_ep
    info["beta_version"] = b_ver
    info["beta_epoch"] = b_ep
    if info["timestamp"] > 0:
        info["stable_update_available"] = bool(s_ep > info["timestamp"])
        info["beta_update_available"] = bool(b_ep > info["timestamp"])
    elif info["version_date"]:
        info["stable_update_available"] = bool(s_ver and s_ver > info["version_date"])
        info["beta_update_available"] = bool(b_ver and b_ver > info["version_date"])

    return info


def is_rpi_beta_repo_enabled(sources_dir="/etc/apt/sources.list.d"):
    """
    Accurately detect whether an active Raspberry Pi OS beta repository is enabled,
    respecting DEB822 `Enabled: no` stanzas (100% in sync with mintsources).
    """
    for path in sorted(glob.glob(os.path.join(sources_dir, "*.sources"))):
        txt = _read_text(path, "")
        if "archive.raspberrypi.com" not in txt:
            continue
        for stanza in re.split(r"\n\s*\n", txt):
            uris = ""
            comps = []
            enabled = True
            for raw in stanza.splitlines():
                s = raw.strip()
                if not s or s.startswith("#") or ":" not in s:
                    continue
                k, v = s.split(":", 1)
                kl = k.strip().lower()
                vl = v.strip()
                if kl == "uris":
                    uris = vl
                elif kl == "components":
                    comps = vl.split()
                elif kl == "enabled":
                    enabled = vl.lower() not in ("no", "false", "0")
            if "archive.raspberrypi.com" in uris and "beta" in comps and enabled:
                return True

    for path in sorted(glob.glob(os.path.join(sources_dir, "*.list"))):
        txt = _read_text(path, "")
        if "archive.raspberrypi.com" not in txt:
            continue
        for raw in txt.splitlines():
            line = raw.split("#", 1)[0].strip()
            if line.startswith("deb ") and "archive.raspberrypi.com" in line and " beta" in f" {line} ":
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
            timeout=300,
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


def build_system_report(
    sensors,
    storage,
    eeprom,
    throttled,
    psu_ma,
    lmde_pkgs,
    power_profile,
    v3d_info=None,
    stepping_info=None,
    kernel_4k=None,
):
    rel, preempt = get_kernel_info()
    v3d_str = ""
    if isinstance(v3d_info, dict):
        if v3d_info.get("configured_mhz"):
            v3d_str = f"{v3d_info['configured_mhz']} MHz (config)"
        elif v3d_info.get("live_mhz"):
            v3d_str = f"{v3d_info['live_mhz']} MHz (live)"
    step_str = (
        f"BCM2712 {stepping_info['stepping']} ({stepping_info['rev_label']}, stock V3D {stepping_info['stock_v3d_mhz']} MHz)"
        if isinstance(stepping_info, dict)
        else ""
    )
    ps_str = f"{kernel_4k['page_size_kb']} KB" if isinstance(kernel_4k, dict) else "16 KB"
    lines = [
        "=== LMDE 7 ARM64 Raspberry Pi System Report ===",
        f"Model:          {get_board_model()}",
        *( [f"SoC Stepping:   {step_str}"] if step_str else [] ),
        f"Kernel:         {rel} ({'PREEMPT' if preempt else 'standard'}, {ps_str} pages)",
        f"Power Profile:  {power_profile}",
        f"PSU Max:        {psu_ma} mA" if psu_ma else "PSU Max:        unknown",
        f"Throttled:      0x{throttled:x}" if throttled is not None else "Throttled:      n/a",
        f"SoC Temp:       {sensors['soc_temp_c']:.1f} C" if sensors["soc_temp_c"] is not None else "SoC Temp:       n/a",
        f"CPU Clock:      {sensors['cpu_freq_ghz']:.2f} GHz ({sensors['governor']})" if sensors["cpu_freq_ghz"] is not None else "CPU Clock:      n/a",
        *( [f"V3D GPU Clock:  {v3d_str}"] if v3d_str else [] ),
        f"PWM Fan:        {sensors['fan_rpm']} RPM" if sensors["fan_rpm"] is not None else "PWM Fan:        passive/none",
        f"NVMe Temp/Link: {sensors['nvme_temp_c']:.1f} C / {sensors['nvme_link_speed']}" if sensors["nvme_temp_c"] is not None else f"NVMe Link:      {sensors['nvme_link_speed'] or 'none'}",
        f"RP1 Temp:       {sensors['rp1_temp_c']:.1f} C" if sensors["rp1_temp_c"] is not None else "RP1 Temp:       n/a",
        f"Root FS:        {storage['root_source']} ({storage['root_fstype']}, compress={storage['btrfs_compress'] or 'none'}, discard={'async' if storage['btrfs_discard'] else 'off'})",
        f"ZRAM Config:    {get_configured_zram_mib()} MiB ({sensors.get('zram_algo', 'lz4+zstd')})",
        f"EEPROM:         {eeprom['version_date'] or eeprom['version'] or 'n/a'} (BOOT_ORDER={eeprom['boot_order']}, PSU_MAX_CURRENT={eeprom['psu_max_current']}, POWER_OFF_ON_HALT={int(eeprom['power_off_on_halt'])})",
        f"RPi Beta Repo:  {'enabled' if is_rpi_beta_repo_enabled() else 'disabled'}",
        f"LMDE +c0pi5 Pkgs:{lmde_pkgs}",
    ]
    return "\n".join(lines) + "\n"
