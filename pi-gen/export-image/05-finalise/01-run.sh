#!/bin/bash -e

IMG_FILE="${STAGE_WORK_DIR}/${IMG_FILENAME}${IMG_SUFFIX}.img"
INFO_FILE="${STAGE_WORK_DIR}/${IMG_FILENAME}${IMG_SUFFIX}.info"
SBOM_FILE="${STAGE_WORK_DIR}/${IMG_FILENAME}${IMG_SUFFIX}.sbom"
BMAP_FILE="${STAGE_WORK_DIR}/${IMG_FILENAME}${IMG_SUFFIX}.bmap"
RELEASE_NOTES_FILE="${STAGE_WORK_DIR}/release_notes.txt"

on_chroot <<- EOF
	update-initramfs -k all -c
	if [ -x /usr/sbin/lmde-kernel-ctl ]; then
		lmde-kernel-ctl commit --force
	fi
	if hash hardlink 2>/dev/null; then
		hardlink -t /usr/share/doc
	fi
	if [ -f /usr/lib/systemd/system/apt-listchanges.service ]; then
		python3 -m apt_listchanges.populate_database --profile apt
		systemctl disable apt-listchanges.timer
	fi
	install -m 755 -o systemd-timesync -g systemd-timesync -d /var/lib/systemd/timesync
	install -m 644 -o systemd-timesync -g systemd-timesync /dev/null /var/lib/systemd/timesync/clock
EOF

# Hard boot-safety & optimization assertions for the exported Pi 5 Btrfs image
if [ -x "${ROOTFS_DIR}/usr/sbin/lmde-kernel-ctl" ]; then
	grep -q 'os_prefix=lmde-pi5/' "${ROOTFS_DIR}/boot/firmware/config.txt"
	test -s "${ROOTFS_DIR}/boot/firmware/lmde-pi5/kernel_2712.img"
	test -s "${ROOTFS_DIR}/boot/firmware/lmde-pi5/initramfs_2712"
	grep -q 'PARTUUID=' "${ROOTFS_DIR}/boot/firmware/lmde-pi5/cmdline.txt"
	! grep -q 'ROOTDEV' "${ROOTFS_DIR}/boot/firmware/lmde-pi5/cmdline.txt"
	grep -q 'kpti=off' "${ROOTFS_DIR}/boot/firmware/lmde-pi5/cmdline.txt"
	grep -q 'thp_anon=' "${ROOTFS_DIR}/boot/firmware/lmde-pi5/cmdline.txt"
	echo "✅ Verified custom LMDE Pi 5 kernel active in /boot/firmware/lmde-pi5/ (os_prefix=lmde-pi5/, PARTUUID, Btrfs initramfs, kpti=off, mTHP)."
fi
if dpkg-query --root="${ROOTFS_DIR}" -W -f='${Version}\n' firefox 2>/dev/null | grep -q '+c0pi5'; then
	echo "✅ Verified Cortex-A76 CS-PGO Firefox installed: $(dpkg-query --root="${ROOTFS_DIR}" -W -f='${Version}\n' firefox)"
else
	echo "❌ ERROR: Expected Cortex-A76 Firefox (+c0pi5), got: $(dpkg-query --root="${ROOTFS_DIR}" -W -f='${Version}\n' firefox 2>/dev/null || echo missing)" >&2
	exit 1
fi

if [ -f "${ROOTFS_DIR}/etc/initramfs-tools/update-initramfs.conf" ]; then
	sed -i 's/^update_initramfs=.*/update_initramfs=yes/' "${ROOTFS_DIR}/etc/initramfs-tools/update-initramfs.conf"
	sed -i 's/^MODULES=.*/MODULES=most/' "${ROOTFS_DIR}/etc/initramfs-tools/initramfs.conf"
fi

if [ -d "${ROOTFS_DIR}/home/${FIRST_USER_NAME}/.config" ]; then
	chmod 700 "${ROOTFS_DIR}/home/${FIRST_USER_NAME}/.config"
fi

rm -f "${ROOTFS_DIR}/usr/bin/qemu-arm-static"

if [ "${USE_QEMU}" != "1" ]; then
	if [ -e "${ROOTFS_DIR}/etc/ld.so.preload.disabled" ]; then
		mv "${ROOTFS_DIR}/etc/ld.so.preload.disabled" "${ROOTFS_DIR}/etc/ld.so.preload"
	fi
fi

rm -f "${ROOTFS_DIR}/etc/network/interfaces.dpkg-old"

rm -f "${ROOTFS_DIR}/etc/apt/sources.list~"
rm -f "${ROOTFS_DIR}/etc/apt/trusted.gpg~"

rm -f "${ROOTFS_DIR}/etc/passwd-"
rm -f "${ROOTFS_DIR}/etc/group-"
rm -f "${ROOTFS_DIR}/etc/shadow-"
rm -f "${ROOTFS_DIR}/etc/gshadow-"
rm -f "${ROOTFS_DIR}/etc/subuid-"
rm -f "${ROOTFS_DIR}/etc/subgid-"

