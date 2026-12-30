#!/bin/bash -e

install -d -m 755 "${ROOTFS_DIR}/usr/share/keyrings" "${ROOTFS_DIR}/etc/apt/trusted.gpg.d"
install -m 644 files/lmde-arm64.gpg "${ROOTFS_DIR}/usr/share/keyrings/lmde-arm64.gpg"
install -m 644 files/linuxmint-keyring.gpg "${ROOTFS_DIR}/usr/share/keyrings/linuxmint-keyring.gpg"
install -m 644 files/linuxmint-keyring.gpg "${ROOTFS_DIR}/etc/apt/trusted.gpg.d/linuxmint-keyring.gpg"

install -m 644 files/lmde.sources "${ROOTFS_DIR}/etc/apt/sources.list.d/lmde.sources"
install -m 644 files/official-package-repositories.list "${ROOTFS_DIR}/etc/apt/sources.list.d/official-package-repositories.list"
rm -f "${ROOTFS_DIR}/etc/apt/sources.list.d/debian.sources"
install -m 644 files/lmde-pi5.pref "${ROOTFS_DIR}/etc/apt/preferences.d/lmde-pi5.pref"

on_chroot <<- \EOF
	export DEBIAN_FRONTEND=noninteractive
	apt-get update
	apt-get install -y linuxmint-keyring || true
	apt-get dist-upgrade -y --allow-downgrades
EOF
