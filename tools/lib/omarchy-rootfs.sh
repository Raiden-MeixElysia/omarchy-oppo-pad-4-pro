#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Assemble an Omarchy 4.6.2 (Arch Linux ARM aarch64) rootfs.squashfs for OPPO Pad 4 Pro (OPD2409 / erhai).
set -euo pipefail

TARBALL=$1
JOBS=$2
USERNAME=$3
PASSWORD=$4
HOSTNAME_STR=$5
OMARCHY_SERVERS_STR=$6
MIRRORS_STR=$7
PACKAGES_STR=$8
OMARCHY_GPG=$9

export LC_ALL=C.UTF-8
WORK_DIR=${WORK_DIR:-/work}
ROOT="$WORK_DIR/root"
mounted_proc=0
mounted_dev=0
mounted_cache=0

kill_chroot_daemons() {
    local chroot_pids=""
    local proc_root
    local pid
    if [ -x "$ROOT/usr/bin/gpgconf" ]; then
        chroot "$ROOT" /usr/bin/gpgconf --homedir /etc/pacman.d/gnupg --kill all >/dev/null 2>&1 || true
    fi
    for proc_root in /proc/[0-9]*/root; do
        [ -L "$proc_root" ] || continue
        if [ "$(readlink -f "$proc_root" 2>/dev/null || true)" = "$ROOT" ]; then
            pid="${proc_root#/proc/}"
            pid="${pid%/root}"
            chroot_pids="$chroot_pids $pid"
        fi
    done
    if [ -n "$chroot_pids" ]; then
        kill -TERM $chroot_pids 2>/dev/null || true
        sleep 1
        kill -KILL $chroot_pids 2>/dev/null || true
    fi
    rm -f "$ROOT"/etc/pacman.d/gnupg/S.*
}

cleanup() {
    status=$?
    if [ "$mounted_proc" = 1 ] || [ "$mounted_dev" = 1 ]; then
        kill_chroot_daemons
    fi
    if [ "$mounted_cache" = 1 ]; then umount "$ROOT/var/cache/pacman/pkg" 2>/dev/null || umount -l "$ROOT/var/cache/pacman/pkg" || status=1; fi
    if [ "$mounted_proc" = 1 ]; then umount -R "$ROOT/proc" 2>/dev/null || umount -l "$ROOT/proc" || status=1; fi
    if [ "$mounted_dev" = 1 ]; then umount -R "$ROOT/dev" 2>/dev/null || umount -l "$ROOT/dev" || status=1; fi
    if [ "$status" = 0 ]; then
        rm -rf "$ROOT"
    fi
    exit "$status"
}
trap cleanup EXIT

rm -rf "$ROOT"
mkdir -p "$ROOT"

echo "Extracting Arch Linux ARM tarball..."
bsdtar --exclude='./dev/*' --exclude='dev/*' -xpf "$TARBALL" -C "$ROOT"
mkdir -p "$ROOT/dev" "$ROOT/proc" "$ROOT/sys" "$ROOT/run" "$ROOT/tmp"
chmod 1777 "$ROOT/tmp"

mkdir -p "$ROOT/etc/pacman.d"
: > "$ROOT/etc/pacman.d/mirrorlist"
for m in $MIRRORS_STR; do
    printf 'Server = %s\n' "$m" >> "$ROOT/etc/pacman.d/mirrorlist"
done

cat > "$ROOT/etc/pacman.conf" <<EOF
[options]
HoldPkg     = pacman glibc
Architecture = aarch64
Color
ParallelDownloads = 8
SigLevel    = Required DatabaseOptional
LocalFileSigLevel = Optional

[omarchy]
$(for s in $OMARCHY_SERVERS_STR; do printf 'Server = %s\n' "$s"; done)

[core]
Include = /etc/pacman.d/mirrorlist

[extra]
Include = /etc/pacman.d/mirrorlist

[alarm]
Include = /etc/pacman.d/mirrorlist

