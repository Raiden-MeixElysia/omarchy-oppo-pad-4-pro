# Building Omarchy 4.6.1 for OPPO Pad 4 Pro From Source

**English** | [简体中文](BUILDING.zh-CN.md)

This guide explains how to reproduce the complete flashable package (`rootfs.squashfs`, `setup-boot.img`, `erhai-switch-opd2409.zip`, and all 14 `erhai-*.pkg.tar.zst` packages) inside **WSL2 (Ubuntu 24.04 / 26.04)** or a native `x86_64` Ubuntu/Debian Linux host.

---

## 1. Host Requirements

- `x86_64` Linux or WSL2 (`Ubuntu 24.04` / `26.04`), at least **35 GB free disk space** on native ext4 (do **not** compile on `/mnt/c` or `/mnt/e`).
- Recommended: 16+ GB RAM, multi-core CPU (`-j$(nproc)`).

Install build dependencies (Ubuntu 24.04 / 26.04):

```bash
sudo apt-get update
sudo apt-get install -y \
  git curl wget bc bison flex libssl-dev libelf-dev dwarves device-tree-compiler \
  gcc-aarch64-linux-gnu g++-aarch64-linux-gnu binutils-aarch64-linux-gnu \
  meson ninja-build cmake pkg-config m4 libasound2-dev alsa-topology-conf alsa-utils \
  libarchive-tools squashfs-tools e2fsprogs zstd ccache \
  python3 python3-mako python3-yaml python3-packaging glslang-tools spirv-tools \
  libwayland-bin libwayland-dev autoconf automake libtool gettext autopoint \
  gobject-introspection libglib2.0-dev-bin qemu-user qemu-user-binfmt
```

### Register `qemu-aarch64` binfmt_misc with `F` (fix-binary) Flag

Chrooting into the `aarch64` Arch Linux ARM sysroot requires the `F` flag on `qemu-aarch64`:

```bash
if [ ! -f /proc/sys/fs/binfmt_misc/qemu-aarch64 ]; then
  QEMU_BIN="$(command -v qemu-aarch64-static || command -v qemu-aarch64)"
  echo ":qemu-aarch64:M::\\x7fELF\\x02\\x01\\x01\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x02\\x00\\xb7\\x00:\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\x00\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xfe\\xff\\xff\\xff:${QEMU_BIN}:OCPF" \
    | sudo tee /proc/sys/fs/binfmt_misc/register
fi
```

---

## 2. Clone Reference Repositories & Prepare Workspace

```bash
mkdir -p ~/oppomarchy/refs ~/oppomarchy/work
cd ~/oppomarchy/refs

git clone --depth 1 https://github.com/yzddmr6/onepluspad-2pro-mainline.git
git clone --depth 1 https://github.com/omacom/omarchy-iso.git
git clone https://github.com/Raiden-MeixElysia/omarchy-oppo-pad-4-pro.git

# Populate working build tree from this repo
cp -a ~/oppomarchy/refs/omarchy-oppo-pad-4-pro/. ~/oppomarchy/work/
cd ~/oppomarchy/work

# Fetch pinned SM8750/erhai Linux 7.4-rc2 kernel commit & apply the 7 community patches
mkdir -p kernel/linux
git -C kernel/linux init
git -C kernel/linux remote add origin https://github.com/yzddmr6/linux-sm8750.git
git -C kernel/linux fetch --depth 1 origin e87020348141086978e542fcd9661fbf4359e82a
git -C kernel/linux checkout FETCH_HEAD
git -C kernel/linux tag -f v7.4-rc2 HEAD
git -C kernel/linux am "$PWD"/patches/kernel/*.patch
```

---

## 3. Ubuntu 26.04 Host Notes (Optional)

If building on **Ubuntu 26.04 (`resolute`)** instead of Ubuntu 24.04 (`noble`), two minor version differences are handled easily:

1. **Pinned Rust 1.85 / LLVM 18 toolchain (`prepare-inputs.py`)**: Ubuntu 26.04 ships `libxml2.so.16` and `libicuuc.so.76`, whereas LLVM 18 expects `libxml2.so.2` and `libicuuc.so.74`. Extract Ubuntu 24.04's `libxml2` and `libicu74` `.deb` libraries into `cache/tools/rust-toolchain/` so `bindgen` works without touching system libraries.
2. **Mesa 26.2.6 `wayland-scanner` version lock**: Arch Linux ARM in Omarchy 4.6.1 ships `wayland 1.26.0`, while Ubuntu 26.04 ships `wayland-scanner 1.24.0`. Bridge `/usr/local/bin/wayland-scanner` (and `/usr/local/lib/pkgconfig/wayland-scanner.pc` with `Version: 1.26.0`) to execute the Arch sysroot's `wayland-scanner 1.26.0` via `qemu-aarch64 -L out/arch-mesa-build/sysroot/root`.

---

## 4. Run the End-to-End Build

```bash
export ERHAI_UPSTREAM=~/oppomarchy/refs/onepluspad-2pro-mainline
export ERHAI_WORKSPACE=~/oppomarchy/work
export OMARCHY_ISO_GPG=~/oppomarchy/refs/omarchy-iso/builder/omarchy.gpg

cd ~/oppomarchy/work
bash tools/build-all.sh
```

> Tip: Export `PACMAN_CACHE_DIR=~/oppomarchy/work/cache/omarchy-pacman-pkg` if iterating on `rootfs.squashfs` so downloaded Arch/Omarchy packages are reused locally while staying excluded from the final SquashFS image.

---

## 5. Build Outputs

Upon completion, you will find:
- `out/desktop-root/rootfs.squashfs` (~3.00 GiB zstd) + `manifest.json` + `rootfs-packages.txt`
- `out/ram-desktop/boot-mainline.img` (`setup-boot.img`, ~87 MiB)
- `out/erhai-switch-opd2409.zip` (KernelSU/Magisk dual-boot switcher)
- `out/arch-device-packages/*.pkg.tar.zst`, `out/arch-mesa-packages/*.pkg.tar.zst`, `out/arch-iris-vaapi/*.pkg.tar.zst`, `out/arch-sensor-packages/*.pkg.tar.zst`, `out/arch-debug-package/*.pkg.tar.zst`

Next, follow [FLASHING.md](FLASHING.md) to flash onto your OPPO Pad 4 Pro!
