#!/usr/bin/env bash
#
# apply-to-system.sh - bring an INSTALLED SimulationOS up to this checkout.
#
# The ISO is built from this repository; a machine installed from an older ISO
# (or the developer's own laptop) is updated with this script instead of a
# reinstall. Two parts, because one needs root and the other must run as you:
#
#   sudo ./scripts/apply-to-system.sh          packages, /usr, /etc, services,
#                                               GRUB menu, fish as login shell
#   ./scripts/apply-to-system.sh --user         your ~/.config, reloaded live
#   sudo ./scripts/apply-to-system.sh --rollback   restore the files replaced
#                                                  by the last system run
#
# Every replaced file is backed up first (system: /var/backups/simulationos,
# yours: ~/.local/state/simulationos/backup-*). Your own settings are never
# overwritten: hypr/user.lua, hypr/animations.lua, simos.conf,
# ~/.config/fish/config.fish.
#
# Testing: SIMOS_DEST=/some/dir ./scripts/apply-to-system.sh  copies the files
# into that directory instead of /, as an ordinary user, and skips packages,
# services and the boot menu.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
A="$REPO/airootfs"
STAMP="$(date +%Y%m%d-%H%M%S)"
DEST="${SIMOS_DEST:-}"     # empty: the real system

# Live-medium and installer packages, and guest agents for virtual machines:
# meaningful on the ISO, not on an installed machine.
SKIP_PKGS=" cachyos-calamares gparted mkinitcpio-archiso livecd-sounds syslinux memtest86+ memtest86+-efi
            arch-install-scripts brltty espeakup hyperv open-vm-tools qemu-guest-agent virtualbox-guest-utils-nox
            linux-cachyos-nvidia-open nvidia-utils nvidia-prime intel-media-driver "
# Snapshots need the Btrfs layout the installer makes (docs/adr/0023); an
# existing system is never converted, so elsewhere they would do nothing.
if [ "$(findmnt -no FSTYPE /.snapshots 2>/dev/null)" != btrfs ]; then
    SKIP_PKGS+=" snapper snap-pac grub-btrfs inotify-tools "
fi

# Paths copied verbatim from airootfs/ (directories recursively). Everything
# live-only (autologin, sudoers, polkit, archiso, installer) is left out.
SYSTEM_PATHS=(
    usr/local/bin/simos-anim usr/local/bin/simos-battery usr/local/bin/simos-bluetooth usr/local/bin/simos-capture
    usr/local/bin/simos-clipboard usr/local/bin/simos-dev usr/local/bin/simos-doctor
    usr/local/bin/simos-gpu usr/local/bin/simos-idle usr/local/bin/simos-keys
    usr/local/bin/simos-layout usr/local/bin/simos-lock usr/local/bin/simos-memory
    usr/local/bin/simos-menu usr/local/bin/simos-mode usr/local/bin/simos-nightlight
    usr/local/bin/simos-notifications usr/local/bin/simos-osd usr/local/bin/simos-powermenu
    usr/local/bin/simos-quick usr/local/bin/simos-settings usr/local/bin/simos-focus
    usr/local/bin/simos-island usr/local/bin/simos-overview usr/local/bin/simos-search
    usr/local/bin/simos-prayer usr/local/bin/simos-screenshot usr/local/bin/simos-session
    usr/local/bin/simos-theme usr/local/bin/simos-update usr/local/bin/simos-wallpaper
    usr/local/bin/simos-welcome usr/local/bin/simos-wifi usr/local/bin/simos-workspaces usr/local/bin/simos-scenario
    # Files, not the directory: a local build stages calamares-compat/ there.
    usr/lib/simulationos/common.sh usr/lib/simulationos/setup-root
    usr/lib/simulationos/charge-limit-setup usr/lib/simulationos/gpu-fallback
    usr/lib/simulationos/wifi-country
    usr/lib/simulationos/settings usr/share/applications/simulationos-settings.desktop
    usr/lib/simulationos/calc.py usr/lib/simulationos/layer_ui.py usr/lib/simulationos/simos
    usr/local/bin/simos usr/local/bin/simos-center usr/share/applications/simulationos-center.desktop
    usr/local/bin/simos-admin usr/share/polkit-1/actions/org.simulationos.admin.policy
    usr/lib/simulationos/simos.conf.schema
    usr/share/backgrounds/simulationos
    usr/share/grub/themes/simulationos
    etc/mkinitcpio.conf.d/20-simulationos-nvidia.conf
    usr/share/pixmaps/simulationos.svg usr/share/locale/ar/LC_MESSAGES/simulationos.mo
    usr/share/simulationos/fastfetch
    usr/share/sddm/themes/maldives/theme.conf.user
    etc/os-release etc/simulationos-release etc/issue
    etc/default/useradd
    etc/fish/conf.d/simulationos.fish
    etc/xdg/simulationos/simos.conf
    etc/xdg/simulationos/focus-profiles.conf
    etc/xdg/simulationos/scenarios.conf
    etc/xdg/fastfetch/config.jsonc
    etc/xdg/mimeapps.list
    etc/fonts/conf.d/65-simulationos-arabic.conf
    etc/modules-load.d/simulationos-uinput.conf
    etc/modprobe.d/simulationos-nvidia.conf
    etc/udev/rules.d/80-simulationos-nvidia-pm.rules
    etc/profile.d/simulationos-gpu.sh
    etc/sysctl.d/90-simulationos-zram.conf
    etc/systemd/zram-generator.conf
    etc/systemd/system/simulationos-charge-limit.service
    etc/systemd/system/simulationos-gpu-fallback.service
    etc/systemd/system/passim.service
    etc/systemd/system/nvidia-suspend.service.d
    etc/systemd/system/nvidia-resume.service.d
    etc/systemd/system/nvidia-hibernate.service.d
    etc/systemd/system/nvidia-suspend-then-hibernate.service.d
    etc/skel
)

