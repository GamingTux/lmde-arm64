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
root=,black
window=black,lightgray
border=black,lightgray
shadow=,black
title=green,lightgray
button=black,green
actbutton=white,green
compactbutton=black,lightgray
listbox=black,lightgray
actlistbox=black,green
actsellistbox=white,green
textbox=black,lightgray
entry=black,white
disentry=gray,lightgray
label=black,lightgray
'

# Stop Plymouth for the interactive first-boot wizard and switch to TTY1
/usr/bin/plymouth hide-splash 2>/dev/null || true
/usr/bin/plymouth quit 2>/dev/null || true
chvt 1 2>/dev/null || true

# Scale TTY console font on FullHD / 4K / HiDPI displays so the wizard is crisp & readable
read -r _TTY_ROWS _TTY_COLS < <(stty size 2>/dev/null || echo "25 80")
if [ "${_TTY_COLS:-80}" -ge 260 ] && [ -f /usr/share/consolefonts/Lat15-TerminusBold32x16.psf.gz ]; then
    setfont /usr/share/consolefonts/Lat15-TerminusBold32x16.psf.gz 2>/dev/null || true
elif [ "${_TTY_COLS:-80}" -ge 150 ] && [ -f /usr/share/consolefonts/Lat15-TerminusBold24x12.psf.gz ]; then
    setfont /usr/share/consolefonts/Lat15-TerminusBold24x12.psf.gz 2>/dev/null || true
fi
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

whiptail --title "LMDE First-Boot Setup (1/5) - Keyboard Test" --nocancel \
    --inputbox "Keyboard layout applied. You can test typing here (e.g. Z, Y, @, ?, -, _):\n(Press Enter to continue)" 12 70 "" 3>&1 1>&2 2>&3 || true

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
if [ -n "$WIFI_CC" ] && [ "$WIFI_CC" != "00" ]; then
    iw reg set "$WIFI_CC" 2>/dev/null || true
fi

# Trigger /boot/firmware automount before persisting cfg80211.ieee80211_regdom
if ! mountpoint -q /boot/firmware; then
    ls /boot/firmware >/dev/null 2>&1 || mount /boot/firmware || true
fi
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

# Switch wizard UI to German from Step 3 onward when a de_* locale was chosen
WIZ_DE=0
case "${LOCALE_CHOICE:-}" in
    de_*) WIZ_DE=1 ;;
