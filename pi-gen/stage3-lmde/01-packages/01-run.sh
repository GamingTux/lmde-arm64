#!/bin/bash -e

# Remove any Xorg configuration files from base stages
rm -rf "${ROOTFS_DIR}/etc/X11/xorg.conf.d/99-v3d.conf" \
       "${ROOTFS_DIR}/usr/share/X11/xorg.conf.d/99-v3d.conf" \
       "${ROOTFS_DIR}/etc/X11/xorg.conf.d/40-libinput-touchpad.conf" \
       "${ROOTFS_DIR}/etc/lightdm/lightdm.conf.d/90-slick-greeter.conf"

# 1. LightDM Wayland Session Wrapper & Greeter Configuration (LMDE Mint-Y styled)
install -d -m 755 "${ROOTFS_DIR}/usr/sbin" \
                  "${ROOTFS_DIR}/etc/lightdm/lightdm.conf.d" \
                  "${ROOTFS_DIR}/etc/xdg/autostart"

cat << 'EOF' > "${ROOTFS_DIR}/usr/sbin/lightdm-wayland-session"
#!/bin/bash
# Pure Wayland session wrapper for LightDM (replaces X11-only /etc/X11/Xsession)
for file in /etc/profile "$HOME/.profile" "$HOME/.xsessionrc"; do
    if [ -f "$file" ]; then
        . "$file"
    fi
done

# Support im-config (international input methods) when installed
if [ -r /etc/X11/Xsession.d/70im-config_launch ]; then
    . /etc/X11/Xsession.d/70im-config_launch
fi

export PATH="$PATH:/usr/local/sbin:/usr/sbin:/sbin"
export GTK_MODULES="${GTK_MODULES:+$GTK_MODULES:}xapp-gtk3-module"
export XDG_SESSION_TYPE="${XDG_SESSION_TYPE:-wayland}"
export XDG_CURRENT_DESKTOP="${XDG_CURRENT_DESKTOP:-X-Cinnamon}"
export XDG_SESSION_DESKTOP="${XDG_SESSION_DESKTOP:-cinnamon-wayland}"

if [ -z "$XDG_DATA_DIRS" ]; then
    export XDG_DATA_DIRS="/usr/share/gnome:${HOME}/.local/share/flatpak/exports/share:/var/lib/flatpak/exports/share:/usr/local/share:/usr/share"
else
    case ":$XDG_DATA_DIRS:" in
        *:/var/lib/flatpak/exports/share:*) ;;
        *) export XDG_DATA_DIRS="${HOME}/.local/share/flatpak/exports/share:/var/lib/flatpak/exports/share:$XDG_DATA_DIRS" ;;
    esac
fi

if command -v dbus-update-activation-environment >/dev/null 2>&1; then
    dbus-update-activation-environment --systemd --all 2>/dev/null || true
fi

