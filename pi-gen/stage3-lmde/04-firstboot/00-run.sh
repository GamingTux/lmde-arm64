#!/bin/bash -e

install -d -m 755 "${ROOTFS_DIR}/usr/local/sbin" "${ROOTFS_DIR}/etc/systemd/system"
# Persistent systemd journal directory (config is provided by lmde-pi-default-settings)
rm -f "${ROOTFS_DIR}/etc/systemd/journald.conf.d/00-persistent.conf"
install -d -m 2755 "${ROOTFS_DIR}/var/log/journal"

cat << 'EOF' > "${ROOTFS_DIR}/usr/local/sbin/lmde-firstboot.sh"
#!/bin/bash
set -u

# Prevent Ctrl+C / Ctrl+\ / Ctrl+Z from aborting the wizard and dropping into LightDM with default credentials
trap '' INT QUIT TSTP

export TERM=linux
export LANG=C.UTF-8
export LC_ALL=C.UTF-8
export NEWT_COLORS='
root=,blue
window=,lightgray
border=black,lightgray
shadow=,black
title=blue,lightgray
button=white,blue
actbutton=white,red
listbox=black,lightgray
actlistbox=white,blue
textbox=black,lightgray
entry=black,white
'

# Stop Plymouth for the interactive first-boot wizard and switch to TTY1
/usr/bin/plymouth deactivate 2>/dev/null || true
/usr/bin/plymouth quit 2>/dev/null || true
chvt 1 2>/dev/null || true
clear

# --- 1. Keyboard Layout ---
KB_LAYOUT=$(whiptail --title "LMDE First-Boot Setup (1/5) - Keyboard Layout" \
    --menu "Please select your keyboard layout:" 22 70 15 \
    "us"            "English (US QWERTY)" \
    "gb"            "English (UK QWERTY)" \
    "de"            "German (Standard QWERTZ)" \
    "de-nodeadkeys" "German (No dead keys)" \
    "ch"            "German (Switzerland)" \
    "ch-fr"         "French (Switzerland)" \
    "at"            "German (Austria)" \
    "fr"            "French (AZERTY)" \
    "be"            "Belgian (AZERTY)" \
    "es"            "Spanish" \
    "it"            "Italian" \
    "nl"            "Dutch" \
    "pl"            "Polish" \
    "pt"            "Portuguese (Portugal)" \
    "br"            "Portuguese (Brazil ABNT2)" \
    3>&1 1>&2 2>&3) || KB_LAYOUT="us"

case "$KB_LAYOUT" in
    de-nodeadkeys) XKB_LAYOUT="de"; XKB_VARIANT="nodeadkeys" ;;
    ch-fr)         XKB_LAYOUT="ch"; XKB_VARIANT="fr" ;;
    *)             XKB_LAYOUT="$KB_LAYOUT"; XKB_VARIANT="" ;;
esac

# 1. Configure system-wide /etc/default/keyboard
grep -q "^XKBLAYOUT=" /etc/default/keyboard && sed -i "s/^XKBLAYOUT=.*/XKBLAYOUT=\"$XKB_LAYOUT\"/" /etc/default/keyboard || echo "XKBLAYOUT=\"$XKB_LAYOUT\"">> /etc/default/keyboard
grep -q "^XKBVARIANT=" /etc/default/keyboard && sed -i "s/^XKBVARIANT=.*/XKBVARIANT=\"$XKB_VARIANT\"/" /etc/default/keyboard || echo "XKBVARIANT=\"$XKB_VARIANT\"">> /etc/default/keyboard
grep -q "^XKBMODEL=" /etc/default/keyboard || echo 'XKBMODEL="pc105"' >> /etc/default/keyboard

# 2. Apply immediately on TTY so Wi-Fi & user password prompts use the selected layout
if [ -n "$XKB_VARIANT" ]; then
    ckbcomp "$XKB_LAYOUT" "$XKB_VARIANT" 2>/dev/null | loadkeys 2>/dev/null || true