esac
_t() { if [ "$WIZ_DE" -eq 1 ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }

# --- 3. Hostname ---
CURRENT_HOST=$(hostname)
while true; do
    NEW_HOST=$(whiptail --title "$(_t 'LMDE Setup (3/5) - Hostname' 'LMDE-Einrichtung (3/5) - Rechnername')" \
        --inputbox "$(_t 'Enter a network name (hostname) for this Raspberry Pi:' 'Gib einen Netzwerknamen (Hostname) für diesen Raspberry Pi ein:')" 12 70 "${CURRENT_HOST:-lmde-pi5}" \
        3>&1 1>&2 2>&3) || NEW_HOST="${CURRENT_HOST:-lmde-pi5}"
    if echo "$NEW_HOST" | grep -Eq '^[a-zA-Z0-9][a-zA-Z0-9-]{0,61}[a-zA-Z0-9]$'; then
        raspi-config nonint do_hostname "$NEW_HOST" 2>/dev/null || hostnamectl set-hostname "$NEW_HOST" 2>/dev/null || true
        echo "$NEW_HOST" > /etc/hostname
        if grep -q '^127\.0\.1\.1[[:space:]]' /etc/hosts 2>/dev/null; then
            sed -i "s/^127\.0\.1\.1.*/127.0.1.1\t$NEW_HOST/" /etc/hosts 2>/dev/null || true
        else
            printf '127.0.1.1\t%s\n' "$NEW_HOST" >> /etc/hosts 2>/dev/null || true
        fi
        break
    else
        whiptail --title "$(_t 'Invalid Hostname' 'Ungültiger Rechnername')" \
            --msgbox "$(_t 'The hostname may only contain letters, numbers, and hyphens.' 'Der Rechnername darf nur Buchstaben, Zahlen und Bindestriche enthalten.')" 10 65
    fi
done

# --- 4. Wi-Fi Configuration ---
if whiptail --title "$(_t 'LMDE Setup (4/5) - Wi-Fi Setup' 'LMDE-Einrichtung (4/5) - WLAN-Verbindung')" \
    --yesno "$(_t 'Would you like to connect to a Wi-Fi network now?\n(Select No if using Ethernet or to configure Wi-Fi later on the desktop)' 'Möchtest du dich jetzt mit einem WLAN verbinden?\n(Wähle Nein bei LAN-Kabel oder für die spätere Einrichtung am Desktop)')" 12 72; then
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
NEW_USER="$FIRST_USER"

while true; do
    while true; do
        NEW_USER=$(whiptail --title "$(_t 'LMDE Setup (5/5) - Username' 'LMDE-Einrichtung (5/5) - Benutzername')" \
            --inputbox "$(_t 'Desired username (lowercase letters, numbers; starts with a letter):' 'Gewünschter Benutzername (Kleinbuchstaben, Zahlen; beginnt mit Buchstabe):')" 12 72 "$NEW_USER" \
            3>&1 1>&2 2>&3) || NEW_USER="$FIRST_USER"
        if ! echo "$NEW_USER" | grep -Eq '^[a-z][a-z0-9_-]{0,30}$' || [ "$NEW_USER" = "root" ]; then
            whiptail --title "$(_t 'Invalid Username' 'Ungültiger Benutzername')" \
                --msgbox "$(_t "Please use lowercase letters, numbers, '-' or '_' (minimum 1 character, not 'root')." "Bitte nur Kleinbuchstaben, Zahlen, '-' oder '_' verwenden (nicht 'root').")" 10 70
            continue
        fi
        if [ "$NEW_USER" != "$FIRST_USER" ] && { getent passwd "$NEW_USER" >/dev/null 2>&1 || getent group "$NEW_USER" >/dev/null 2>&1; }; then
            whiptail --title "$(_t 'Username Already Exists' 'Benutzername bereits vergeben')" \
                --msgbox "$(_t "The username or group '$NEW_USER' is already reserved by the system.\nPlease choose a different username." "Der Benutzername oder die Gruppe '$NEW_USER' ist bereits vergeben.\nBitte wähle einen anderen Namen.")" 10 70
            continue
        fi
        break
    done

    UPASS_MODE=$(whiptail --title "$(_t 'LMDE Setup (5/5) - Password Input' 'LMDE-Einrichtung (5/5) - Passwort-Eingabe')" \
        --menu "$(_t "How would you like to enter the password for '$NEW_USER'?" "Wie möchtest du das Passwort für '$NEW_USER' eingeben?")" 13 68 2 \
        "hidden"  "$(_t 'Mask with asterisks (*) (Default)' 'Mit Sternchen (*) verbergen (Standard)')" \
        "visible" "$(_t 'Show in plain text (prevents typos)' 'Im Klartext anzeigen (verhindert Tippfehler)')" \
        3>&1 1>&2 2>&3) || continue

    PASS_OK=0
    while true; do
        if [ "$UPASS_MODE" = "visible" ]; then
            PASS1=$(whiptail --title "$(_t 'LMDE Setup (5/5) - Password' 'LMDE-Einrichtung (5/5) - Passwort')" \
                --inputbox "$(_t "Enter new password for user '$NEW_USER' (Cancel = back to username):" "Neues Passwort für '$NEW_USER' eingeben (Abbrechen = zurück):")" 12 72 \
                3>&1 1>&2 2>&3) || break
        else
            PASS1=$(whiptail --title "$(_t 'LMDE Setup (5/5) - Password' 'LMDE-Einrichtung (5/5) - Passwort')" \
                --passwordbox "$(_t "Enter new password for user '$NEW_USER' (Cancel = back to username):" "Neues Passwort für '$NEW_USER' eingeben (Abbrechen = zurück):")" 12 72 \
                3>&1 1>&2 2>&3) || break
        fi
        if [ -z "$PASS1" ]; then
            whiptail --title "$(_t 'Error' 'Fehler')" --msgbox "$(_t 'The password cannot be empty.' 'Das Passwort darf nicht leer sein.')" 10 52
            continue
        fi
        if [ "$UPASS_MODE" = "visible" ]; then
            PASS2=$(whiptail --title "$(_t 'LMDE Setup (5/5) - Confirm Password' 'LMDE-Einrichtung (5/5) - Passwort bestätigen')" \
                --inputbox "$(_t 'Please re-enter the password to confirm:' 'Bitte das Passwort zur Bestätigung erneut eingeben:')" 12 72 \
                3>&1 1>&2 2>&3) || break
        else
            PASS2=$(whiptail --title "$(_t 'LMDE Setup (5/5) - Confirm Password' 'LMDE-Einrichtung (5/5) - Passwort bestätigen')" \
                --passwordbox "$(_t 'Please re-enter the password to confirm:' 'Bitte das Passwort zur Bestätigung erneut eingeben:')" 12 72 \
                3>&1 1>&2 2>&3) || break
        fi
        if [ "$PASS1" != "$PASS2" ]; then
            whiptail --title "$(_t 'Error' 'Fehler')" --msgbox "$(_t 'Passwords do not match. Please try again.' 'Die Passwörter stimmen nicht überein. Bitte erneut versuchen.')" 10 65
            continue
        fi
        PASS_OK=1
        break
    done
    [ "$PASS_OK" -eq 1 ] && break
done

if [ "$NEW_USER" != "$FIRST_USER" ] && getent passwd "$FIRST_USER" >/dev/null; then
    if usermod -l "$NEW_USER" -d "/home/$NEW_USER" -m "$FIRST_USER"; then
        groupmod -n "$NEW_USER" "$FIRST_USER" 2>/dev/null || true
        if [ -f /etc/sudoers.d/010_pi-nopasswd ]; then
            sed -i "s/^${FIRST_USER}\b/${NEW_USER}/" /etc/sudoers.d/010_pi-nopasswd 2>/dev/null || true
        fi
    else
        whiptail --title "$(_t 'Rename Failed' 'Umbenennen fehlgeschlagen')" \
            --msgbox "$(_t "Could not rename '$FIRST_USER' to '$NEW_USER'. Keeping '$FIRST_USER' with your new password." "Konnte '$FIRST_USER' nicht in '$NEW_USER' umbenennen. Behalte '$FIRST_USER' mit deinem neuen Passwort.")" 10 70
        NEW_USER="$FIRST_USER"
    fi
fi
chfn -f "$NEW_USER" "$NEW_USER" 2>/dev/null || true
printf '%s:%s\n' "$NEW_USER" "$PASS1" | chpasswd
for grp in sudo adm dialout cdrom audio users video plugdev input netdev render i2c gamemode; do
    usermod -aG "$grp" "$NEW_USER" 2>/dev/null || true
done

AUTOLOGIN="no"
if whiptail --title "$(_t 'LMDE Setup (5/5) - Automatic Login' 'LMDE-Einrichtung (5/5) - Automatische Anmeldung')" \
    --yesno "$(_t 'Automatically log into the Cinnamon desktop without entering your password on boot?\n\nNote: With Autologin enabled, apps using the keyring (e.g. Chromium) may still ask once for your keyring password.' 'Beim Start automatisch ohne Passwort in den Cinnamon-Desktop einloggen?\n\nHinweis: Bei Autologin können Apps mit Schlüsselbund (z. B. Chromium) einmalig nach dem Schlüsselbund-Passwort fragen.')" 13 74; then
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

if whiptail --title "$(_t 'LMDE Setup Complete' 'LMDE-Einrichtung abgeschlossen')" \
    --yesno "$(_t 'Setup is complete!\n\nRestart now so all locale, hostname, and timezone settings take clean effect across the entire system? (Recommended)\n\n(Select No to proceed directly to the Cinnamon desktop)' 'Die Einrichtung ist abgeschlossen!\n\nJetzt neu starten, damit Sprache, Rechnername und Zeitzone überall sauber aktiv werden? (Empfohlen)\n\n(Wähle Nein, um direkt zum Cinnamon-Desktop zu wechseln)')" 14 72; then
    whiptail --title "$(_t 'Rebooting' 'Neustart')" --infobox "$(_t 'Rebooting system, please wait...' 'System wird neu gestartet, bitte warten...')" 8 48
    sleep 1
    # Async reboot + sleep barrier keeps lmde-firstboot.service active until SIGTERM so LightDM never starts mid-reboot
    systemctl --no-block reboot
    sleep 60
else
    exit 0
fi
EOF
chmod 755 "${ROOTFS_DIR}/usr/local/sbin/lmde-firstboot.sh"

# Non-blocking one-shot background APT cache warmer (runs after LightDM starts, 0s boot delay)
cat << 'EOF_WARM' > "${ROOTFS_DIR}/usr/local/sbin/lmde-firstboot-apt-warm.sh"
#!/bin/bash
set -u

# Already populated? Clean up immediately.
if ls /var/lib/apt/lists/*_Packages* >/dev/null 2>&1; then
    systemctl disable lmde-firstboot-apt-warm.service 2>/dev/null || true
    rm -f /etc/systemd/system/lmde-firstboot-apt-warm.service /usr/local/sbin/lmde-firstboot-apt-warm.sh
    exit 0
fi

# Wait up to 45s for internet connectivity without ever failing the unit if offline
ONLINE=0
for _ in $(seq 1 15); do
    if curl -fsI --max-time 3 https://gamingtux.github.io/lmde-arm64/dists/gigi/InRelease >/dev/null 2>&1; then
        ONLINE=1
        break
    fi
    sleep 3
done
[ "$ONLINE" -eq 1 ] || exit 0

# Avoid colliding with mintupdate or manual apt runs
for _ in $(seq 1 10); do
    if ! fuser /var/lib/apt/lists/lock >/dev/null 2>&1; then
        break
    fi
    sleep 3
done

if DEBIAN_FRONTEND=noninteractive apt-get update -qq >/dev/null 2>&1; then
    timeout 60 flatpak update --appstream -y >/dev/null 2>&1 || true
    timeout 90 python3 -c 'from mintcommon.installer import installer, cache; inst = installer.Installer(); cache.PkgCache(None, have_flatpak=inst.have_flatpak).force_new_cache()' >/dev/null 2>&1 || true
    chmod 644 /var/cache/mintinstall/pkginfo.json 2>/dev/null || true
    systemctl disable lmde-firstboot-apt-warm.service 2>/dev/null || true
    rm -f /etc/systemd/system/lmde-firstboot-apt-warm.service /usr/local/sbin/lmde-firstboot-apt-warm.sh
fi
exit 0
EOF_WARM
chmod 755 "${ROOTFS_DIR}/usr/local/sbin/lmde-firstboot-apt-warm.sh"

cat << 'EOF_WARM_SVC' > "${ROOTFS_DIR}/etc/systemd/system/lmde-firstboot-apt-warm.service"
[Unit]
Description=LMDE ARM64 One-Shot Background APT Cache Warm-Up
After=NetworkManager.service lightdm.service
ConditionPathExists=/usr/local/sbin/lmde-firstboot-apt-warm.sh

[Service]
Type=oneshot
Nice=19
IOSchedulingClass=idle
ExecStart=/usr/local/sbin/lmde-firstboot-apt-warm.sh

[Install]
WantedBy=multi-user.target
EOF_WARM_SVC

cat << 'EOF_PLY' > "${ROOTFS_DIR}/etc/systemd/system/lmde-firstboot-plymouth-stop.service"
[Unit]
Description=Stop Plymouth before LMDE First-Boot Wizard
After=plymouth-start.service
Before=lmde-firstboot.service plymouth-quit-wait.service
ConditionPathExists=/usr/local/sbin/lmde-firstboot.sh

[Service]
Type=oneshot
TimeoutStartSec=15
ExecStart=/bin/sh -c 'timeout 5 /usr/bin/plymouth hide-splash 2>/dev/null || true; timeout 5 /usr/bin/plymouth quit --wait 2>/dev/null || true; if /usr/bin/plymouth --ping 2>/dev/null; then pkill -TERM plymouthd 2>/dev/null || true; sleep 0.5; fi'
RemainAfterExit=yes
EOF_PLY

cat << 'EOF' > "${ROOTFS_DIR}/etc/systemd/system/lmde-firstboot.service"
[Unit]
Description=LMDE ARM64 Interactive TTY First-Boot Configuration Wizard
After=systemd-user-sessions.service NetworkManager.service btrfs-root-resize.service plymouth-start.service lmde-firstboot-plymouth-stop.service
Wants=lmde-firstboot-plymouth-stop.service
Before=lightdm.service display-manager.service getty@tty1.service getty@tty2.service getty@tty3.service getty@tty4.service getty@tty5.service getty@tty6.service plymouth-quit-wait.service
Conflicts=getty@tty1.service getty@tty2.service getty@tty3.service getty@tty4.service getty@tty5.service getty@tty6.service
ConditionPathExists=/usr/local/sbin/lmde-firstboot.sh

[Service]
Type=oneshot
TimeoutStartSec=0
ExecStartPre=-/usr/bin/plymouth hide-splash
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
	if ! dpkg-query -W -f='${Architecture}\n' 2>/dev/null | grep -qx armhf; then
		dpkg --remove-architecture armhf 2>/dev/null || true
	fi
	chown root:systemd-journal /var/log/journal 2>/dev/null || true
	systemctl enable lmde-firstboot.service lmde-firstboot-apt-warm.service
EOF