rm -f "${ROOTFS_DIR}"/var/cache/debconf/*-old
rm -f "${ROOTFS_DIR}"/var/lib/dpkg/*-old
rm -rf "${ROOTFS_DIR}"/var/lib/apt/lists/*
rm -rf "${ROOTFS_DIR}"/var/cache/apt/archives/*.deb

on_chroot <<- 'EOF_ICONS'
	if command -v gtk-update-icon-cache >/dev/null 2>&1; then
		for icon_dir in /usr/share/icons/*; do
			if [ -f "$icon_dir/index.theme" ]; then
				gtk-update-icon-cache -q -f -i "$icon_dir" 2>/dev/null || true
			fi
		done
	fi
EOF_ICONS

rm -f "${ROOTFS_DIR}/var/lib/dbus/machine-id"

echo "uninitialized" > "${ROOTFS_DIR}/etc/machine-id"

ln -nsf /proc/mounts "${ROOTFS_DIR}/etc/mtab"

find "${ROOTFS_DIR}/var/log/" -type f -exec cp /dev/null {} \;

rm -f "${ROOTFS_DIR}/root/.vnc/private.key"
rm -f "${ROOTFS_DIR}/etc/vnc/updateid"

update_issue "$(basename "${EXPORT_DIR}")"
install -m 644 "${ROOTFS_DIR}/etc/rpi-issue" "${ROOTFS_DIR}/boot/firmware/issue.txt"
if ! [ -L "${ROOTFS_DIR}/boot/issue.txt" ]; then
	ln -s firmware/issue.txt "${ROOTFS_DIR}/boot/issue.txt"
fi

cp "$ROOTFS_DIR/etc/rpi-issue" "$INFO_FILE"

{
	if [ -f "$ROOTFS_DIR/usr/share/doc/raspberrypi-kernel/changelog.Debian.gz" ]; then
		firmware=$(zgrep "firmware as of" \
			"$ROOTFS_DIR/usr/share/doc/raspberrypi-kernel/changelog.Debian.gz" | \
			head -n1 | sed  -n 's|.* \([^ ]*\)$|\1|p')
		printf "\nFirmware: https://github.com/raspberrypi/firmware/tree/%s\n" "$firmware"

		kernel="$(curl -s -L "https://github.com/raspberrypi/firmware/raw/$firmware/extra/git_hash")"
		printf "Kernel: https://github.com/raspberrypi/linux/tree/%s\n" "$kernel"

		uname="$(curl -s -L "https://github.com/raspberrypi/firmware/raw/$firmware/extra/uname_string7")"
		printf "Uname string: %s\n" "$uname"
	fi

	printf "\nPackages:\n"
	dpkg -l --root "$ROOTFS_DIR"
} >> "$INFO_FILE"

sed -e "s|UNRELEASED|${IMG_DATE}|" files/release_notes.txt > "$RELEASE_NOTES_FILE"

if hash syft 2>/dev/null; then
	syft scan dir:"${ROOTFS_DIR}" \
		--base-path="${ROOTFS_DIR}" \
		--source-name="${IMG_NAME}${IMG_SUFFIX}" \
		--source-version="${IMG_DATE}" \
		-o spdx-json="${SBOM_FILE}"
fi

# Prefer fstrim (holes -> sparse bmap); fall back to zerofree if discard is unsupported.
if fstrim -v "${ROOTFS_DIR}"; then
	unmount "${ROOTFS_DIR}"
else
	ROOT_DEV="$(awk "\$2 == \"${ROOTFS_DIR}\" {print \$1}" /etc/mtab)"
	unmount "${ROOTFS_DIR}"
	zerofree "${ROOT_DEV}" || true
fi

unmount_image "${IMG_FILE}"

if hash bmaptool 2>/dev/null; then
	bmaptool create \
		-o "${BMAP_FILE}" \
		"${IMG_FILE}"
fi

mkdir -p "${DEPLOY_DIR}"

rm -f "${DEPLOY_DIR}/${ARCHIVE_FILENAME}${IMG_SUFFIX}.*"
rm -f "${DEPLOY_DIR}/${IMG_FILENAME}${IMG_SUFFIX}.img"

case "${DEPLOY_COMPRESSION}" in
zip)
	pushd "${STAGE_WORK_DIR}" > /dev/null
	zip -"${COMPRESSION_LEVEL}" \
	"${DEPLOY_DIR}/${ARCHIVE_FILENAME}${IMG_SUFFIX}.zip" "$(basename "${IMG_FILE}")"
	popd > /dev/null
	;;
gz)
	pigz --force -"${COMPRESSION_LEVEL}" "$IMG_FILE" --stdout > \
	"${DEPLOY_DIR}/${ARCHIVE_FILENAME}${IMG_SUFFIX}.img.gz"
	;;
xz)
	xz --compress --force --threads 0 --block-size=64MiB --memlimit-compress=75% -"${COMPRESSION_LEVEL}"e \
	--stdout "$IMG_FILE" > "${DEPLOY_DIR}/${ARCHIVE_FILENAME}${IMG_SUFFIX}.img.xz"
	;;
none | *)
	cp "$IMG_FILE" "$DEPLOY_DIR/"
;;
esac

if [ -f "${SBOM_FILE}" ]; then
	xz -c "${SBOM_FILE}" > "$DEPLOY_DIR/$(basename "${SBOM_FILE}").xz"
fi
if [ -f "${BMAP_FILE}" ]; then
	cp "$BMAP_FILE" "$DEPLOY_DIR/"
fi
cp "$INFO_FILE" "$DEPLOY_DIR/"
cp "$RELEASE_NOTES_FILE" "$DEPLOY_DIR/"