# The desktop's own configuration, installed into ~/.config by --user.
USER_FILES=(
    hypr/hyprland.lua hypr/theme.lua hypr/hyprlock.conf hypr/hypridle.conf hypr/hyprsunset.conf
    waybar/config.jsonc waybar/style.css swaync/config.json swaync/style.css
    kitty/kitty.conf kitty/cosy.conf wofi/config wofi/style.css starship.toml
    gtk-3.0/settings.ini gtk-4.0/settings.ini
)

say() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

nvidia_gpu() {
    local d
    for d in /sys/bus/pci/devices/*; do
        [ "$(cat "$d/vendor" 2>/dev/null)" = 0x10de ] || continue
        case "$(cat "$d/class" 2>/dev/null)" in 0x03*) return 0 ;; esac
    done
    return 1
}
intel_gpu() {
    local d
    for d in /sys/bus/pci/devices/*; do
        [ "$(cat "$d/vendor" 2>/dev/null)" = 0x8086 ] || continue
        case "$(cat "$d/class" 2>/dev/null)" in 0x03*) return 0 ;; esac
    done
    return 1
}

system_part() {
    [ "$(id -u)" = 0 ] || [ -n "$DEST" ] || { echo "The system part needs root: sudo $0" >&2; exit 1; }
    local bak="$DEST/var/backups/simulationos/$STAMP" p pkgs=() kpkg
    [ -n "$DEST" ] && { install_files "$bak"; echo "Files installed under $DEST (test run)."; return; }

    say "Packages"
    while read -r p; do
        case "$SKIP_PKGS" in *" $p "*) continue ;; esac
        pkgs+=("$p")
    done < <(grep -vE '^[[:space:]]*(#|$)' "$REPO/packages.x86_64")
    intel_gpu && pkgs+=(intel-media-driver)
    if nvidia_gpu; then
        pkgs+=(nvidia-utils nvidia-prime)
        for kpkg in $(pacman -Qqo /usr/lib/modules/*/vmlinuz 2>/dev/null | sort -u); do
            if pacman -Si "$kpkg-nvidia-open" >/dev/null 2>&1; then pkgs+=("$kpkg-nvidia-open")
            else pkgs+=(nvidia-open-dkms "$kpkg-headers"); fi
        done
    fi
    pacman -S --needed --noconfirm "${pkgs[@]}"

    # The initramfs is rebuilt only when its configuration changed (#39).
    local initrd_conf=etc/mkinitcpio.conf.d/20-simulationos-nvidia.conf initrd_changed=0
    cmp -s "$A/$initrd_conf" "/$initrd_conf" || initrd_changed=1

    install_files "$bak"

    if [ "$initrd_changed" = 1 ]; then
        say "Initramfs (its configuration changed)"
        mkinitcpio -P || echo "   mkinitcpio failed: fix the error above and run  sudo mkinitcpio -P  before restarting" >&2
    fi

    # Superseded by CopyQ, the Waybar Wi-Fi/Bluetooth menus and swaync.
    for p in cliphist network-manager-applet mako thunar thunar-volman thunar-archive-plugin xarchiver tumbler; do
        pacman -Q "$p" >/dev/null 2>&1 && echo "   no longer used: $p   (remove with: sudo pacman -Rns $p)"
    done

    # Per-user copies made by an older bundle would shadow /usr/local/bin.
    if [ -n "${SUDO_USER:-}" ]; then
        local home; home="$(getent passwd "$SUDO_USER" | cut -d: -f6)"
        for p in "$A"/usr/local/bin/simos-*; do
            [ -L "$home/.local/bin/${p##*/}" ] || [ -f "$home/.local/bin/${p##*/}" ] && rm -f "$home/.local/bin/${p##*/}"
        done
        rm -rf "$home/.local/lib/simulationos"
    fi

    say "Services"
    systemctl daemon-reload
    modprobe uinput 2>/dev/null || true
    sysctl -q -p /etc/sysctl.d/90-simulationos-zram.conf || true
    systemctl start systemd-zram-setup@zram0.service 2>/dev/null || true
    systemctl enable --now power-profiles-daemon.service || true
    systemctl enable --now paccache.timer || true
    systemctl enable docker.socket || true
    systemctl enable simulationos-gpu-fallback.service || true
    systemctl enable simulationos-charge-limit.service || true
    systemctl restart simulationos-charge-limit.service || true
    if nvidia_gpu; then
        for p in nvidia-suspend nvidia-resume nvidia-hibernate nvidia-suspend-then-hibernate; do
            systemctl enable "$p.service" 2>/dev/null || true
        done
        systemctl disable --now nvidia-persistenced.service 2>/dev/null || true
    fi
    systemctl try-restart bluetooth.service || true
    # Wi-Fi country (#73): only when none is set, so a choice made in Settings
    # or by hand is never overwritten. From the time zone, as the installer does.
    if ! grep -q '^WIRELESS_REGDOM=' /etc/conf.d/wireless-regdom 2>/dev/null; then
        /usr/lib/simulationos/wifi-country --from-timezone | sed 's/^/   /' || true
    fi
    # Printing (driverless): Avahi finds the printers, cups.socket starts CUPS on demand.
    systemctl enable --now avahi-daemon.service cups.socket || true

    if [ -n "${SUDO_USER:-}" ]; then
        getent group docker >/dev/null && usermod -aG docker "$SUDO_USER"
        if [ "$(getent passwd "$SUDO_USER" | cut -d: -f7)" != /usr/bin/fish ]; then
            chsh -s /usr/bin/fish "$SUDO_USER" && echo "   login shell of $SUDO_USER: fish"
        fi
    fi

    grub_menu "$bak"

    echo
    echo "System part done. Now, as yourself (no sudo):  $0 --user"
}