[aur]
Include = /etc/pacman.d/mirrorlist
EOF

rm -f "$ROOT/etc/resolv.conf"
cp /etc/resolv.conf "$ROOT/etc/resolv.conf"
if [ -f /etc/ssl/certs/ca-certificates.crt ]; then
    mkdir -p "$ROOT/etc/ssl/certs"
    rm -f "$ROOT/etc/ssl/certs/ca-certificates.crt"
    cp /etc/ssl/certs/ca-certificates.crt "$ROOT/etc/ssl/certs/ca-certificates.crt"
fi

if [ -f "$OMARCHY_GPG" ]; then
    cp "$OMARCHY_GPG" "$ROOT/tmp/omarchy.gpg"
fi

mkdir -p "$ROOT/work-repo"
cp -a "$WORK_DIR"/repo/*.pkg.tar.zst "$ROOT/work-repo/"

mount --rbind /dev "$ROOT/dev"
mount --make-rslave "$ROOT/dev"
mounted_dev=1
mount -t proc proc "$ROOT/proc"
mounted_proc=1
if [ -n "${PACMAN_CACHE_DIR:-}" ]; then
    mkdir -p "$PACMAN_CACHE_DIR" "$ROOT/var/cache/pacman/pkg"
    mount --bind "$PACMAN_CACHE_DIR" "$ROOT/var/cache/pacman/pkg"
    mounted_cache=1
fi

run_in_root() {
    QEMU_CPU=max,pauth-impdef=on chroot "$ROOT" /usr/bin/env -i \
        PATH=/usr/local/sbin:/usr/local/bin:/usr/bin:/bin \
        HOME=/root LC_ALL=C.UTF-8 \
        ${http_proxy:+http_proxy="$http_proxy"} \
        ${https_proxy:+https_proxy="$https_proxy"} \
        ${HTTP_PROXY:+HTTP_PROXY="$HTTP_PROXY"} \
        ${HTTPS_PROXY:+HTTPS_PROXY="$HTTPS_PROXY"} \
        ${no_proxy:+no_proxy="$no_proxy"} \
        ${NO_PROXY:+NO_PROXY="$NO_PROXY"} \
        ERHAI_USER="$USERNAME" \
        ERHAI_PASS="$PASSWORD" \
        ERHAI_HOST="$HOSTNAME_STR" \
        ERHAI_PACKAGES="$PACKAGES_STR" \
        /bin/bash -euo pipefail -c "$1"
}

echo "Initializing pacman keyring (Arch Linux ARM + Omarchy) and updating base system..."
run_in_root '
    pacman-key --init
    pacman-key --populate archlinuxarm
    if [ -f /tmp/omarchy.gpg ]; then
        pacman-key --add /tmp/omarchy.gpg
        for fp in $(gpg --homedir /etc/pacman.d/gnupg --with-colons --import-options show-only --import /tmp/omarchy.gpg 2>/dev/null | awk -F: "/^fpr:/{print \$10; exit}"); do
            pacman-key --lsign-key "$fp"
        done
        rm -f /tmp/omarchy.gpg
    fi
    pacman -Rdd --noconfirm linux-aarch64 $(pacman -Qq | grep "^linux-firmware" || true) 2>/dev/null || true
    pacman --disable-sandbox -Sy --noconfirm archlinuxarm-keyring omarchy-keyring
    pacman-key --populate archlinuxarm omarchy
    pacman --disable-sandbox -Su --noconfirm
'

echo "Installing Omarchy 4.6.2 and base tablet runtime packages..."
run_in_root '
    # Pre-install erhai-firmware so linux-firmware-qcom/atheros dependencies resolve cleanly
    if ls /work-repo/erhai-firmware-*.pkg.tar.zst >/dev/null 2>&1; then
        pacman --disable-sandbox -U --noconfirm /work-repo/erhai-firmware-*.pkg.tar.zst
    fi
    pacman --disable-sandbox -S --needed --noconfirm $ERHAI_PACKAGES
'

echo "Installing OPPO Pad 4 Pro (erhai) kernel, Mesa, sensors, audio, and Omarchy tablet packages..."
run_in_root '
    # Remove any conflicting upstream vulkan-freedreno before installing Adreno 830 erhai-mesa
    pacman -Rdd --noconfirm vulkan-freedreno 2>/dev/null || true
    pacman --disable-sandbox -U --noconfirm /work-repo/*.pkg.tar.zst
    rm -rf /work-repo
'

echo "Configuring Omarchy 4.6.2 (zh-CN, cn region, autologin, tablet Hyprland & services)..."
run_in_root '
    export OMARCHY_PATH=/usr/share/omarchy
    export OMARCHY_INSTALL="$OMARCHY_PATH/install"
    export PATH="$OMARCHY_PATH/bin:$PATH"

    # 1. Locales, timezone, region, language, hostname, fstab
    sed -i -e "s/^#en_US.UTF-8 UTF-8/en_US.UTF-8 UTF-8/" -e "s/^#zh_CN.UTF-8 UTF-8/zh_CN.UTF-8 UTF-8/" /etc/locale.gen
    locale-gen
    printf "LANG=en_US.UTF-8\n" > /etc/locale.conf
    ln -sf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime

    mkdir -p /etc/omarchy
    printf "zh-CN\n" > /etc/omarchy/language
    printf "cn\n" > /etc/omarchy/region

    printf "%s\n" "$ERHAI_HOST" > /etc/hostname
    cat > /etc/hosts <<EOF
127.0.0.1 localhost
127.0.1.1 $ERHAI_HOST
::1 localhost ip6-localhost ip6-loopback
EOF
    cat > /etc/fstab <<EOF
PARTLABEL=linux_rootfs / ext4 defaults,noatime 0 1
PARTLABEL=linux_data /home ext4 defaults,noatime 0 2
EOF

    if [ -f /etc/chrony.conf ] && ! grep -q "^confdir /etc/chrony.d" /etc/chrony.conf; then
        printf "\nconfdir /etc/chrony.d\n" >> /etc/chrony.conf
    fi

    # 2. Run safe Omarchy 4.6.2 system configuration scripts (skip snapper/bootloader/keyring)
    for script in theme-system.sh browser-policy.sh increase-lockout-limit.sh lockscreen-pam.sh ssh-command-path.sh ssh-keepalive.sh docker.sh ntsync.sh language.sh region.sh; do
        if [ -f "$OMARCHY_INSTALL/config/$script" ]; then
            echo "  running Omarchy config/$script"
            bash -eE -c "source \"$OMARCHY_INSTALL/config/$script\"" || echo "  warning: $script returned non-zero" >&2
        fi
    done
    if [ -f "$OMARCHY_INSTALL/config/firewall.sh" ]; then
        echo "  running Omarchy config/firewall.sh (rules only)"
        OMARCHY_FIREWALL_RULES_ONLY=1 bash -eE -c "source \"$OMARCHY_INSTALL/config/firewall.sh\"" || true
        if [ -f /etc/ufw/ufw.conf ]; then
            sed -i "s/^ENABLED=.*/ENABLED=yes/" /etc/ufw/ufw.conf
        fi
    fi

    # 3. Protect tablet kernel/firmware/Mesa/power-profiles from accidental pacman overwrites
    if ! grep -q "^IgnorePkg" /etc/pacman.conf; then
        sed -i "/^HoldPkg/a IgnorePkg   = linux-aarch64 linux-omarchy linux-omarchy-headers linux-firmware-qcom linux-firmware-atheros vulkan-freedreno omarchy-power-profiles-daemon" /etc/pacman.conf
    fi

    # 4. Sudoers & pre-provisioned tablet user account
    mkdir -p /etc/sudoers.d
    printf "%%wheel ALL=(ALL:ALL) ALL\n" > /etc/sudoers.d/10-wheel
    chmod 0440 /etc/sudoers.d/10-wheel

    if id -u alarm >/dev/null 2>&1 && [ "$ERHAI_USER" != alarm ]; then
        userdel -r alarm || true
    fi
    for grp in wheel video audio input render seat docker; do
        getent group "$grp" >/dev/null 2>&1 || groupadd -r "$grp"
    done
    if ! id -u "$ERHAI_USER" >/dev/null 2>&1; then
        useradd -m -G wheel,video,audio,input,render,seat,docker -s /bin/bash "$ERHAI_USER"
    else
        usermod -aG wheel,video,audio,input,render,seat,docker "$ERHAI_USER"
    fi
    printf "%s:%s\n" "$ERHAI_USER" "$ERHAI_PASS" | chpasswd

    # Seed Omarchy /etc/skel into user home if needed
    if [ -d /etc/skel ]; then
        cp -an /etc/skel/. "/home/$ERHAI_USER/" || true
        chown -R "$ERHAI_USER:$ERHAI_USER" "/home/$ERHAI_USER"
    fi

    # 5. Wire OPPO Pad 4 Pro tablet Hyprland config into /etc/skel and user home
    for hfile in /etc/skel/.config/hypr/hyprland.lua "/home/$ERHAI_USER/.config/hypr/hyprland.lua"; do
        if [ -f "$hfile" ] && ! grep -q "erhai-omarchy/hypr-tablet.lua" "$hfile"; then
            printf "\n-- OPPO Pad 4 Pro (OPD2409 / erhai) tablet defaults\ndofile(\"/usr/share/erhai-omarchy/hypr-tablet.lua\")\n" >> "$hfile"
        fi
    done

    # 6. Run official Omarchy 4.6.2 chroot user provisioning (theme, zh-CN, fcitx5, cn mirrors)
    su - "$ERHAI_USER" -c "OMARCHY_SETUP_CONTEXT=iso-chroot OMARCHY_PATH=/usr/share/omarchy PATH=/usr/share/omarchy/bin:/usr/local/bin:/usr/bin:/bin omarchy-provision-user --first-install"

    # Ensure tablet Hyprland lua hook still present after provision-user
    if [ -f "/home/$ERHAI_USER/.config/hypr/hyprland.lua" ] && ! grep -q "erhai-omarchy/hypr-tablet.lua" "/home/$ERHAI_USER/.config/hypr/hyprland.lua"; then
        printf "\n-- OPPO Pad 4 Pro (OPD2409 / erhai) tablet defaults\ndofile(\"/usr/share/erhai-omarchy/hypr-tablet.lua\")\n" >> "/home/$ERHAI_USER/.config/hypr/hyprland.lua"
    fi

    # 7. Adreno 830 Chrome Wayland UI corruption workaround (single-token wrapper so
    #    omarchy-launch-browser and omarchy-launch-webapp Exec= parsing stays intact)
    if [ -f /usr/share/applications/google-chrome.desktop ] && [ -x /usr/bin/erhai-google-chrome ]; then
        for appdir in /etc/skel/.local/share/applications "/home/$ERHAI_USER/.local/share/applications"; do
            mkdir -p "$appdir"
            sed "s|^Exec=/usr/bin/google-chrome-stable|Exec=/usr/bin/erhai-google-chrome|g" \
                /usr/share/applications/google-chrome.desktop > "$appdir/google-chrome.desktop"
            update-desktop-database "$appdir" 2>/dev/null || true
        done
    fi
    chown -R "$ERHAI_USER:$ERHAI_USER" "/home/$ERHAI_USER"

    # 8. Configure greetd autologin for immediate tablet desktop boot without physical keyboard
    omarchy-system-login "$ERHAI_USER" --autologin

    # 9. Enable core system services & disable conflicting/non-applicable ones
    systemctl enable \
        greetd.service \
        seatd.service \
        NetworkManager.service \
        bluetooth.service \
        chronyd.service \
        tuned.service \
        tuned-ppd.service \
        iio-sensor-proxy.service \
        cups.socket \
        cups.path \
        avahi-daemon.service \
        docker.socket \
        systemd-resolved.service \
        systemd-oomd.service \
        sshd.service \
        ufw.service 2>/dev/null || true

    systemctl disable systemd-timesyncd.service 2>/dev/null || true
    systemctl mask NetworkManager-wait-online.service omarchy-shutdown-ramfs.timer omarchy-shutdown-ramfs.service omarchy-provision-owner.service 2>/dev/null || true

    # Make sure /etc/pacman.d/gnupg has 0755 permissions (Omarchy 4.6.2 fix)
    chmod 0755 /etc/pacman.d/gnupg