else
    ckbcomp "$XKB_LAYOUT" 2>/dev/null | loadkeys 2>/dev/null || true
fi
setupcon -k --force 2>/dev/null || true
setupcon --save-only 2>/dev/null || true
udevadm trigger --subsystem-match=input --action=change 2>/dev/null || true

# 3. Update Wayland login greeter (labwc-greeter) keyboard layout
if [ -f /etc/xdg/labwc-greeter/environment ]; then
    sed -i "s/^XKB_DEFAULT_LAYOUT=.*/XKB_DEFAULT_LAYOUT=${XKB_LAYOUT}/" /etc/xdg/labwc-greeter/environment 2>/dev/null || true
    sed -i "s/^XKB_DEFAULT_VARIANT=.*/XKB_DEFAULT_VARIANT=${XKB_VARIANT}/" /etc/xdg/labwc-greeter/environment 2>/dev/null || true
fi

# 4. Sync systemd-localed & Cinnamon Wayland / GNOME GSettings input-sources defaults
if [ -n "$XKB_VARIANT" ]; then
    localectl set-x11-keymap "$XKB_LAYOUT" pc105 "$XKB_VARIANT" 2>/dev/null || true
    INPUT_SRC="[('xkb', '${XKB_LAYOUT}+${XKB_VARIANT}')]"
else
    localectl set-x11-keymap "$XKB_LAYOUT" pc105 "" 2>/dev/null || true
    INPUT_SRC="[('xkb', '${XKB_LAYOUT}')]"
fi

mkdir -p /usr/share/glib-2.0/schemas
cat << SKBD > /usr/share/glib-2.0/schemas/zz-lmde-keyboard.gschema.override
[org.cinnamon.desktop.input-sources]
sources=$INPUT_SRC

[org.gnome.desktop.input-sources]
sources=$INPUT_SRC
SKBD
glib-compile-schemas /usr/share/glib-2.0/schemas 2>/dev/null || true

whiptail --title "LMDE First-Boot Setup (1/5) - Keyboard Test" \
    --inputbox "Keyboard layout applied. You can test typing here (e.g. Z, Y, @, ?, -, _):\n(Select 'OK' or press Enter to continue)" 12 70 "" 3>&1 1>&2 2>&3 || true

# --- 2. System Language, Timezone & Wi-Fi Region ---
LOCALE_CHOICE=$(whiptail --title "LMDE First-Boot Setup (2/5) - System Language" \
    --menu "Please select your system language:" 22 70 15 \
    "en_US.UTF-8" "English (United States)" \
    "en_GB.UTF-8" "English (United Kingdom)" \
    "de_DE.UTF-8" "German (Germany)" \
    "de_AT.UTF-8" "German (Austria)" \
    "de_CH.UTF-8" "German (Switzerland)" \
    "fr_FR.UTF-8" "French (France)" \
    "fr_BE.UTF-8" "French (Belgium)" \
    "fr_CH.UTF-8" "French (Switzerland)" \
    "es_ES.UTF-8" "Spanish (Spain)" \
    "it_IT.UTF-8" "Italian (Italy)" \
    "nl_NL.UTF-8" "Dutch (Netherlands)" \
    "nl_BE.UTF-8" "Dutch (Belgium)" \
    "pl_PL.UTF-8" "Polish (Poland)" \
    "pt_PT.UTF-8" "Portuguese (Portugal)" \
    "pt_BR.UTF-8" "Portuguese (Brazil)" \
    3>&1 1>&2 2>&3) || LOCALE_CHOICE="en_US.UTF-8"