# LightDM passes the entire desktop file Exec string as a single argument ($1).
# Using eval exec ensures word-splitting occurs so arguments (--wayland, etc.) are parsed.
if [ $# -gt 0 ]; then
    eval exec "$@"
else
    exec cinnamon-session-cinnamon --wayland
fi
EOF
chmod 755 "${ROOTFS_DIR}/usr/sbin/lightdm-wayland-session"

cat << 'EOF' > "${ROOTFS_DIR}/etc/lightdm/lightdm.conf.d/70-linuxmint.conf"
[SeatDefaults]
greeter-session=slick-greeter
user-session=cinnamon
EOF

# Allow administrative GUI apps (Synaptic, GParted, MintSources) via XWayland
cat << 'EOF' > "${ROOTFS_DIR}/etc/xdg/autostart/xwayland-root-xhost.desktop"
[Desktop Entry]
Type=Application
Name=XWayland Root GUI Access
Exec=sh -c 'command -v xhost >/dev/null 2>&1 && [ -n "$DISPLAY" ] && xhost +SI:localuser:root >/dev/null 2>&1 || true'
NoDisplay=true
OnlyShowIn=X-Cinnamon;
EOF

# 2. Prevent LightDM Wayland greeter system user from holding ALSA/HDMI audio devices
for unit in pipewire.socket pipewire-pulse.socket pipewire.service pipewire-pulse.service wireplumber.service filter-chain.service; do
    install -d -m 755 "${ROOTFS_DIR}/etc/systemd/user/${unit}.d"
    cat << 'EOF' > "${ROOTFS_DIR}/etc/systemd/user/${unit}.d/nosystem.conf"
[Unit]
ConditionUser=!@system
EOF
done

# 3. Prevent USB flash drive write stalls specifically without restricting NVMe SSD throughput
install -d -m 755 "${ROOTFS_DIR}/etc/udev/rules.d"
cat << 'EOF' > "${ROOTFS_DIR}/etc/udev/rules.d/99-usb-dirty-bytes.rules"
# Throttle writeback dirty buffer specifically on slow USB storage to avoid system freezes,
# while leaving fast NVMe / PCIe SSDs at full unthrottled kernel write cache speed.
ACTION=="add|change", SUBSYSTEM=="block", ENV{DEVTYPE}=="disk", ENV{ID_BUS}=="usb", ATTR{bdi/max_bytes}="41943040", ATTR{bdi/strict_limit}="1"
EOF

# Pre-build local packages so they can be installed during chroot setup (only if >= repo version)
for local_pkg in rpi-power-profiles rpi-suspend lmde-pi-default-settings lmde-pi-settings; do
	if [ -d "../../../packages/${local_pkg}/DEBIAN" ]; then
		if [ -f "../../../i18n/${local_pkg}/build-i18n.py" ]; then
			python3 "../../../i18n/${local_pkg}/build-i18n.py" >/dev/null 2>&1 || true
		fi
		find "../../../packages/${local_pkg}" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
		dpkg-deb --root-owner-group -b "../../../packages/${local_pkg}" "${ROOTFS_DIR}/tmp/${local_pkg}.deb" >/dev/null
	fi
done

on_chroot <<- \EOF
	export DEBIAN_FRONTEND=noninteractive

	# Install local packages only if not installed or local version >= installed version (never downgrade!)
	for local_pkg in rpi-power-profiles rpi-suspend lmde-pi-default-settings lmde-pi-settings; do
		if [ -f "/tmp/${local_pkg}.deb" ]; then
			LOCAL_VER="$(dpkg-deb -f "/tmp/${local_pkg}.deb" Version 2>/dev/null || true)"
			INST_VER="$(dpkg-query -W -f='${Version}' "${local_pkg}" 2>/dev/null || true)"
			if [ -z "$INST_VER" ] || dpkg --compare-versions "$LOCAL_VER" ge "$INST_VER" 2>/dev/null; then
				apt-get install -y --no-install-recommends "/tmp/${local_pkg}.deb" || dpkg -i "/tmp/${local_pkg}.deb" || true
			else
				echo "Skipping local ${local_pkg} (${LOCAL_VER}) — newer repo version (${INST_VER}) is already installed."
			fi
			rm -f "/tmp/${local_pkg}.deb"
		fi
	done
	# Ensure Xorg modesetting configuration for vc4 on Raspberry Pi
	install -d -m 755 /etc/X11/xorg.conf.d
	cat << 'XCONF' > /etc/X11/xorg.conf.d/99-vc4.conf
Section "OutputClass"
    Identifier "vc4"
    MatchDriver "vc4"
    Driver "modesetting"
    Option "PrimaryGPU" "true"
EndSection
XCONF

	# Ensure Cinnamon Wayland is an option in /usr/share/wayland-sessions
	if [ -f /usr/share/wayland-sessions/cinnamon-wayland.desktop ]; then
		sed -i 's|^Exec=.*|Exec=/usr/sbin/lightdm-wayland-session cinnamon-session-cinnamon --wayland|' /usr/share/wayland-sessions/cinnamon-wayland.desktop
	fi

	# Hide unwanted fallback sessions across upgrades; keep Cinnamon X11 and Cinnamon Wayland
	for f in \
		/usr/share/xsessions/lightdm-xsession.desktop \
		/usr/share/xsessions/openbox.desktop \
		/usr/share/wayland-sessions/labwc.desktop; do
		dpkg-divert --package lmde-arm64 --add --rename --divert "${f}.disabled" "$f" 2>/dev/null || true
		rm -f "${f}.disabled"
	done

	# Default web browser
	update-alternatives --set x-www-browser /usr/bin/firefox || true
	update-alternatives --set gnome-www-browser /usr/bin/firefox || true

	# Official LMDE Plymouth bootscreen (mint-logo from debian-system-adjustments)
	plymouth-set-default-theme mint-logo || true

	# Flathub integration (standard in LMDE) & GSettings schema compilation
	flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo || true
	glib-compile-schemas /usr/share/glib-2.0/schemas || true

	# Ensure swap file is removed (dynamic ZRAM is handled via systemd-zram-generator & lmde-pi-default-settings)
	rm -f /var/swap
	if [ -f /etc/rpi/swap.conf ]; then
		sed -i 's/^#*Mechanism=.*/Mechanism=zram/' /etc/rpi/swap.conf 2>/dev/null || true
	fi

	# Ensure /etc/environment does not contain overrides that could break desktop sessions
	sed -i '/^GDK_BACKEND=/d' /etc/environment 2>/dev/null || true
	sed -i '/^QT_QPA_PLATFORM=/d' /etc/environment 2>/dev/null || true
	sed -i '/^MOZ_X11_EGL=/d' /etc/environment 2>/dev/null || true
	sed -i '/^MOZ_ENABLE_WAYLAND=/d' /etc/environment 2>/dev/null || true
	sed -i '/^CLUTTER_BACKEND=/d' /etc/environment 2>/dev/null || true

	# PolicyKit rules for Linux Mint Update Manager & Software Manager on Debian Trixie
	# Scoped strictly to active local admin sessions and signed repo operations
	# (excludes install-file / untrusted .deb / repo tampering which must always prompt for auth)
	install -d -m 755 /etc/polkit-1/rules.d
	cat <<- 'POLKITCONF' > /etc/polkit-1/rules.d/60-aptkit.rules
	polkit.addRule(function(action, subject) {
	    var allowed = [
	        "org.aptkit.update-cache",
	        "org.aptkit.upgrade-packages",
	        "org.aptkit.install-or-remove-packages",
	        "org.aptkit.clean",
	        "org.freedesktop.packagekit.system-sources-refresh",
	        "org.freedesktop.packagekit.system-update",
	        "org.freedesktop.packagekit.package-install",
	        "org.freedesktop.packagekit.package-remove",
	        "org.freedesktop.packagekit.upgrade-system"
	    ];
	    if (allowed.indexOf(action.id) !== -1 &&
	        subject.active && subject.local &&
	        (subject.isInGroup("sudo") || subject.isInGroup("admin"))) {
	            return polkit.Result.YES;
	    }
	});
	POLKITCONF
	chmod 644 /etc/polkit-1/rules.d/60-aptkit.rules

	# Pre-generate common locales for instant language switching in First-Boot & MintLocale
	echo "locales locales/locales_to_be_generated multiselect de_DE.UTF-8 UTF-8, de_AT.UTF-8 UTF-8, de_CH.UTF-8 UTF-8, en_US.UTF-8 UTF-8, en_GB.UTF-8 UTF-8, fr_FR.UTF-8 UTF-8, fr_BE.UTF-8 UTF-8, fr_CH.UTF-8 UTF-8, es_ES.UTF-8 UTF-8, it_IT.UTF-8 UTF-8, nl_NL.UTF-8 UTF-8, nl_BE.UTF-8 UTF-8, pl_PL.UTF-8 UTF-8, pt_PT.UTF-8 UTF-8, pt_BR.UTF-8 UTF-8" | debconf-set-selections 2>/dev/null || true
	cat <<- 'LOCALECONF' > /etc/locale.gen
	de_DE.UTF-8 UTF-8
	de_AT.UTF-8 UTF-8
	de_CH.UTF-8 UTF-8
	en_US.UTF-8 UTF-8
	en_GB.UTF-8 UTF-8
	fr_FR.UTF-8 UTF-8
	fr_BE.UTF-8 UTF-8
	fr_CH.UTF-8 UTF-8
	es_ES.UTF-8 UTF-8
	it_IT.UTF-8 UTF-8
	nl_NL.UTF-8 UTF-8
	nl_BE.UTF-8 UTF-8
	pl_PL.UTF-8 UTF-8
	pt_PT.UTF-8 UTF-8
	pt_BR.UTF-8 UTF-8
	LOCALECONF
	locale-gen || true

	# Guard mintUpdate checkAPT.py against NoneType locale return on initial boot
	if [ -f /usr/lib/linuxmint/mintUpdate/checkAPT.py ]; then
		python3 -c '
path = "/usr/lib/linuxmint/mintUpdate/checkAPT.py"
with open(path, "r") as f:
    c = f.read()
target = """    def apply_l10n_descriptions(self):
        lang, encoding = locale.getlocale()
        if "_" in lang:
            lang = lang.split("_")[0]
        if lang in [None, "C", "en"]:
            return"""
replacement = """    def apply_l10n_descriptions(self):
        try:
            lang, encoding = locale.getlocale()
            if not lang:
                return
            if "_" in lang:
                lang = lang.split("_")[0]
            if lang in ["C", "en"]:
                return
        except Exception:
            return"""
if target in c:
    c = c.replace(target, replacement, 1)
    with open(path, "w") as f:
        f.write(c)
' 2>/dev/null || true
	fi

	# Initial valid date seed for mintupdate
	install -d -m 755 /etc/skel/.linuxmint/mintupdate
	echo '{"version": 1, "updates": {}, "checked": "1970.01.01", "notified": "1970.01.01"}' > /etc/skel/.linuxmint/mintupdate/updates.json

	# Remove legacy Pi 3 / Pi 4 boot firmware files (image targets Pi 5 / CM5 / Pi 500 only)
	rm -f /boot/firmware/bootcode.bin /boot/firmware/start* /boot/firmware/fixup* \
	      /boot/firmware/bcm2710-*.dtb /boot/firmware/bcm2711-*.dtb /boot/firmware/bcm2837-*.dtb

	# Enable Bluetooth controller automatically at boot / login screen
	if [ -f /etc/bluetooth/main.conf ]; then
		if grep -q "AutoEnable" /etc/bluetooth/main.conf 2>/dev/null; then
			sed -i "s/^#*AutoEnable.*/AutoEnable = true/" /etc/bluetooth/main.conf
		else
			sed -i "/^\[Policy\]/a AutoEnable = true" /etc/bluetooth/main.conf
		fi
	fi

	# Systemd first-boot preset protection (keeps SSH, ext4-only & on-demand services disabled on first boot)
	install -d -m 755 /etc/systemd/system-preset
	cat << 'EOF_PRESET' > /etc/systemd/system-preset/00-lmde.preset
enable rpi-eeprom-update.timer
enable dbus-broker.service
disable rpi-eeprom-update.service
disable ModemManager.service
disable ssh.service
disable ssh.socket
disable rpi-resize.service
disable systemd-firstboot.service
disable e2scrub_reap.service
disable e2scrub_all.timer
disable apt-listchanges.timer
disable blueman-mechanism.service
EOF_PRESET

	systemctl enable lightdm rpi-eeprom-update.timer fstrim.timer bluetooth.service debian-system-adjustments.service mintsystem.service earlyoom.service dbus-broker.service || true
	systemctl disable rpi-eeprom-update.service ssh.service ssh.socket ModemManager.service blueman-mechanism.service e2scrub_reap.service e2scrub_all.timer 2>/dev/null || true
	systemctl mask NetworkManager-wait-online.service systemd-networkd-wait-online.service rpi-resize.service systemd-firstboot.service 2>/dev/null || true
	systemctl set-default graphical.target
EOF
