#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Reproducible end-to-end build script for OPPO Pad 4 Pro (OPD2409 / erhai) + Omarchy 4.6.2.
# Run inside WSL (Ubuntu 24.04/26.04) or native Linux x86_64 with qemu-aarch64 binfmt_misc.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
WORK_DIR="${ERHAI_WORKSPACE:-/root/oppomarchy/work}"
UPSTREAM_DIR="${ERHAI_UPSTREAM:-/root/oppomarchy/refs/onepluspad-2pro-mainline}"
OMARCHY_ISO_GPG="${OMARCHY_ISO_GPG:-/root/oppomarchy/refs/omarchy-iso/builder/omarchy.gpg}"
JOBS="${JOBS:-$(nproc)}"
USERNAME="${OPPOMARCHY_USER:-omarchy}"
PASSWORD="${OPPOMARCHY_PASS:-omarchy}"
HOSTNAME_STR="${OPPOMARCHY_HOST:-oppomarchy}"

export ERHAI_UPSTREAM="$UPSTREAM_DIR"
export ERHAI_WORKSPACE="$WORK_DIR"

echo "=== Oppomarchy 4.6.2 Build ==="
echo "  Project  : $PROJECT_DIR"
echo "  Workspace: $WORK_DIR"
echo "  Upstream : $UPSTREAM_DIR"
echo "  Jobs     : $JOBS"

cd "$WORK_DIR"

# 1. Ensure qemu-aarch64 binfmt_misc with F flag
if [ ! -f /proc/sys/fs/binfmt_misc/qemu-aarch64 ] && [ ! -f /proc/sys/fs/binfmt_misc/qemu-aarch64-static ]; then
    QEMU_BIN="$(command -v qemu-aarch64-static || command -v qemu-aarch64)"
    echo ":qemu-aarch64:M::\\x7fELF\\x02\\x01\\x01\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x02\\x00\\xb7\\x00:\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\x00\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xfe\\xff\\xff\\xff:${QEMU_BIN}:OCPF" \
        > /proc/sys/fs/binfmt_misc/register
fi

# 2. Prepare inputs (pinned Rust/LLVM, stock boot inputs, Arch Linux ARM tarball, AudioReach)
python3 tools/prepare-inputs.py --desktop

# 3. Compile SM8750/erhai Linux 7.4-rc2 kernel (skip if already built and SKIP_KERNEL=1)
if [ "${SKIP_KERNEL:-0}" != "1" ] || [ ! -f out/kernel/build-result.json ]; then
    bash tools/build-kernel.sh
fi

# 4. Build NCM initramfs & ABL DTB
PROFILE=ncm OUT_DIR="$PWD/out/initramfs" GEN_INIT_CPIO="$PWD/out/kernel/scripts/gen_init_cpio" \
    bash tools/build-initramfs.sh
rm -rf out/abl-dtb
python3 tools/build-erhai-abl-symbols.py \
    --output out/abl-dtb \
    --mainline-dtb "$PWD/out/kernel/arch/arm64/boot/dts/qcom/sm8750-erhai.dtb" \
    --dtc "$PWD/out/kernel/scripts/dtc/dtc" \
    --vendor-boot "$PWD/cache/stock-c34/images/vendor_boot.img" \
    --dtbo-img "$PWD/cache/stock-c34/images/dtbo.img"

# 5. Generate AVB RSA-4096 signing key if absent
mkdir -p keys
if [ ! -f keys/boot.pem ]; then
    openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 -out keys/boot.pem
fi

# 6. Build erhai device Arch packages + erhai-debug
RELEASE_VERSION=$(grep -vE '^\s*(#|$)' packaging/VERSION | head -n1 | tr -d '[:space:]')
python3 tools/build-pkgs.py \
    --release-version "$RELEASE_VERSION" \
    --output out/arch-device-packages \
    --kernel-out "$PWD/out/kernel" \
    --dtb "$PWD/out/abl-dtb/erhai-abl.dtb" \
    --initramfs "$PWD/out/initramfs/initramfs-ncm.cpio.gz" \
    --stock "$PWD/cache/stock-c34/images" \
    --avb-key "$PWD/keys/boot.pem" \
    --avbtool "$PWD/cache/tools/avbtool.py"
python3 tools/build-pkgs.py --only erhai-debug --output out/arch-debug-package

# 7. Build Adreno 830 Mesa 26.2.6, Qualcomm Iris VA-API, and Qualcomm SSC Sensors
python3 tools/build-mesa.py --output out/arch-mesa-packages --jobs "$JOBS"
python3 tools/build-iris-vaapi.py --output out/arch-iris-vaapi --jobs "$JOBS"
SENSORS_JOBS=$(( JOBS > 16 ? 16 : JOBS ))
python3 tools/build-sensors.py --output out/arch-sensor-packages --jobs "$SENSORS_JOBS"

# 8. Assemble Omarchy 4.6.2 rootfs.squashfs
PKG_ARGS=()
for pkg in \
    out/arch-device-packages/*.pkg.tar.zst \
    out/arch-mesa-packages/*.pkg.tar.zst \
    out/arch-iris-vaapi/*.pkg.tar.zst \
    out/arch-sensor-packages/*.pkg.tar.zst; do
    PKG_ARGS+=(--device-pkg "$pkg")
done

python3 tools/build-omarchy-rootfs.py \
    --output out/desktop-root \
    --username "$USERNAME" \
    --password "$PASSWORD" \
    --hostname "$HOSTNAME_STR" \
    --omarchy-gpg "$OMARCHY_ISO_GPG" \
    --jobs "$JOBS" \
    "${PKG_ARGS[@]}"

# 9. Build RAM setup boot image (setup-boot.img) and KernelSU switcher zip
DEBUG_PKG="$(ls out/arch-debug-package/erhai-debug-*.pkg.tar.zst | head -n1)"
rm -rf out/ram-desktop
python3 tools/build-mainline-boot.py \
    --output out/ram-desktop \
    --kernel-out "$PWD/out/kernel" \
    --dtb "$PWD/out/abl-dtb/erhai-abl.dtb" \
    --initramfs "$PWD/out/initramfs/initramfs-ncm.cpio.gz" \
    --profile desktop \
    --rootfs "$PWD/out/desktop-root/rootfs.squashfs" \
    --rootfs-url http://192.168.77.10:8088/rootfs.squashfs \
    --debug-package "$DEBUG_PKG" \
    --cmdline-extra erhai.session=1800

python3 switcher/build-switcher-zip.py \
    --upstream "$UPSTREAM_DIR" \
    --action "$PWD/switcher/ksu-action.sh" \
    --output "$PWD/out/erhai-switch-opd2409.zip"

echo "=== Build Complete! ==="
echo "  rootfs.squashfs        : $WORK_DIR/out/desktop-root/rootfs.squashfs"
echo "  setup-boot.img         : $WORK_DIR/out/ram-desktop/boot-mainline.img"
echo "  erhai-switch-opd2409   : $WORK_DIR/out/erhai-switch-opd2409.zip"