case "$LOCALE_CHOICE" in
    en_GB.UTF-8) DEFAULT_TZ="Europe/London";     DEFAULT_CC="GB" ;;
    de_DE.UTF-8) DEFAULT_TZ="Europe/Berlin";     DEFAULT_CC="DE" ;;
    de_AT.UTF-8) DEFAULT_TZ="Europe/Vienna";     DEFAULT_CC="AT" ;;
    de_CH.UTF-8) DEFAULT_TZ="Europe/Zurich";     DEFAULT_CC="CH" ;;
    fr_FR.UTF-8) DEFAULT_TZ="Europe/Paris";      DEFAULT_CC="FR" ;;
    fr_BE.UTF-8) DEFAULT_TZ="Europe/Brussels";   DEFAULT_CC="BE" ;;
    fr_CH.UTF-8) DEFAULT_TZ="Europe/Zurich";     DEFAULT_CC="CH" ;;
    es_ES.UTF-8) DEFAULT_TZ="Europe/Madrid";     DEFAULT_CC="ES" ;;
    it_IT.UTF-8) DEFAULT_TZ="Europe/Rome";       DEFAULT_CC="IT" ;;
    nl_NL.UTF-8) DEFAULT_TZ="Europe/Amsterdam";  DEFAULT_CC="NL" ;;
    nl_BE.UTF-8) DEFAULT_TZ="Europe/Brussels";   DEFAULT_CC="BE" ;;
    pl_PL.UTF-8) DEFAULT_TZ="Europe/Warsaw";     DEFAULT_CC="PL" ;;
    pt_PT.UTF-8) DEFAULT_TZ="Europe/Lisbon";     DEFAULT_CC="PT" ;;
    pt_BR.UTF-8) DEFAULT_TZ="America/Sao_Paulo"; DEFAULT_CC="BR" ;;
    *)           DEFAULT_TZ="America/New_York";  DEFAULT_CC="US" ;;
esac

REGION_CHOICE=$(whiptail --title "LMDE First-Boot Setup (2/5) - Timezone & Wi-Fi Region" \
    --menu "Select your timezone and Wi-Fi regulatory region (press Enter to keep default):" 22 74 14 \
    "default"                 "Recommended: ${DEFAULT_TZ} (Wi-Fi: ${DEFAULT_CC})" \
    "Europe/Berlin|DE"        "Germany - Europe/Berlin (DE)" \
    "Europe/Vienna|AT"        "Austria - Europe/Vienna (AT)" \
    "Europe/Zurich|CH"        "Switzerland - Europe/Zurich (CH)" \
    "Europe/London|GB"        "United Kingdom - Europe/London (GB)" \
    "Europe/Paris|FR"         "France - Europe/Paris (FR)" \
    "Europe/Brussels|BE"      "Belgium - Europe/Brussels (BE)" \
    "Europe/Amsterdam|NL"     "Netherlands - Europe/Amsterdam (NL)" \
    "Europe/Madrid|ES"        "Spain - Europe/Madrid (ES)" \
    "Europe/Rome|IT"          "Italy - Europe/Rome (IT)" \
    "Europe/Warsaw|PL"        "Poland - Europe/Warsaw (PL)" \
    "Europe/Lisbon|PT"        "Portugal - Europe/Lisbon (PT)" \
    "America/New_York|US"     "US Eastern - America/New_York (US)" \
    "America/Chicago|US"      "US Central - America/Chicago (US)" \
    "America/Denver|US"       "US Mountain - America/Denver (US)" \
    "America/Los_Angeles|US"  "US Pacific - America/Los_Angeles (US)" \
    "America/Toronto|CA"      "Canada Eastern - America/Toronto (CA)" \
    "America/Sao_Paulo|BR"    "Brazil - America/Sao_Paulo (BR)" \
    "Australia/Sydney|AU"     "Australia - Australia/Sydney (AU)" \
    "Asia/Tokyo|JP"           "Japan - Asia/Tokyo (JP)" \
    "UTC|00"                  "UTC - World / Generic (00)" \
    3>&1 1>&2 2>&3) || REGION_CHOICE="default"

if [ "$REGION_CHOICE" = "default" ] || [ -z "$REGION_CHOICE" ]; then
    TZ_CHOICE="$DEFAULT_TZ"
    WIFI_CC="$DEFAULT_CC"