install_files() {
    local bak="$1" p r="$DEST"
    say "Files (previous versions in $bak)"
    mkdir -p "$bak"
    for p in "${SYSTEM_PATHS[@]}"; do
        [ -e "$A/$p" ] || { echo "   missing in the checkout: $p" >&2; continue; }
        if [ -e "$r/$p" ]; then mkdir -p "$bak/$(dirname "$p")"; cp -a "$r/$p" "$bak/$p"; fi
        mkdir -p "$r/$(dirname "$p")"
        if [ -d "$A/$p" ]; then
            mkdir -p "$r/$p"
            cp -R --no-preserve=ownership "$A/$p/." "$r/$p/"
        else
            # --remove-destination: /etc/os-release may be a symlink into /usr/lib.
            # -P: a symlink is copied as a symlink (a unit masked with -> /dev/null
            # must stay a mask, not become an empty file).
            cp -P --no-preserve=ownership --remove-destination "$A/$p" "$r/$p"
        fi
    done
    # Modes as profiledef.sh sets them in the ISO.
    chmod 755 "$r"/usr/local/bin/simos "$r"/usr/local/bin/simos-* "$r"/usr/lib/simulationos/setup-root \
              "$r"/usr/lib/simulationos/charge-limit-setup "$r"/usr/lib/simulationos/gpu-fallback \
              "$r"/usr/lib/simulationos/wifi-country
    chmod 644 "$r"/usr/lib/simulationos/common.sh "$r"/usr/lib/simulationos/settings/*.py \
              "$r"/usr/lib/simulationos/*.py "$r"/usr/lib/simulationos/simos/*.py \
              "$r"/usr/share/polkit-1/actions/org.simulationos.admin.policy \
              "$r"/usr/lib/simulationos/simos.conf.schema
    chmod 600 "$r"/etc/default/useradd
    echo "$bak" > "$r/var/backups/simulationos/latest"
}

# The GRUB menu: SimulationOS name and theme, a short timeout, and the kernel
# options the installer uses (no watchdog; zram instead of zswap).
grub_menu() {
    local bak="$1" f=/etc/default/grub cfg=/boot/grub/grub.cfg
    [ -f "$f" ] && command -v grub-mkconfig >/dev/null || return 0
    say "Boot menu"
    cp -a "$f" "$bak/etc-default-grub"
    setkey() {
        if grep -qE "^#?$1=" "$f"; then sed -i -E "s|^#?$1=.*|$1=$2|" "$f"; else echo "$1=$2" >> "$f"; fi
    }
    setkey GRUB_DISTRIBUTOR '"SimulationOS"'
    setkey GRUB_THEME '"/usr/share/grub/themes/simulationos/theme.txt"'
    setkey GRUB_GFXMODE auto
    setkey GRUB_GFXPAYLOAD_LINUX keep
    setkey GRUB_TIMEOUT 3
    setkey GRUB_TIMEOUT_STYLE menu
    # The same menu the installer writes (calamares/modules/grubcfg.conf).
    setkey GRUB_DEFAULT 0
    setkey GRUB_DISABLE_SUBMENU false
    setkey GRUB_DISABLE_RECOVERY true
    setkey GRUB_DISABLE_OS_PROBER false
    setkey GRUB_DISABLE_BOOTNEXT true
    local opt line
    line="$(sed -n 's/^GRUB_CMDLINE_LINUX_DEFAULT="\(.*\)"/\1/p' "$f")"
    for opt in nowatchdog zswap.enabled=0; do
        case " $line " in *" $opt "*) ;; *) line="$line $opt" ;; esac
    done
    setkey GRUB_CMDLINE_LINUX_DEFAULT "\"${line# }\""
    [ -f "$cfg" ] && cp -a "$cfg" "$bak/grub.cfg"
    if grub-mkconfig -o "$cfg" >/dev/null 2>&1; then
        echo "   GRUB: \"SimulationOS\", themed, 3 s (takes effect next boot)"
    else
        echo "!! grub-mkconfig failed: restoring the previous boot menu" >&2
        cp -a "$bak/etc-default-grub" "$f"
        [ -f "$bak/grub.cfg" ] && cp -a "$bak/grub.cfg" "$cfg"
    fi
}

user_part() {
    [ "$(id -u)" != 0 ] || { echo "Run --user as your own account, not root." >&2; exit 1; }
    [ -x /usr/local/bin/simos-theme ] || { echo "Run the system part first: sudo $0" >&2; exit 1; }
    local C="${XDG_CONFIG_HOME:-$HOME/.config}" S="${XDG_STATE_HOME:-$HOME/.local/state}/simulationos"
    local bak="$S/backup-$STAMP" f theme
    theme="$(simos-theme status 2>/dev/null | head -1)"; theme="${theme:-classic}"

    say "Your settings (previous versions in $bak)"
    mkdir -p "$bak"
    for f in "${USER_FILES[@]}"; do
        [ -e "$C/$f" ] && install -Dm644 "$C/$f" "$bak/$f"
        install -Dm644 "$A/etc/skel/.config/$f" "$C/$f"
    done
    # Yours once installed: only created when missing, never overwritten.
    [ -e "$C/hypr/user.lua" ] || install -Dm644 "$A/etc/skel/.config/hypr/user.lua" "$C/hypr/user.lua"
    [ -e "$C/hypr/animations.lua" ] || install -Dm644 "$A/etc/skel/.config/hypr/animations.lua" "$C/hypr/animations.lua"
    for f in zathura/zathurarc imv/config; do   # the viewers: only if you have none
        [ -e "$C/$f" ] || install -Dm644 "$A/etc/skel/.config/$f" "$C/$f"
    done
    # The new files are in the classic colours: re-apply the theme you had.
    [ -e "$S/theme.json" ] && mv "$S/theme.json" "$bak/"
    [ -e "$S/theme-original" ] && mv "$S/theme-original" "$bak/"
    [ "$theme" = classic ] || simos-theme set "$theme" >/dev/null 2>&1 || true

    if [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
        say "Applying live"
        hyprctl reload config-only >/dev/null
        local errs; errs="$(hyprctl configerrors 2>/dev/null | grep -v '^$' || true)"
        [ -n "$errs" ] && printf '!! Hyprland reports:\n%s\n' "$errs" >&2
        grep -q '^\[\]$' <<<"$(hyprctl deprecated-config -j 2>/dev/null)" \
            || printf '!! Hyprland: deprecated options (hyprctl deprecated-config):\n%s\n' "$(hyprctl deprecated-config 2>/dev/null)" >&2
        # The notification center replaces mako (same D-Bus name: one at a time).
        if pgrep -u "$(id -u)" -x swaync >/dev/null; then
            swaync-client -R -sw >/dev/null 2>&1 || true; swaync-client -rs -sw >/dev/null 2>&1 || true
        elif command -v swaync >/dev/null; then
            pkill -u "$(id -u)" -x mako 2>/dev/null || true; sleep 0.3
            systemctl --user reset-failed swaync.service 2>/dev/null
            systemctl --user start swaync.service 2>/dev/null || hyprctl dispatch 'hl.dsp.exec_cmd("swaync")' >/dev/null
        fi
        hl_run() { hyprctl dispatch "hl.dsp.exec_cmd(\"$1\")" >/dev/null; }
        pkill -x waybar || true; sleep 0.3; hl_run waybar
        pkill -SIGUSR1 -x kitty 2>/dev/null || true
        pgrep -x copyq >/dev/null || hl_run "copyq --start-server"
        local d
        for d in simos-battery simos-memory simos-layout; do
            pgrep -u "$(id -u)" -f "/$d( |\$)" >/dev/null || hl_run "$d"
        done
    fi
    echo "Done. Health check:"; simos-doctor || true
}

rollback() {
    [ "$(id -u)" = 0 ] || { echo "Run --rollback with sudo." >&2; exit 1; }
    local bak; bak="$(cat /var/backups/simulationos/latest)"
    [ -f "$bak/etc-default-grub" ] && cp -a "$bak/etc-default-grub" /etc/default/grub
    [ -f "$bak/grub.cfg" ] && cp -a "$bak/grub.cfg" /boot/grub/grub.cfg
    rm -f "$bak/etc-default-grub" "$bak/grub.cfg"
    cp -a "$bak"/. /
    systemctl daemon-reload
    echo "Restored the files from $bak (packages stay installed)."
}

case "${1:-}" in
    "")         system_part ;;
    --user)     user_part ;;
    --rollback) rollback ;;
    *)          sed -n '3,17s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