'

if [ "$mounted_cache" = 1 ]; then
    umount "$ROOT/var/cache/pacman/pkg"
    mounted_cache=0
fi
rm -rf "$ROOT/var/cache/pacman/pkg/"*

# Enable CheckSpace for runtime pacman
sed -i 's/^#CheckSpace/CheckSpace/' "$ROOT/etc/pacman.conf" || true

run_in_root 'pacman -Q' > "$WORK_DIR/rootfs-packages.txt"

# Verify no per-machine state leaked into generic rootfs
for path in var/lib/erhai/bt-address var/lib/erhai/wifi-address \
            var/lib/erhai/sensors/persist/registry var/lib/erhai/switch/android \
            var/lib/erhai/switch/state.json var/lib/omarchy/provisioning/pending; do
    if [ -e "$ROOT/$path" ]; then
        echo "Unexpected machine state in root: $path" >&2
        exit 1
    fi
done
: > "$ROOT/etc/machine-id"

# The pacman master key made during assembly is locally trusted, so its secret half must never be
# shared between devices. Drop it here and let every device generate its own on first boot.
rm -f "$ROOT"/etc/pacman.d/gnupg/private-keys-v1.d/* "$ROOT"/etc/pacman.d/gnupg/openpgp-revocs.d/*
cat > "$ROOT/etc/systemd/system/erhai-pacman-key-init.service" <<'EOF'
[Unit]
Description=Generate this device's own pacman master key
ConditionPathExistsGlob=!/etc/pacman.d/gnupg/private-keys-v1.d/*.key

[Service]
Type=oneshot
ExecStart=/usr/bin/pacman-key --init

[Install]
WantedBy=multi-user.target
EOF
mkdir -p "$ROOT/etc/systemd/system/multi-user.target.wants"
ln -sf ../erhai-pacman-key-init.service "$ROOT/etc/systemd/system/multi-user.target.wants/erhai-pacman-key-init.service"
# Arch Linux ARM ships a well-known root password; administration goes through sudo instead.
sed -i 's|^root:[^:]*:|root:!:|' "$ROOT/etc/shadow"
# Leftovers of the build host: its DNS server and its host name.
rm -f "$ROOT/etc/resolv.conf"
: > "$ROOT/etc/resolv.conf"
rm -rf "$ROOT/home/$USERNAME/.config/pulse"
if compgen -G "$ROOT/etc/ssh/ssh_host_*" >/dev/null; then
    echo "SSH host keys leaked into generic rootfs" >&2
    exit 1
fi

if [ ! -f "$ROOT/var/lib/erhai/switch/ubuntu/SHA256SUMS" ]; then
    echo "Missing staged boot triplet under /var/lib/erhai/switch/ubuntu" >&2
    exit 1
fi

kill_chroot_daemons
umount -R "$ROOT/proc" 2>/dev/null || umount -l "$ROOT/proc"
mounted_proc=0
umount -R "$ROOT/dev" 2>/dev/null || umount -l "$ROOT/dev"
mounted_dev=0

echo "Building Omarchy 4.6.2 rootfs.squashfs (zstd, -processors $JOBS)..."
mksquashfs "$ROOT" "$WORK_DIR/rootfs.squashfs" -noappend -comp zstd -processors "$JOBS" -no-progress