else
    TZ_CHOICE="${REGION_CHOICE%%|*}"
    WIFI_CC="${REGION_CHOICE##*|}"
fi

if [ -n "$LOCALE_CHOICE" ]; then
    LANG_BASE="${LOCALE_CHOICE%%.*}"
    LANG_SHORT="${LANG_BASE%%_*}"
    LANGUAGE_VAL="${LANG_BASE}:${LANG_SHORT}"
    grep -q "^${LOCALE_CHOICE} UTF-8" /etc/locale.gen 2>/dev/null || echo "${LOCALE_CHOICE} UTF-8" >> /etc/locale.gen
    if ! locale -a 2>/dev/null | grep -qi "^${LANG_BASE}\.utf-*8$"; then
        whiptail --title "Language Setup" --infobox "Generating locale ${LOCALE_CHOICE}, please wait..." 8 55
        locale-gen >/dev/null 2>&1 || true
    fi
    update-locale --reset LANG="$LOCALE_CHOICE" LANGUAGE="$LANGUAGE_VAL" 2>/dev/null || true
    printf 'LANG=%s\nLANGUAGE=%s\n' "$LOCALE_CHOICE" "$LANGUAGE_VAL" > /etc/locale.conf
    localectl set-locale "LANG=$LOCALE_CHOICE" "LANGUAGE=$LANGUAGE_VAL" 2>/dev/null || true
    systemctl set-environment LANG="$LOCALE_CHOICE" LANGUAGE="$LANGUAGE_VAL" 2>/dev/null || true
fi
raspi-config nonint do_change_timezone "$TZ_CHOICE" 2>/dev/null || timedatectl set-timezone "$TZ_CHOICE" 2>/dev/null || true
raspi-config nonint do_wifi_country "$WIFI_CC" 2>/dev/null || true

# Persist cfg80211.ieee80211_regdom in master /boot/firmware/cmdline.txt AND lmde-pi5 slot
# so future kernel/initramfs updates (which mirror master -> slot) never wipe the Wi-Fi country code!
for cmdf in /boot/firmware/cmdline.txt /boot/firmware/lmde-pi5/cmdline.txt; do
    if [ -f "$cmdf" ]; then
        python3 - "$cmdf" "$WIFI_CC" << 'PYREG' 2>/dev/null || true
import os, sys
path, cc = sys.argv[1], sys.argv[2]
tokens = [t for t in open(path, "r", encoding="utf-8").read().split() if not t.startswith("cfg80211.ieee80211_regdom=")]
if cc and cc != "00":
    tokens.append(f"cfg80211.ieee80211_regdom={cc}")
tmp = path + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    f.write(" ".join(tokens) + "\n")
    f.flush()
    os.fsync(f.fileno())
os.replace(tmp, path)
PYREG
    fi
done
sync -f /boot/firmware 2>/dev/null || sync
rfkill unblock wifi 2>/dev/null || true
nmcli radio wifi on 2>/dev/null || true

# --- 3. Hostname ---
CURRENT_HOST=$(hostname)
while true; do
    NEW_HOST=$(whiptail --title "LMDE First-Boot Setup (3/5) - Hostname" \
        --inputbox "Enter a network name (hostname) for this Raspberry Pi:" 12 70 "${CURRENT_HOST:-lmde-pi5}" \
        3>&1 1>&2 2>&3) || NEW_HOST="${CURRENT_HOST:-lmde-pi5}"
    if echo "$NEW_HOST" | grep -Eq '^[a-zA-Z0-9][a-zA-Z0-9-]{0,61}[a-zA-Z0-9]$'; then
        raspi-config nonint do_hostname "$NEW_HOST" 2>/dev/null || hostnamectl set-hostname "$NEW_HOST" 2>/dev/null || true
        echo "$NEW_HOST" > /etc/hostname
        sed -i "s/127\.0\.1\.1.*/127.0.1.1\t$NEW_HOST/" /etc/hosts 2>/dev/null || true
        break
    else
        whiptail --title "Invalid Hostname" --msgbox "The hostname may only contain letters, numbers, and hyphens." 10 65
    fi
