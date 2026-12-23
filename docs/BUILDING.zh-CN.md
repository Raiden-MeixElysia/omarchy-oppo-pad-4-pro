# 从源码构建 OPPO Pad 4 Pro 版 Omarchy 4.6.2 刷机包

[English](BUILDING.md) | **简体中文**

本指南介绍如何在 **WSL2（Ubuntu 24.04 / 26.04）** 或原生 `x86_64` Ubuntu/Debian Linux 主机上，完整复现构建 `rootfs.squashfs`、`setup-boot.img`、`erhai-switch-opd2409.zip` 以及全部 14 个 `erhai-*.pkg.tar.zst` 软件包。

---

## 1. 宿主环境要求

- `x86_64` Linux 或 WSL2（Ubuntu 24.04 / 26.04），WSL 原生 ext4 磁盘剩余空间至少 **35 GB**（**不要**在 `/mnt/c` 或 `/mnt/e` 下编译）。
- 推荐 16 GB+ 内存、多核 CPU（`-j$(nproc)`）。

安装宿主编译依赖：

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

### 注册带 `F`（fix-binary）标志的 `qemu-aarch64` binfmt_misc

在 `x86_64` 宿主上 chroot 执行 `aarch64` Arch Linux ARM 环境必须带有 `F` 标志：

```bash
if [ ! -f /proc/sys/fs/binfmt_misc/qemu-aarch64 ]; then
  QEMU_BIN="$(command -v qemu-aarch64-static || command -v qemu-aarch64)"
  echo ":qemu-aarch64:M::\\x7fELF\\x02\\x01\\x01\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x02\\x00\\xb7\\x00:\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\x00\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xfe\\xff\\xff\\xff:${QEMU_BIN}:OCPF" \
    | sudo tee /proc/sys/fs/binfmt_misc/register
fi
```

---

## 2. 拉取参考仓库与准备内核源码

```bash
mkdir -p ~/oppomarchy/refs ~/oppomarchy/work
cd ~/oppomarchy/refs

git clone --depth 1 https://github.com/yzddmr6/onepluspad-2pro-mainline.git
git clone --depth 1 https://github.com/omacom/omarchy-iso.git
git clone https://github.com/Raiden-MeixElysia/omarchy-oppo-pad-4-pro.git

# 初始化构建工作区
cp -a ~/oppomarchy/refs/omarchy-oppo-pad-4-pro/. ~/oppomarchy/work/
cd ~/oppomarchy/work

# 拉取锁定版本的 SM8750/erhai Linux 7.4-rc2 内核并应用 7 个社区补丁
mkdir -p kernel/linux
git -C kernel/linux init
git -C kernel/linux remote add origin https://github.com/yzddmr6/linux-sm8750.git
git -C kernel/linux fetch --depth 1 origin e87020348141086978e542fcd9661fbf4359e82a
git -C kernel/linux checkout FETCH_HEAD
git -C kernel/linux tag -f v7.4-rc2 HEAD
git -C kernel/linux am "$PWD"/patches/kernel/*.patch
```

---

## 3. Ubuntu 26.04 宿主额外说明（可选）

如果使用 **Ubuntu 26.04（`resolute`）** 而非 24.04（`noble`），有两个版本差异需要留意：

1. **锁定版 Rust 1.85 / LLVM 18 工具链**：Ubuntu 26.04 默认提供 `libxml2.so.16` 与 `libicuuc.so.76`，而内置 LLVM 18 依赖 `libxml2.so.2` 与 `libicuuc.so.74`。将 Ubuntu 24.04 的 `libxml2` 和 `libicu74` `.deb` 解压至 `cache/tools/rust-toolchain/` 即可隔离满足依赖，不影响宿主系统。
2. **Mesa 26.2.6 的 `wayland-scanner` 版本校验**：Omarchy 4.6.2 的 Arch Linux ARM 仓库已升级至 `wayland 1.26.0`，Ubuntu 26.04 宿主为 `1.24.0`。可在 `/usr/local/bin/wayland-scanner` 和 `/usr/local/lib/pkgconfig/wayland-scanner.pc`（声明 `Version: 1.26.0`）桥接调用 `out/arch-mesa-build/sysroot/root/usr/bin/wayland-scanner`（通过 `qemu-aarch64 -L` 运行）。

---

## 4. 一键端到端构建

```bash
export ERHAI_UPSTREAM=~/oppomarchy/refs/onepluspad-2pro-mainline
export ERHAI_WORKSPACE=~/oppomarchy/work
export OMARCHY_ISO_GPG=~/oppomarchy/refs/omarchy-iso/builder/omarchy.gpg

cd ~/oppomarchy/work
bash tools/build-all.sh
```

> 提示：如需多次微调重打 `rootfs.squashfs`，可额外 `export PACMAN_CACHE_DIR=~/oppomarchy/work/cache/omarchy-pacman-pkg`，脚本会在 chroot 内绑定复用本地下载缓存并在打包 SquashFS 前自动卸载，不增加最终镜像体积。

---

## 5. 构建产物位置

构建完成后生成：
- `out/desktop-root/rootfs.squashfs`（约 3.00 GiB，zstd 压缩）+ `manifest.json` + `rootfs-packages.txt`
- `out/ram-desktop/boot-mainline.img`（即 `setup-boot.img`，约 87 MiB）
- `out/erhai-switch-opd2409.zip`（KernelSU / Magisk 双系统切换模块）
- `out/arch-device-packages/*.pkg.tar.zst`、`out/arch-mesa-packages/*.pkg.tar.zst`、`out/arch-iris-vaapi/*.pkg.tar.zst`、`out/arch-sensor-packages/*.pkg.tar.zst`、`out/arch-debug-package/*.pkg.tar.zst`

随后按 [FLASHING.zh-CN.md](FLASHING.zh-CN.md) 刷入 OPPO Pad 4 Pro 即可！