done

# --- 4. Wi-Fi Configuration ---
if whiptail --title "LMDE First-Boot Setup (4/5) - Wi-Fi Setup" \
    --yesno "Would you like to connect to a Wi-Fi network now?\n(Select 'No' if using Ethernet or if you wish to configure Wi-Fi later in the desktop)" 12 70; then
    rfkill unblock wifi 2>/dev/null || true
    nmcli radio wifi on 2>/dev/null || true
    sleep 2
    while true; do
        whiptail --title "Wi-Fi Scan" --infobox "Scanning for Wi-Fi networks..." 8 50
        mapfile -t WIFI_LIST < <(nmcli --terse --fields SSID,SIGNAL,SECURITY device wifi list --rescan yes 2>/dev/null | python3 -c '
import re, sys
seen = set()
for raw in sys.stdin:
    line = raw.rstrip("\r\n")
    if not line:
        continue
    parts = re.split(r"(?<!\\):", line)
    if len(parts) < 2:
        continue
    ssid = parts[0].replace("\\:", ":").replace("\\\\", "\\")
    if not ssid or ssid in seen:
        continue
    seen.add(ssid)
    sig = parts[1].replace("\\:", ":") if len(parts) > 1 else "?"
    sec = parts[2].replace("\\:", ":") if len(parts) > 2 else ""
    sec_label = sec if sec else "Open"
    print(ssid)
    print(f"{sig}% ({sec_label})")
')
        if [ "${#WIFI_LIST[@]}" -eq 0 ]; then
            if ! whiptail --title "No Networks Found" --yesno "No Wi-Fi networks were detected. Scan again?" 10 60; then
                break
            fi
            continue
        fi
        SSID=$(whiptail --title "LMDE First-Boot Setup (4/5) - Select Wi-Fi" \
            --menu "Choose your Wi-Fi network (Cancel to skip):" 20 75 10 -- \
            "${WIFI_LIST[@]}" \
            3>&1 1>&2 2>&3) || break

        PASS_MODE=$(whiptail --title "LMDE First-Boot Setup (4/5) - Password Input" \
            --menu "How would you like to enter the Wi-Fi password for '$SSID'?" 13 65 2 \
            "visible" "Show in plain text (Recommended to prevent typos)" \
            "hidden"  "Mask with asterisks (*)" \
            3>&1 1>&2 2>&3) || PASS_MODE="visible"

        if [ "$PASS_MODE" = "visible" ]; then
            WIFI_PASS=$(whiptail --title "Wi-Fi Password for '$SSID'" \
                --inputbox "Enter password for '$SSID' (leave empty for open networks):" 12 70 \
                3>&1 1>&2 2>&3) || continue
        else
            WIFI_PASS=$(whiptail --title "Wi-Fi Password for '$SSID'" \
                --passwordbox "Enter password for '$SSID' (leave empty for open networks):" 12 70 \
                3>&1 1>&2 2>&3) || continue
        fi

        whiptail --title "Wi-Fi" --infobox "Connecting to '$SSID'..." 8 55
        if [ -n "$WIFI_PASS" ]; then
            CONNECT_OUT=$(nmcli device wifi connect "$SSID" password "$WIFI_PASS" 2>&1)
            RES=$?
        else
            CONNECT_OUT=$(nmcli device wifi connect "$SSID" 2>&1)
            RES=$?
        fi

        if [ $RES -eq 0 ]; then
            whiptail --title "Wi-Fi Connected" --msgbox "Successfully connected to '$SSID'!" 10 60
            break
        else
            whiptail --title "Connection Failed" --yesno "Failed to connect:\n\n$CONNECT_OUT\n\nTry again?" 15 70 || break
        fi
    done
fi

# --- 5. User Account, Password & Automatic Login ---
FIRST_USER=$(getent passwd 1000 | cut -d: -f1)
FIRST_USER=${FIRST_USER:-pi}

while true; do
    NEW_USER=$(whiptail --title "LMDE First-Boot Setup (5/5) - Username" \
        --inputbox "Desired username (lowercase letters, numbers; starts with a letter):" 12 70 "$FIRST_USER" \
        3>&1 1>&2 2>&3) || NEW_USER="$FIRST_USER"
    if ! echo "$NEW_USER" | grep -Eq '^[a-z][a-z0-9_-]{0,30}$' || [ "$NEW_USER" = "root" ]; then
        whiptail --title "Invalid Username" --msgbox "Please use lowercase letters, numbers, '-' or '_' (minimum 1 character, not 'root')." 10 70
        continue
    fi
    if [ "$NEW_USER" != "$FIRST_USER" ] && { getent passwd "$NEW_USER" >/dev/null 2>&1 || getent group "$NEW_USER" >/dev/null 2>&1; }; then
        whiptail --title "Username Already Exists" --msgbox "The username or group '$NEW_USER' is already reserved by the system.\nPlease choose a different username." 10 70
        continue
    fi
    break
done

while true; do
    PASS1=$(whiptail --title "LMDE First-Boot Setup (5/5) - Password" \
        --passwordbox "Enter new password for user '$NEW_USER':" 12 70 \
        3>&1 1>&2 2>&3) || continue
    if [ -z "$PASS1" ]; then
        whiptail --title "Error" --msgbox "The password cannot be empty." 10 50
        continue
    fi
    PASS2=$(whiptail --title "LMDE First-Boot Setup (5/5) - Confirm Password" \
        --passwordbox "Please re-enter the password to confirm:" 12 70 \
        3>&1 1>&2 2>&3) || continue
    if [ "$PASS1" != "$PASS2" ]; then
        whiptail --title "Error" --msgbox "Passwords do not match. Please try again." 10 65
        continue
    fi
    break
done

if [ "$NEW_USER" != "$FIRST_USER" ] && getent passwd "$FIRST_USER" >/dev/null; then
    if usermod -l "$NEW_USER" -d "/home/$NEW_USER" -m "$FIRST_USER"; then
        groupmod -n "$NEW_USER" "$FIRST_USER" 2>/dev/null || true
        if [ -f /etc/sudoers.d/010_pi-nopasswd ]; then
            sed -i "s/^${FIRST_USER}\b/${NEW_USER}/" /etc/sudoers.d/010_pi-nopasswd 2>/dev/null || true
        fi
    else
        whiptail --title "Rename Failed" --msgbox "Could not rename '$FIRST_USER' to '$NEW_USER'. Keeping '$FIRST_USER' with your new password." 10 70
        NEW_USER="$FIRST_USER"
    fi
fi
printf '%s:%s\n' "$NEW_USER" "$PASS1" | chpasswd
for grp in sudo adm dialout cdrom audio users video plugdev input netdev render i2c gamemode; do
    usermod -aG "$grp" "$NEW_USER" 2>/dev/null || true
done

AUTOLOGIN="no"
if whiptail --title "LMDE First-Boot Setup (5/5) - Automatic Login" \
    --yesno "Would you like to automatically log into the Cinnamon desktop without entering your password on boot?\n\n(Select 'No' to require your password on the login screen)" 12 70; then
    AUTOLOGIN="yes"
    groupadd -f autologin 2>/dev/null || true
    usermod -aG autologin "$NEW_USER" 2>/dev/null || true
fi

# Initial updates.json seed for mintupdate in user home
USER_HOME=$(getent passwd "$NEW_USER" | cut -d: -f6)
if [ -n "$USER_HOME" ] && [ -d "$USER_HOME" ]; then
    mkdir -p "$USER_HOME/.linuxmint/mintupdate"
    if [ ! -f "$USER_HOME/.linuxmint/mintupdate/updates.json" ]; then
        echo '{"version": 1, "updates": {}, "checked": "1970.01.01", "notified": "1970.01.01"}' > "$USER_HOME/.linuxmint/mintupdate/updates.json"
    fi
    chown -R "${NEW_USER}:${NEW_USER}" "$USER_HOME/.linuxmint" 2>/dev/null || true
fi

# Standard LMDE LightDM configuration (slick-greeter -> cinnamon X11, wayland optional)
mkdir -p /etc/lightdm/lightdm.conf.d
rm -f /etc/lightdm/lightdm.conf.d/90-lmde-wayland.conf
if [ "$AUTOLOGIN" = "yes" ]; then
    cat << LCONF > /etc/lightdm/lightdm.conf.d/90-slick-greeter.conf
[SeatDefaults]
user-session=cinnamon

[Seat:*]
greeter-session=slick-greeter
user-session=cinnamon
autologin-session=cinnamon
greeter-hide-users=false
autologin-user=${NEW_USER}
autologin-user-timeout=0
LCONF
else
    cat << LCONF > /etc/lightdm/lightdm.conf.d/90-slick-greeter.conf
[SeatDefaults]
user-session=cinnamon

[Seat:*]
greeter-session=slick-greeter
user-session=cinnamon
greeter-hide-users=false
LCONF
fi

# Disable first-boot service and remove wizard script so it only runs once
systemctl disable lmde-firstboot.service 2>/dev/null || true
rm -f /usr/local/sbin/lmde-firstboot.sh
sync

if whiptail --title "LMDE Setup Complete" \
    --yesno "Setup is complete!\n\nWould you like to restart now so all locale, hostname, and timezone settings take clean effect across the entire system?\n\n(Select 'No' to proceed directly to the Cinnamon desktop)" 14 70; then
    whiptail --title "Rebooting" --infobox "Rebooting system, please wait..." 8 45
    sleep 1
    # Async reboot + sleep barrier keeps lmde-firstboot.service active until SIGTERM so LightDM never starts mid-reboot
    systemctl --no-block reboot
    sleep 60
else
    exit 0
fi
EOF
chmod 755 "${ROOTFS_DIR}/usr/local/sbin/lmde-firstboot.sh"

cat << 'EOF' > "${ROOTFS_DIR}/etc/systemd/system/lmde-firstboot.service"
[Unit]
Description=LMDE ARM64 Interactive TTY First-Boot Configuration Wizard
After=systemd-user-sessions.service NetworkManager.service btrfs-root-resize.service
Before=lightdm.service display-manager.service getty@tty1.service getty@tty2.service getty@tty3.service getty@tty4.service getty@tty5.service getty@tty6.service plymouth-quit-wait.service
Conflicts=getty@tty1.service getty@tty2.service getty@tty3.service getty@tty4.service getty@tty5.service getty@tty6.service
ConditionPathExists=/usr/local/sbin/lmde-firstboot.sh

[Service]
Type=oneshot
TimeoutStartSec=0
ExecStartPre=-/usr/bin/plymouth deactivate
ExecStartPre=-/usr/bin/plymouth quit
ExecStartPre=-/bin/chvt 1
ExecStart=/usr/local/sbin/lmde-firstboot.sh
StandardInput=tty
StandardOutput=tty
StandardError=tty
TTYPath=/dev/tty1
TTYReset=yes
TTYVHangup=yes
TTYVTDisallocate=yes
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

on_chroot <<- \EOF
	apt-get purge -y cloud-init rpi-cloud-init-mods rpi-usb-gadget rpi-update libpam-chksshpwd userconf-pi 2>/dev/null || true
	apt-get autoremove -y --purge 2>/dev/null || true
	chown root:systemd-journal /var/log/journal 2>/dev/null || true
	systemctl enable lmde-firstboot.service
EOF
