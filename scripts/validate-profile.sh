#!/usr/bin/env bash
#
# validate-profile.sh - static consistency checks for the SimulationOS profile.
#
# Catches the class of breakage that only shows up hours into a build or, worse,
# at boot: boot entries pointing at a kernel that is not installed, desktop
# configs launching binaries nobody ships, personal paths, dangling symlinks,
# Calamares referring to modules or scripts that do not exist.
#
# Runs anywhere with bash 3.2+ (macOS included) - it never needs pacman.
# Exit status: 0 = clean, 1 = errors found.
#
set -u

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO" || exit 1

ERRORS=0
WARNINGS=0
CHECKS=0

red()   { printf '\033[31m%s\033[0m\n' "$*"; }
yellow(){ printf '\033[33m%s\033[0m\n' "$*"; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }

err()  { ERRORS=$((ERRORS+1));     red    "  ERROR   $*"; }
warn() { WARNINGS=$((WARNINGS+1)); yellow "  WARN    $*"; }
ok()   { CHECKS=$((CHECKS+1)); }
section() { printf '\n== %s\n' "$*"; }

# Packages the profile installs (comments and blanks stripped).
PKGLIST="$(grep -vE '^[[:space:]]*(#|$)' packages.x86_64 2>/dev/null)"
has_pkg() { printf '%s\n' "$PKGLIST" | grep -qx -- "$1"; }

# ---------------------------------------------------------------------------
section "profiledef.sh"
# ---------------------------------------------------------------------------
if [ ! -f profiledef.sh ]; then
    err "profiledef.sh is missing"
else
    bash -n profiledef.sh 2>/dev/null || err "profiledef.sh has a syntax error"
    ok

    # Evaluate declarations only - comments legitimately mention bootmode names.
    PROFILE_CODE="$(sed 's/[[:space:]]*#.*$//' profiledef.sh)"

    # Deprecated / removed archiso boot mode names.
    for bad in bios.syslinux.mbr bios.syslinux.eltorito \
               uefi-x64.systemd-boot.esp uefi-x64.systemd-boot.eltorito \
               uefi-ia32.systemd-boot.esp uefi-ia32.systemd-boot.eltorito \
               uefi-x64.grub.esp uefi-x64.grub.eltorito \
               uefi-ia32.grub.esp uefi-ia32.grub.eltorito; do
        if printf '%s\n' "$PROFILE_CODE" | grep -q "'$bad'"; then
            err "profiledef.sh uses deprecated bootmode '$bad'"
        fi
    done
    ok

    # mkarchiso rejects these two together.
    if printf '%s\n' "$PROFILE_CODE" | grep -q "'uefi.systemd-boot'" \
       && printf '%s\n' "$PROFILE_CODE" | grep -q "'uefi.grub'"; then
        err "bootmodes uefi.systemd-boot and uefi.grub cannot be combined"
    fi
    ok

    # Variables mkarchiso does not consume.
    for fake in iso_icon profiles_description install_dir_disktop kernel_parameters; do
        printf '%s\n' "$PROFILE_CODE" | grep -qE "^[[:space:]]*${fake}=" \
            && err "profiledef.sh sets '$fake', which mkarchiso does not read"
    done
    ok

    # grub/grub.cfg is only consumed by the uefi.grub bootmode.
    if [ -f grub/grub.cfg ] && ! printf '%s\n' "$PROFILE_CODE" | grep -q "'uefi.grub'"; then
        err "grub/grub.cfg exists but 'uefi.grub' is not a bootmode (dead file)"
    fi
    ok

    # file_permissions entries must point at files that exist.
    sed -n 's/^[[:space:]]*\["\([^"]*\)"\].*/\1/p' profiledef.sh | while read -r fp; do
        [ -z "$fp" ] && continue
        if [ ! -e "airootfs${fp}" ] && [ ! -L "airootfs${fp}" ]; then
            red "  ERROR   file_permissions references missing path: airootfs${fp}"
            echo x >>"$REPO/.validate_fperm_fail"
        fi
    done
    if [ -f .validate_fperm_fail ]; then
        ERRORS=$((ERRORS + $(wc -l < .validate_fperm_fail)))
        rm -f .validate_fperm_fail
    fi
    ok

    # mkarchiso copies airootfs WITHOUT preserving modes, so a script is only
    # executable in the ISO if file_permissions says so. A helper missing here
    # ships as 0644 and fails with "permission denied" at runtime.
    while IFS= read -r f; do
        head -1 "$f" | grep -q '^#!' || continue
        grep -qF "[\"${f#airootfs}\"]=\"0:0:755\"" profiledef.sh \
            || err "profiledef.sh file_permissions has no 0:0:755 entry for ${f#airootfs}"
    done < <(find airootfs/usr/local/bin airootfs/usr/lib/simulationos airootfs/usr/share/simulationos/calamares/scripts -type f 2>/dev/null)
    ok
fi

# ---------------------------------------------------------------------------
section "kernel / boot consistency"
# ---------------------------------------------------------------------------
# Derive the kernel pkgbase from the package list, then require that every
# boot entry references exactly that kernel's files.
KPKG=""
for cand in $(printf '%s\n' "$PKGLIST" \
        | grep -E '^linux(-[a-z0-9]+)*$' \
        | grep -vE '^linux-(firmware|api-headers|atm)' \
        | grep -vE -- '-(headers|nvidia|nvidia-open|zfs)$'); do
    KPKG="$cand"
done
if [ -z "$KPKG" ]; then
    err "no kernel package (linux*) found in packages.x86_64"
else
    green "  kernel package: $KPKG"
    VMLINUZ="vmlinuz-${KPKG}"
    INITRAMFS="initramfs-${KPKG}.img"

    BOOTFILES="efiboot/loader/entries/*.conf syslinux/archiso_sys-linux.cfg syslinux/archiso_pxe-linux.cfg grub/loopback.cfg"
    for f in $BOOTFILES; do
        [ -f "$f" ] || continue
        # Any vmlinuz-* reference that is not our kernel is a mismatch.
        bad="$(grep -oE 'vmlinuz-[A-Za-z0-9._-]+' "$f" | grep -v "^${VMLINUZ}$" | sort -u)"
        if [ -n "$bad" ]; then
            err "$f references kernel image(s) [$(echo "$bad" | tr '\n' ' ')] but the profile installs $VMLINUZ"
        fi
        bad="$(grep -oE 'initramfs-[A-Za-z0-9._-]+\.img' "$f" | grep -vE "^initramfs-${KPKG}(-fallback)?\.img$" | sort -u)"
        if [ -n "$bad" ]; then
            err "$f references initramfs [$(echo "$bad" | tr '\n' ' ')] but the profile installs $INITRAMFS"
        fi
    done
    ok

    # Custom mkinitcpio presets are a classic source of kernel-name drift.
    if [ -d airootfs/etc/mkinitcpio.d ]; then
        err "airootfs/etc/mkinitcpio.d exists; upstream archiso removed custom presets (the auto-generated ${KPKG}.preset is correct)"
    fi
    ok

    # systemd-boot default entry must exist.
    if [ -f efiboot/loader/loader.conf ]; then
        DEF="$(sed -n 's/^default[[:space:]]\+//p' efiboot/loader/loader.conf | head -1)"
        if [ -n "$DEF" ] && [ ! -f "efiboot/loader/entries/$DEF" ]; then
            err "loader.conf default entry '$DEF' does not exist in efiboot/loader/entries/"
        fi
    fi
    ok

    # archiso hard requirements.
    has_pkg mkinitcpio         || err "packages.x86_64 is missing mandatory package 'mkinitcpio'"
    has_pkg mkinitcpio-archiso || err "packages.x86_64 is missing mandatory package 'mkinitcpio-archiso'"
    ok

    # Every mkinitcpio hook must have its support package, or mkinitcpio fails
    # late in the build with "file not found: /usr/lib/initcpio/...".
    MKCONF=airootfs/etc/mkinitcpio.conf.d/archiso.conf
    if [ -f "$MKCONF" ]; then
        HOOKS_LINE="$(sed -n 's/^HOOKS=(\(.*\))/\1/p' "$MKCONF")"
        for h in $HOOKS_LINE; do
            case "$h" in
                archiso_pxe_common|archiso_pxe_nfs)
                    has_pkg mkinitcpio-nfs-utils \
                        || err "mkinitcpio hook '$h' needs 'mkinitcpio-nfs-utils' in packages.x86_64" ;;
                archiso_pxe_nbd)
                    has_pkg nbd \
                        || err "mkinitcpio hook '$h' needs 'nbd' in packages.x86_64" ;;
                archiso|archiso_loop_mnt|memdisk)
                    has_pkg mkinitcpio-archiso \
                        || err "mkinitcpio hook '$h' needs 'mkinitcpio-archiso'" ;;
            esac
        done
        # A syslinux PXE config with no PXE hooks is dead configuration.
        if [ -f syslinux/archiso_pxe.cfg ] && ! printf '%s' "$HOOKS_LINE" | grep -q archiso_pxe; then
            err "syslinux/archiso_pxe.cfg exists but no archiso_pxe* mkinitcpio hook is enabled (dead PXE config)"
        fi
    fi
    ok
fi

# ---------------------------------------------------------------------------
# simulationos-deloop refuses an install whose mkinitcpio configuration still
# mentions archiso; only the live medium's own drop-in may (deloop deletes it).
for f in airootfs/etc/mkinitcpio.conf.d/*.conf; do
    [ -f "$f" ] && [ "${f##*/}" != archiso.conf ] || continue
    if grep -q archiso "$f"; then
        err "${f#airootfs} mentions 'archiso': simulationos-deloop would fail every installation"
    else ok; fi
done

section "packages.x86_64"
# ---------------------------------------------------------------------------
DUPES="$(printf '%s\n' "$PKGLIST" | sort | uniq -d)"
[ -n "$DUPES" ] && err "duplicate package entries: $(echo "$DUPES" | tr '\n' ' ')"
ok

# Security posture of the shipped pacman configuration.
for pc in pacman.conf airootfs/etc/pacman.conf; do
    [ -f "$pc" ] || continue
    grep -qE '^[[:space:]]*DisableSandbox' "$pc" \
        && err "$pc sets DisableSandbox; the pacman sandbox must stay on in the committed profile (the emulated builder patches a throwaway copy instead)"
    grep -qE '^[[:space:]]*SigLevel[[:space:]]*=.*Never' "$pc" \
        && err "$pc disables signature verification (SigLevel ... Never)"
    grep -qE '^[[:space:]]*SigLevel[[:space:]]*=[[:space:]]*Required' "$pc" \
        || err "$pc does not set 'SigLevel = Required ...'"
done
ok

# Packages known to have been dropped from the Arch repositories.
for gone in broadcom-wl rofi-wayland libva-mesa-driver ckbcomp-nonfree; do
    has_pkg "$gone" && err "packages.x86_64 lists '$gone', which no longer exists in the Arch repositories"
done
ok

# A graphical profile needs these to reach a desktop at all.
for need in hyprland sddm networkmanager pipewire wireplumber xdg-desktop-portal-hyprland polkit; do
    has_pkg "$need" || err "packages.x86_64 is missing '$need', required for the graphical live session"
done
ok

# ---------------------------------------------------------------------------
section "developer-specific and stale paths"
# ---------------------------------------------------------------------------
SCAN="$(find airootfs syslinux efiboot grub -type f 2>/dev/null)"
for pat in '/mnt/m\.2' '/mnt/[a-z0-9_]*ssd' '/Users/' '/home/[a-z]*/\.config' 'ml4w' 'grimblast' 'auto-cpufreq' 'trash-put'; do
    for f in $SCAN; do
        # Strip comments first: naming a tool in prose is not a dependency.
        if sed -e 's/[[:space:]]*#.*$//' -e 's|[[:space:]]*//.*$||' "$f" 2>/dev/null \
             | grep -qE "$pat"; then
            err "developer-specific reference '$pat' in: $f"
        fi
    done
done
ok

# Stale upstream branding in user-visible boot menus.
HITS="$(grep -rl 'Arch Linux install medium' efiboot syslinux grub 2>/dev/null)"
[ -n "$HITS" ] && err "stale Arch branding in boot menu: $(echo "$HITS" | tr '\n' ' ')"
HITS="$(grep -rl 'CachyOS' airootfs/etc/os-release airootfs/etc/issue airootfs/etc/motd \
        airootfs/etc/simulationos-release efiboot syslinux grub 2>/dev/null)"
[ -n "$HITS" ] && err "CachyOS branding on a SimulationOS identity surface: $(echo "$HITS" | tr '\n' ' ')"
ok

# A black screen on first boot is indistinguishable from a broken session.
if grep -rq 'brightnessctl set 0%' airootfs 2>/dev/null; then
    err "'brightnessctl set 0%' would blank the display on first login"
fi
ok

# ---------------------------------------------------------------------------
section "Hyprland session"
# ---------------------------------------------------------------------------
# Hyprland >= 0.55 is configured in Lua. A leftover hyprland.conf is parsed by
# the legacy loader and greets the user with a wall of config errors.
HYPRDIR=airootfs/etc/skel/.config/hypr
HYPR="$HYPRDIR/hyprland.lua"
[ -f "$HYPRDIR/hyprland.conf" ] \
    && err "$HYPRDIR/hyprland.conf exists: the shipped Hyprland is configured through hyprland.lua (old syntax = config errors at login)"
if [ ! -f "$HYPR" ]; then
    err "$HYPR is missing"
else
    # Legacy hyprlang keywords have no meaning in the Lua config.
    if grep -nE '^[[:space:]]*(exec-once|windowrulev2|windowrule|bind[a-z]*|source|env|monitor)[[:space:]]*=' "$HYPR" >/dev/null; then
        err "$HYPR contains legacy hyprlang syntax (key = value lines)"
    fi

    # Every require()d module must be shipped next to hyprland.lua.
    for mod in $(grep -oE 'require[,(][[:space:]]*"[^"]+"' "$HYPR" | sed 's/.*"\(.*\)"/\1/' | sort -u); do
        [ -f "$HYPRDIR/$(printf '%s' "$mod" | tr . /).lua" ] \
            || err "hyprland.lua requires '$mod' but $HYPRDIR/$mod.lua is not shipped"
    done
    ok

    # Every command started from the config must be a shipped package binary
    # or a script in airootfs/usr/local/bin. Lua locals (terminal, launcher,
    # fileManager) are resolved to their string values first.
    CMDS="$( { grep -oE 'exec_cmd\("[^"]+"' "$HYPR" | sed 's/exec_cmd("//; s/"$//'
               # simos-session is the ordered autostart list: "start <cmd> ..."
               sed -n 's/^start[[:space:]]\+//p' airootfs/usr/local/bin/simos-session 2>/dev/null
               grep -E '^local[[:space:]]+[A-Za-z]+[[:space:]]*=[[:space:]]*"' "$HYPR" \
                   | grep -vE '^local[[:space:]]+mainMod' | sed 's/^[^"]*"//; s/".*//'
             } | awk '{print $1}' | sort -u)"
    for cmd in $CMDS; do
        case "$cmd" in
            dbus-update-activation-environment|systemctl|hyprctl) continue ;;  # dbus/systemd/hyprland
        esac
        if [ -f "airootfs/usr/local/bin/$cmd" ]; then
            [ -x "airootfs/usr/local/bin/$cmd" ] || err "airootfs/usr/local/bin/$cmd is not executable"
            continue
        fi
        prov="$cmd"
        case "$cmd" in
            blueman-applet)  prov=blueman ;;
            wl-paste)        prov=wl-clipboard ;;
            wpctl)           prov=wireplumber ;;
        esac
        has_pkg "$prov" || err "hyprland.lua runs '$cmd' but package '$prov' is not in packages.x86_64"
    done
    ok

    if command -v luac >/dev/null 2>&1; then
        luac -p "$HYPR" 2>/dev/null || err "Lua syntax error in $HYPR"
        ok
    fi
fi

# hyprpaper >= 0.8 needs a hardware GPU and crashes on software-rendered
# machines; the wallpaper is drawn by swaybg (see simos-wallpaper).
has_pkg hyprpaper && err "packages.x86_64 lists hyprpaper; SimulationOS draws the wallpaper with swaybg"
has_pkg swaybg    || err "packages.x86_64 is missing 'swaybg' (used by simos-wallpaper)"
[ -f "$HYPRDIR/hyprpaper.conf" ] && err "$HYPRDIR/hyprpaper.conf is dead configuration (no hyprpaper is shipped)"
if [ -f "$HYPRDIR/hyprlock.conf" ]; then
    for img in $(sed -n 's/^[[:space:]]*path[[:space:]]*=[[:space:]]*\(\/[^[:space:]]*\).*/\1/p' "$HYPRDIR/hyprlock.conf" | sort -u); do
        [ -f "airootfs${img}" ] || err "hyprlock.conf references missing image: $img"
    done
fi
ok

# The session must be started through the ordered startup script.
grep -q 'exec_cmd("simos-session")' "$HYPR" 2>/dev/null \
    || err "hyprland.lua does not start simos-session (unordered autostart races the session environment)"
ok

# The default wallpaper (simos.conf, and simos-wallpaper's fallback) must be shipped.
SIMOSCONF=airootfs/etc/xdg/simulationos/simos.conf
WP="$(sed -n 's/^WALLPAPER=//p' "$SIMOSCONF" 2>/dev/null | tr -d '"' | tail -1)"
[ -n "$WP" ] && [ ! -f "airootfs/usr/share/backgrounds/simulationos/simos-$WP.png" ] \
    && err "simos.conf sets WALLPAPER=$WP but simos-$WP.png is not shipped"
WP="$(sed -n 's/.*simos_get WALLPAPER \([a-z0-9-]*\).*/\1/p' airootfs/usr/local/bin/simos-wallpaper 2>/dev/null | head -1)"
[ -n "$WP" ] && [ ! -f "airootfs/usr/share/backgrounds/simulationos/simos-$WP.png" ] \
    && err "simos-wallpaper falls back to '$WP' but simos-$WP.png is not shipped"
ok

# Files the session loads by name must be shipped in skel.
for f in theme.lua animations.lua user.lua hypridle.conf hyprlock.conf; do
    [ -f "$HYPRDIR/$f" ] || err "$HYPRDIR/$f is missing"
done
for f in kitty/kitty.conf kitty/cosy.conf wofi/style.css waybar/style.css swaync/config.json swaync/style.css starship.toml; do
    [ -f "airootfs/etc/skel/.config/$f" ] || err "airootfs/etc/skel/.config/$f is missing (simos-theme and the session expect it)"
done
ok


# The system-wide fastfetch config (every user, root included) and its logo.
[ -f airootfs/etc/xdg/fastfetch/config.jsonc ] || err "airootfs/etc/xdg/fastfetch/config.jsonc is missing (fastfetch would show the Arch logo)"
FF=airootfs/etc/xdg/fastfetch/config.jsonc
if [ -f "$FF" ]; then
    LOGO="$(sed -n 's/.*"source":[[:space:]]*"\([^"]*\)".*/\1/p' "$FF" | head -1)"
    [ -n "$LOGO" ] && [ ! -f "airootfs$LOGO" ] && err "fastfetch logo $LOGO is not shipped"
fi
ok

# Waybar must only call helpers that exist.
WB=airootfs/etc/skel/.config/waybar/config.jsonc
if [ -f "$WB" ]; then
    for h in $(grep -oE '"on-click":[[:space:]]*"[^"]+"' "$WB" | sed 's/.*"\([^"]*\)"$/\1/' | awk '{print $1}' | sort -u); do
        [ -x "airootfs/usr/local/bin/$h" ] && continue
        case "$h" in
            nm-connection-editor|pavucontrol|playerctl) has_pkg "$h" && continue ;;
            hyprctl) has_pkg hyprland && continue ;;
            kitty) has_pkg kitty && continue ;;
        esac
        [ "$h" = "activate" ] && continue
        err "waybar runs '$h' on click, which is neither a shipped helper nor a known package binary"
    done
fi
ok

# Every module the bar lists has its own section (an edit that loses one
# leaves Waybar silently falling back to defaults or dropping it).
if [ -f "$WB" ] && command -v python3 >/dev/null 2>&1; then
    out="$(python3 - "$WB" <<'PY'
import json, re, sys
cfg = json.loads(re.sub(r'^\s*//.*$', '', open(sys.argv[1]).read(), flags=re.M))
listed = cfg.get("modules-left", []) + cfg.get("modules-center", []) + cfg.get("modules-right", [])
for g in [m for m in listed if m.startswith("group/")]:
    listed += cfg.get(g, {}).get("modules", [])
for m in listed:
    if m not in cfg:
        print(m)
PY
)"
    for m in $out; do err "waybar lists '$m' but config.jsonc has no section for it"; done
fi
ok

# Stylesheets: a missing brace makes Waybar or swaync refuse the whole file
# (and the bar disappears), so every { must close in the same rule.
for css in airootfs/etc/skel/.config/*/style.css; do
    [ -f "$css" ] || continue
    awk -v f="$css" '
        { gsub(/\/\*([^*]|\*[^\/])*\*\//, "") }                   # one-line comments
        { n = gsub(/{/, "{"); m = gsub(/}/, "}"); depth += n - m
          if (depth < 0 || depth > 1) { printf "%s:%d: unbalanced braces\n", f, NR; bad = 1; exit } }
        END { if (!bad && depth != 0) { printf "%s: a { is never closed\n", f; bad = 1 } exit bad }' "$css" \
        || err "$css has unbalanced braces (Waybar/swaync would reject it)"
done
ok

# The notification center: valid JSON, and its buttons only call what ships.
SN=airootfs/etc/skel/.config/swaync/config.json
if [ -f "$SN" ]; then
    has_pkg swaync || err "swaync/config.json is shipped but swaync is not in packages.x86_64"
    if ! command -v jq >/dev/null; then
        warn "jq not installed; skipping the swaync/config.json checks"
    elif jq -e . "$SN" >/dev/null 2>&1; then
        for h in $(jq -r '.["widget-config"][] | (.actions // [])[] | .command, (."update-command" // empty)' "$SN" \
                   | tr ';' '\n' | awk '{print $1}' | sort -u) \
                 $(jq -r '.["widget-config"][] | .cmd_getter // empty, .cmd_setter // empty' "$SN" | awk '{print $1}' | sort -u); do
            [ -x "airootfs/usr/local/bin/$h" ] && continue
            case "$h" in swaync-client) has_pkg swaync && continue ;; sleep) continue ;; esac
            err "swaync/config.json runs '$h', which is neither a shipped helper nor a known package binary"
        done
    else
        err "$SN is not valid JSON"
    fi
fi
ok

# Settings (simos-settings): the app parses, every command it runs ships,
# and every simos.conf KEY it or hyprland.lua reads has a default.
SET=airootfs/usr/lib/simulationos/settings
if [ -d "$SET" ]; then
    for pkg in python-gobject gtk4 libadwaita; do
        has_pkg "$pkg" || err "Settings needs $pkg, which is not in packages.x86_64"
    done
    [ -f airootfs/usr/share/applications/simulationos-settings.desktop ] \
        || err "Settings has no desktop entry (airootfs/usr/share/applications/simulationos-settings.desktop)"
    if command -v python3 >/dev/null 2>&1; then
        out="$(python3 - "$SET" <<'PY'
import ast, glob, os, re, sys
d = sys.argv[1]
conf = set(re.findall(r"^([A-Z_][A-Z0-9_]*)=", open("airootfs/etc/xdg/simulationos/simos.conf").read(), re.M))
known = {"hyprctl", "hyprsunset", "swaync-client", "kitty", "pavucontrol", "xdg-open", "pkill", "bash", "sh",
         "gsettings",   # glib2, a dependency of gtk4 and python-gobject
         "system-config-printer"}   # packages.x86_64, printing
for f in sorted(glob.glob(os.path.join(d, "*.py"))):
    try:
        tree = ast.parse(open(f).read(), f)
    except SyntaxError as e:
        print(f"Python syntax error in {f}: {e}"); continue
    for n in ast.walk(tree):
        if not (isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant)
                and isinstance(n.args[0].value, str)):
            continue
        name = getattr(n.func, "id", getattr(n.func, "attr", ""))
        arg = n.args[0].value
        if name in ("run", "spawn", "output") and not os.access(f"airootfs/usr/local/bin/{arg}", os.X_OK) \
                and arg not in known:
            print(f"{os.path.basename(f)}:{n.lineno} runs '{arg}', which is neither a shipped helper nor a known binary")
        if name in ("conf_bool", "conf_num", "conf_str", "desktop_bool", "desktop_num", "conf_get", "conf_set") \
                and re.fullmatch(r"[A-Z_][A-Z0-9_]*", arg) and arg not in conf:
            print(f"{os.path.basename(f)}:{n.lineno} uses {arg}, which has no default in /etc/xdg/simulationos/simos.conf")
lua = open("airootfs/etc/skel/.config/hypr/hyprland.lua").read()
m = re.search(r"SimOS\.OPTIONS = \{(.*?)\n\}", lua, re.S)
for key in re.findall(r"^\s*([A-Z_][A-Z0-9_]*)\s*=", m.group(1) if m else "", re.M):
    if key not in conf:
        print(f"hyprland.lua SimOS.OPTIONS has {key}, which has no default in simos.conf")
PY
)"
        [ -z "$out" ] || while IFS= read -r line; do err "Settings: $line"; done <<<"$out"
    else
        warn "python3 not installed; skipping the Settings checks"
    fi
fi
ok

# ---------------------------------------------------------------------------
section "shell, NVIDIA and boot menu"
# ---------------------------------------------------------------------------
# fish is the default shell everywhere a new account can come from.
has_pkg fish || err "packages.x86_64 is missing 'fish', the default shell"
grep -q '^liveuser:.*:/usr/bin/fish$' airootfs/etc/passwd || err "liveuser's shell is not /usr/bin/fish"
grep -qE '^[[:space:]]+shell:[[:space:]]*/usr/bin/fish' airootfs/usr/share/simulationos/calamares/modules/users.conf \
    || err "users.conf does not give new users /usr/bin/fish"
grep -q '^SHELL=/usr/bin/fish$' airootfs/etc/default/useradd 2>/dev/null || err "/etc/default/useradd does not default to fish"
[ -f airootfs/etc/fish/conf.d/simulationos.fish ] || err "airootfs/etc/fish/conf.d/simulationos.fish is missing"
if command -v fish >/dev/null 2>&1; then
    fish --no-execute airootfs/etc/fish/conf.d/simulationos.fish 2>/dev/null || err "fish syntax error in simulationos.fish"
fi
ok

# The NVIDIA driver must come as a matched set for the shipped kernel.
if has_pkg "${KPKG}-nvidia-open"; then
    has_pkg nvidia-utils || err "${KPKG}-nvidia-open is shipped without nvidia-utils"
    [ -f airootfs/etc/systemd/system/simulationos-gpu-fallback.service ] \
        || err "NVIDIA open driver shipped without the nouveau fallback for older GPUs"
    for u in nvidia-suspend nvidia-resume nvidia-hibernate; do
        grep -qs 'ConditionPathExists=/proc/driver/nvidia' "airootfs/etc/systemd/system/$u.service.d/simulationos.conf" \
            || err "$u.service is enabled for every machine but has no NVIDIA condition"
    done
fi
for p in $(printf '%s\n' "$PKGLIST" | grep -E -- '-nvidia(-open)?$'); do
    [ "$p" = "${KPKG}-nvidia-open" ] || [ "$p" = "${KPKG}-nvidia" ] \
        || err "NVIDIA module package '$p' does not match the shipped kernel '$KPKG'"
done
ok

# The installed system's GRUB menu is themed and named SimulationOS.
GRUBCFG=airootfs/usr/share/simulationos/calamares/modules/grubcfg.conf
THEME="$(sed -n 's/^[[:space:]]*GRUB_THEME:[[:space:]]*"\{0,1\}\([^"]*\)"\{0,1\}/\1/p' "$GRUBCFG")"
if [ -n "$THEME" ]; then
    if [ -f "airootfs$THEME" ]; then
        TD="$(dirname "airootfs$THEME")"
        for img in $(sed -n 's/.*\(desktop-image\|pixmap_style\):[[:space:]]*"\([^"*]*\)".*/\2/p; s/.*desktop-image:[[:space:]]*"\([^"]*\)".*/\1/p' "airootfs$THEME" | sort -u); do
            [ -f "$TD/$img" ] || err "GRUB theme image $img is not shipped in $TD"
        done
        # Sliced boxes ("select_*.png"): GRUB needs all nine pieces.
        for pat in $(grep -oE '"[a-z_]+_\*\.png"' "airootfs$THEME" | tr -d '"' | sort -u); do
            for part in nw n ne w c e sw s se; do
                [ -f "$TD/${pat/\*/$part}" ] || err "GRUB theme slice ${pat/\*/$part} is not shipped in $TD"
            done
        done
        for font in $(sed -n 's/.*font[[:space:]]*[=:][[:space:]]*"\([^"]*\)".*/\1/p' "airootfs$THEME" | sed 's/ /_/g' | sort -u); do
            name="${font//_/ }"
            grep -qaF "$name" "$TD"/*.pf2 2>/dev/null || err "GRUB theme uses font '$name' but no .pf2 in $TD provides it"
        done
        # GRUB's JPEG reader decodes baseline JPEGs only, with luma sampled 1x1
        # to 2x2 and chroma 1x1 (4:4:4, 4:2:2 or 4:2:0). Anything else fails
        # with "jpeg: sampling method not supported" and the menu loses its
        # background (it shipped that way until 2026.12).
        if command -v python3 >/dev/null 2>&1; then
            for jpg in "$TD"/*.jpg "$TD"/*.jpeg; do
                [ -f "$jpg" ] || continue
                why="$(python3 - "$jpg" 2>&1 <<'PY'
import struct, sys
d = open(sys.argv[1], "rb").read()
i = 2
while i + 4 <= len(d) and d[i] == 0xFF:
    m, n = d[i + 1], struct.unpack(">H", d[i + 2:i + 4])[0]
    if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
        if m != 0xC0:
            sys.exit("not a baseline JPEG (SOF%d)" % (m - 0xC0))
        comps = [d[i + 11 + 3 * k] for k in range(d[i + 9])]
        if not (1 <= comps[0] >> 4 <= 2 and 1 <= comps[0] & 15 <= 2) or any(c != 0x11 for c in comps[1:]):
            sys.exit("chroma sampling %s; GRUB needs 1x1 chroma" % ["%dx%d" % (c >> 4, c & 15) for c in comps])
        sys.exit(0)
    i += 2 + n
sys.exit("no frame header found")
PY
)" || err "GRUB theme image ${jpg#airootfs}: $why (re-encode: djpeg IN | cjpeg -quality 95 -sample 2x2,1x1,1x1 > OUT)"
            done
        fi
    else
        err "grubcfg.conf sets GRUB_THEME=$THEME, which is not shipped"
    fi
fi
# The installer and apply-to-system.sh write the same boot menu settings.
for key in $(sed -n 's/^[[:space:]]*\(GRUB_[A-Z_]*\):.*/\1/p' "$GRUBCFG"); do
    want="$(sed -n "s/^[[:space:]]*$key:[[:space:]]*\"\{0,1\}\([^\"]*\)\"\{0,1\}[[:space:]]*\$/\1/p" "$GRUBCFG")"
    got="$(sed -n "s/^[[:space:]]*setkey $key '\{0,1\}\"\{0,1\}\([^\"']*\)\"\{0,1\}'\{0,1\}[[:space:]]*\$/\1/p" scripts/apply-to-system.sh)"
    [ "$want" = "$got" ] || err "boot menu: grubcfg.conf sets $key=$want, apply-to-system.sh sets '${got:-nothing}'"
done
# Dual boot: GRUB lists Windows and other systems only with os-prober
# installed AND enabled; either one alone does nothing.
if grep -qE '^[[:space:]]*GRUB_DISABLE_OS_PROBER:[[:space:]]*false' "$GRUBCFG"; then
    has_pkg os-prober || err "grubcfg.conf enables os-prober, but packages.x86_64 does not ship os-prober"
else
    err "grubcfg.conf does not set GRUB_DISABLE_OS_PROBER: false (Windows would be missing from the boot menu)"
fi
grep -qE 'bootloaderEntryName:[[:space:]]*"SimulationOS"' airootfs/usr/share/simulationos/calamares/branding/simulationos/branding.desc \
    || err "branding.desc bootloaderEntryName is not \"SimulationOS\" (GRUB would show another name)"
# One name, no release stage, on every identity surface.
HITS="$(grep -il 'alpha\|beta' airootfs/etc/os-release airootfs/etc/issue airootfs/etc/motd airootfs/etc/simulationos-release \
        airootfs/usr/share/simulationos/calamares/branding/simulationos/branding.desc efiboot/loader/entries/*.conf syslinux/*.cfg 2>/dev/null)"
[ -n "$HITS" ] && err "release-stage wording on an identity surface: $(echo "$HITS" | tr '\n' ' ')"
ok

# ---------------------------------------------------------------------------
section "translations"
# The catalogues in airootfs are committed; this is what keeps them true to
# the code and to po/ (docs/translating.md).
if command -v msgcmp >/dev/null && command -v xgettext >/dev/null; then
    if out="$(scripts/update-translations.sh --check 2>&1)"; then
        ok "po/: every message in the code is in the template and each .po; catalogues built from their .po"
    else
        err "translations:
$out"
    fi
else
    warn "gettext tools not installed: translations not checked (CI checks them)"
fi
# Each catalogue reaches existing installs too.
for mo in airootfs/usr/share/locale/*/LC_MESSAGES/simulationos.mo; do
    [ -e "$mo" ] || continue
    grep -qF "${mo#airootfs/}" scripts/apply-to-system.sh && ok "apply-to-system ships ${mo#airootfs/}" \
        || err "${mo#airootfs/} is not in apply-to-system.sh's SYSTEM_PATHS: existing installs would not get it"
done

section "display manager / session"
# ---------------------------------------------------------------------------
DM=airootfs/etc/systemd/system/display-manager.service
if [ -L "$DM" ]; then
    TGT="$(readlink "$DM")"
    case "$TGT" in
        */sddm.service) has_pkg sddm || err "display-manager.service points at sddm but sddm is not installed" ;;
        */gdm.service)  has_pkg gdm  || err "display-manager.service points at gdm but gdm is not installed" ;;
        *) warn "display-manager.service points at an unrecognised unit: $TGT" ;;
    esac
else
    err "airootfs/etc/systemd/system/display-manager.service is missing (no display manager will start)"
fi
ok

if [ -L airootfs/etc/systemd/system/default.target ]; then
    case "$(readlink airootfs/etc/systemd/system/default.target)" in
        */graphical.target) ;;
        *) err "default.target does not point at graphical.target" ;;
    esac
else
    err "airootfs/etc/systemd/system/default.target is missing"
fi
ok

# Dangling systemd .wants symlinks inside airootfs must at least name a unit
# path that a shipped package could provide.
find airootfs/etc/systemd -type l 2>/dev/null | while read -r link; do
    tgt="$(readlink "$link")"
    case "$tgt" in
        /usr/lib/systemd/*|/dev/null)
            ;;
        /etc/systemd/system/*)
            # absolute link into our own overlay - the unit must be shipped
            [ -f "airootfs${tgt}" ] || { red "  ERROR   $link -> $tgt (unit not shipped)"; echo x >>"$REPO/.validate_sl_fail"; }
            ;;
        /*)
            red "  ERROR   systemd symlink escapes to an unexpected path: $link -> $tgt"
            echo x >>"$REPO/.validate_sl_fail"
            ;;
        *)
            # relative link - must resolve inside airootfs
            [ -e "$(dirname "$link")/$tgt" ] || { red "  ERROR   dangling systemd symlink $link -> $tgt"; echo x >>"$REPO/.validate_sl_fail"; }
            ;;
    esac
done
if [ -f .validate_sl_fail ]; then
    ERRORS=$((ERRORS + $(wc -l < .validate_sl_fail))); rm -f .validate_sl_fail
fi
ok

# Only one network stack may be enabled.
NMW=airootfs/etc/systemd/system/multi-user.target.wants/NetworkManager.service
NDW=airootfs/etc/systemd/system/multi-user.target.wants/systemd-networkd.service
if { [ -e "$NDW" ] || [ -L "$NDW" ]; } && { [ -e "$NMW" ] || [ -L "$NMW" ]; }; then
    err "both systemd-networkd and NetworkManager are enabled"
fi
{ [ -e "$NMW" ] || [ -L "$NMW" ]; } \
    || err "NetworkManager.service is not enabled in the live environment"
ok

# ---------------------------------------------------------------------------
section "Calamares installer"
# ---------------------------------------------------------------------------
CALDIR=airootfs/usr/share/simulationos/calamares
if [ ! -f "$CALDIR/settings.conf" ]; then
    err "$CALDIR/settings.conf is missing"
else
    # Modules that legitimately need no <module>.conf.
    CONFIGLESS="umount"
    MODS="$(sed -n '/^sequence:/,/^branding:/p' "$CALDIR/settings.conf" \
            | grep -E '^[[:space:]]*-[[:space:]]*[a-z]' \
            | sed -e 's/^[[:space:]]*-[[:space:]]*//' -e 's/:[[:space:]]*$//' \
            | grep -vE '^(show|exec)$' | sort -u)"
    for m in $MODS; do
        base="${m%%@*}"
        inst="${m##*@}"
        if [ "$base" != "$m" ]; then
            # instance form module@id -> settings.conf must declare it
            grep -q "id:[[:space:]]*$inst" "$CALDIR/settings.conf" \
                || err "settings.conf uses '$m' but declares no instance with id '$inst'"
            cfg="$(grep -A2 "id:[[:space:]]*$inst" "$CALDIR/settings.conf" | sed -n 's/.*config:[[:space:]]*//p' | head -1)"
            [ -n "$cfg" ] && [ ! -f "$CALDIR/modules/$cfg" ] \
                && err "instance '$inst' references missing config $CALDIR/modules/$cfg"
        else
            jobdir="$CALDIR/jobs/$base"
            if [ -d "$jobdir" ]; then
                # SimulationOS's own job module: well-formed, and found by Calamares.
                grep -qE "^name:[[:space:]]*\"?$base\"?[[:space:]]*$" "$jobdir/module.desc" 2>/dev/null \
                    || err "job module $jobdir: module.desc missing or its name is not '$base'"
                grep -qE '^noconfig:[[:space:]]*true' "$jobdir/module.desc" 2>/dev/null \
                    || [ -f "$CALDIR/modules/$base.conf" ] \
                    || err "job module '$base' needs noconfig: true or a config at $CALDIR/modules/$base.conf"
                script="$(sed -n 's/^script:[[:space:]]*"\{0,1\}\([^"]*\)"\{0,1\}/\1/p' "$jobdir/module.desc" 2>/dev/null)"
                [ -f "$jobdir/$script" ] || err "job module '$base': script '$script' not found"
                # The syntax check needs python3, which the static CI job always
                # has; the ISO builder validates before installing it.
                if command -v python3 >/dev/null 2>&1; then
                    python3 -c 'import ast,sys; ast.parse(open(sys.argv[1]).read())' "$jobdir/$script" 2>/dev/null \
                        || err "job module '$base': $script is not valid Python"
                else
                    warn "python3 not installed; skipping the syntax check of job module '$base'"
                fi
                grep -qE '^modules-search:.*/usr/share/simulationos/calamares/jobs' "$CALDIR/settings.conf" \
                    || err "job module '$base' exists, but settings.conf modules-search does not list /usr/share/simulationos/calamares/jobs"
            elif ! printf '%s\n' "$CONFIGLESS" | grep -qx "$base"; then
                [ -f "$CALDIR/modules/$base.conf" ] \
                    || err "Calamares module '$base' has no config at $CALDIR/modules/$base.conf"
            fi
        fi
    done
    ok

    # Branding must resolve.
    BR="$(sed -n 's/^branding:[[:space:]]*//p' "$CALDIR/settings.conf" | head -1)"
    if [ -n "$BR" ]; then
        [ -f "$CALDIR/branding/$BR/branding.desc" ] \
            || err "branding '$BR' has no branding.desc at $CALDIR/branding/$BR/"
        if [ -f "$CALDIR/branding/$BR/branding.desc" ]; then
            sed -n 's/^[[:space:]]*\(productLogo\|productIcon\|productWelcome\|slideshow\):[[:space:]]*"\{0,1\}\([^"]*\)"\{0,1\}[[:space:]]*$/\2/p' \
                "$CALDIR/branding/$BR/branding.desc" | while read -r img; do
                [ -z "$img" ] && continue
                [ -f "$CALDIR/branding/$BR/$img" ] || { red "  ERROR   branding asset missing: $img"; echo x >>"$REPO/.validate_br_fail"; }
            done
            if [ -f .validate_br_fail ]; then
                ERRORS=$((ERRORS + $(wc -l < .validate_br_fail))); rm -f .validate_br_fail
            fi
        fi
    fi
    ok

    # Scripts referenced by shellprocess configs must exist and be executable.
    for sp in "$CALDIR"/modules/shellprocess*.conf; do
        [ -f "$sp" ] || continue
        grep -oE '"/usr/share/simulationos[^"]*"' "$sp" | tr -d '"' | while read -r s; do
            [ -x "airootfs$s" ] || { red "  ERROR   $sp references missing/non-executable $s"; echo x >>"$REPO/.validate_sp_fail"; }
        done
    done
    if [ -f .validate_sp_fail ]; then
        ERRORS=$((ERRORS + $(wc -l < .validate_sp_fail))); rm -f .validate_sp_fail
    fi
    ok

    # Calamares refuses to start with -c <dir> unless <dir>/qml exists.
    { [ -e "$CALDIR/qml" ] || [ -L "$CALDIR/qml" ]; } \
        || err "$CALDIR/qml is missing: 'calamares -c' aborts without a qml directory"
    grep -qE '^hide-back-and-next-during-exec:' "$CALDIR/settings.conf" \
        || err "settings.conf lacks 'hide-back-and-next-during-exec' (required by Calamares >= 3.4)"
    ok

    # Order of the exec phase. Each pair is "A must run before B".
    EXEC_SEQ="$(sed -n '/^- exec:/,/^- show:/p' "$CALDIR/settings.conf" \
                | grep -E '^[[:space:]]+-[[:space:]]' | sed 's/^[[:space:]]*-[[:space:]]*//')"
    pos() { printf '%s\n' "$EXEC_SEQ" | grep -nx -- "$1" | head -1 | cut -d: -f1; }
    for pair in \
        'unpackfs:shellprocess@deloop' \
        'removeuser:shellprocess@deloop' \
        'shellprocess@deloop:initcpiocfg' \
        'initcpiocfg:initcpio' \
        'luksbootkeyfile:initcpiocfg' \
        'shellprocess@deloop:users' \
        'removeuser:users' \
        'fstab:initcpio' \
        'initcpio:bootloader' \
        'grubcfg:bootloader' \
        'packages:bootloader' \
        'bootloader:shellprocess@verify' \
        'shellprocess@verify:umount'; do
        first="${pair%%:*}"; second="${pair##*:}"
        pa="$(pos "$first")"; pb="$(pos "$second")"
        if [ -z "$pa" ]; then err "settings.conf exec sequence is missing '$first'"; continue; fi
        if [ -z "$pb" ]; then err "settings.conf exec sequence is missing '$second'"; continue; fi
        [ "$pa" -lt "$pb" ] || err "settings.conf: '$first' must run before '$second'"
    done
    for need in displaymanager services-systemd networkcfg machineid localecfg; do
        [ -n "$(pos "$need")" ] || err "settings.conf exec sequence is missing '$need'"
    done
    ok

    # initcpio must build every preset; a literal '*' is passed to mkinitcpio -p.
    grep -qE '^kernel:[[:space:]]*all[[:space:]]*$' "$CALDIR/modules/initcpio.conf" 2>/dev/null \
        || err "initcpio.conf must set 'kernel: all'"
    # Golden path: GRUB, with the ESP at /boot/efi.
    grep -qE '^efiBootLoader:[[:space:]]*"?grub"?' "$CALDIR/modules/bootloader.conf" 2>/dev/null \
        || err "bootloader.conf does not select GRUB"
    for need in grub efibootmgr dosfstools e2fsprogs; do
        has_pkg "$need" || err "packages.x86_64 is missing '$need', required to install the golden path"
    done
    ok

    # The unpackfs source path must match install_dir/arch from profiledef.sh.
    IDIR="$(sed -n 's/^install_dir="\(.*\)"/\1/p' profiledef.sh | head -1)"
    IARCH="$(sed -n 's/^arch="\(.*\)"/\1/p' profiledef.sh | head -1)"
    if [ -f "$CALDIR/modules/unpackfs.conf" ] && [ -n "$IDIR" ] && [ -n "$IARCH" ]; then
        EXPECT="/run/archiso/bootmnt/${IDIR}/${IARCH}/airootfs.sfs"
        grep -q "$EXPECT" "$CALDIR/modules/unpackfs.conf" \
            || err "unpackfs.conf source does not match profiledef (expected $EXPECT)"
    fi
    ok

    # The installer must actually be installable and launchable.
    has_pkg cachyos-calamares || has_pkg calamares \
        || err "no Calamares package in packages.x86_64, but an installer config exists"
    [ -x airootfs/usr/local/bin/simulationos-install ] \
        || err "airootfs/usr/local/bin/simulationos-install is missing or not executable"
    [ -f airootfs/usr/share/applications/simulationos-install.desktop ] \
        || err "installer .desktop launcher is missing"
    if [ -f airootfs/usr/share/applications/simulationos-install.desktop ]; then
        EXEC="$(sed -n 's/^Exec=//p' airootfs/usr/share/applications/simulationos-install.desktop | awk '{print $1}')"
        [ -x "airootfs$EXEC" ] || err ".desktop Exec points at missing $EXEC"
        ICON="$(sed -n 's/^Icon=//p' airootfs/usr/share/applications/simulationos-install.desktop)"
        if [ -n "$ICON" ] && [ "${ICON#/}" = "$ICON" ]; then
            ls airootfs/usr/share/pixmaps/"$ICON".* >/dev/null 2>&1 \
                || warn ".desktop Icon='$ICON' not found in airootfs/usr/share/pixmaps/"
        fi
    fi
    ok

    # The live medium must not leak into the installed system.
    DELOOP="$CALDIR/scripts/simulationos-deloop"
    if [ -f "$DELOOP" ]; then
        for must in 'mkinitcpio.conf.d/archiso.conf' 'live-autologin' '10-simulationos-live' 'passwd --lock root' '/home/liveuser' \
                    '49-simulationos-live-nopasswd.rules' 'vmlinuz-$pkgbase' 'pacman-key --init' 'getty@tty1.service.d/autologin.conf'; do
            grep -q -- "$must" "$DELOOP" \
                || err "simulationos-deloop does not handle '$must'"
        done
    fi
    grep -q 'username:[[:space:]]*liveuser' "$CALDIR/modules/removeuser.conf" 2>/dev/null \
        || err "removeuser.conf does not remove 'liveuser'"
    grep -qE '^[[:space:]]*doAutologin:[[:space:]]*false' "$CALDIR/modules/users.conf" 2>/dev/null \
        || err "users.conf does not set doAutologin: false (live autologin would be inherited)"
    ok
fi

# ---------------------------------------------------------------------------
section "shell scripts"
# ---------------------------------------------------------------------------
SCRIPTS="$(find airootfs/usr/local/bin airootfs/usr/share/simulationos -type f 2>/dev/null; ls scripts/*.sh 2>/dev/null)"
for s in $SCRIPTS; do
    head -1 "$s" | grep -q '^#!' || continue
    if head -1 "$s" | grep -q python; then
        if command -v python3 >/dev/null 2>&1; then
            python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$s" 2>/dev/null \
                || err "Python syntax error in $s"
        fi
    elif ! bash -n "$s" 2>/dev/null; then
        err "shell syntax error in $s"
    fi
    [ -x "$s" ] || err "$s has a shebang but is not executable"
done
# Shared Python modules (calc.py, layer_ui.py) are imported, not run.
for s in airootfs/usr/lib/simulationos/*.py airootfs/usr/lib/simulationos/simos/*.py; do
    [ -f "$s" ] && command -v python3 >/dev/null 2>&1 || continue
    python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$s" 2>/dev/null \
        || err "Python syntax error in $s"
done
# simos.conf schema (simos/config.py) is the one source: the shipped file has
# its keys and defaults, the shell's copy is regenerated from it, hyprland.lua
# uses the same defaults, and every key a command reads is in it.
if [ -f airootfs/usr/lib/simulationos/simos/config.py ] && command -v python3 >/dev/null 2>&1; then
    out="$(python3 -B - <<'PY'
import glob, re, sys
sys.path.insert(0, "airootfs/usr/lib/simulationos")
from simos import config
for e in config.check_shipped(open("airootfs/etc/xdg/simulationos/simos.conf").read()):
    print(f"simos.conf: {e}")
try:
    shipped_tsv = open("airootfs/usr/lib/simulationos/simos.conf.schema").read()
except OSError:
    shipped_tsv = ""
if shipped_tsv != config.tsv():
    print("simos.conf.schema is out of date: regenerate it with "
          "python3 -c 'import sys; sys.path.insert(0, \"airootfs/usr/lib/simulationos\"); "
          "from simos import config; print(config.tsv(), end=\"\")' > airootfs/usr/lib/simulationos/simos.conf.schema")
lua = open("airootfs/etc/skel/.config/hypr/hyprland.lua").read()
m = re.search(r"SimOS\.OPTIONS = \{(.*?)\n\}", lua, re.S)
for key, kind, default in re.findall(r'^\s*([A-Z_][A-Z0-9_]*)\s*=\s*\{[^}]*"(int|bool|float)",\s*([^ }]+)\s*\}', m.group(1) if m else "", re.M):
    k = config.SCHEMA.get(key)
    if k is None:
        print(f"hyprland.lua SimOS.OPTIONS has {key}, which is not in the schema"); continue
    lua_default = {"true": "1", "false": "0"}.get(default, default)
    if float(lua_default) != float(k.default):
        print(f"hyprland.lua SimOS.OPTIONS {key} defaults to {default}, the schema to {k.default}")
for f in glob.glob("airootfs/usr/local/bin/*") + glob.glob("airootfs/usr/lib/simulationos/*.sh"):
    try:
        text = open(f, errors="replace").read()
    except (OSError, IsADirectoryError):
        continue
    for key in re.findall(r"simos_get ([A-Z_][A-Z0-9_]*)", text):
        if key not in config.SCHEMA and key != "KEY":       # KEY: the usage comment
            print(f"{f.split('/')[-1]} reads {key}, which is not in the schema (simos/config.py)")
PY
)"
    [ -z "$out" ] || while IFS= read -r line; do err "$line"; done <<< "$out"
fi
# The root helper: a fixed interpreter in isolated mode (never "env python3",
# which would take python3 from the caller's PATH), and a policy polkit can
# parse. Which verb maps to which action is checked by tests/test_admin.py.
if [ -f airootfs/usr/local/bin/simos-admin ]; then
    head -1 airootfs/usr/local/bin/simos-admin | grep -qx '#!/usr/bin/python3 -I' \
        || err "simos-admin must start with '#!/usr/bin/python3 -I' (it runs as root)"
    command -v python3 >/dev/null 2>&1 && { python3 -c 'import sys, xml.etree.ElementTree as E; E.parse(sys.argv[1])' \
        airootfs/usr/share/polkit-1/actions/org.simulationos.admin.policy 2>/dev/null \
        || err "org.simulationos.admin.policy is missing or not valid XML"; }
    has_pkg polkit || err "simos-admin needs polkit, which is not in packages.x86_64"
fi
# The overview and search are layers over the desktop.
for s in simos-overview simos-search; do
    [ -f "airootfs/usr/local/bin/$s" ] && ! has_pkg gtk4-layer-shell \
        && err "$s needs gtk4-layer-shell, which is not in packages.x86_64"
done
ok

# -h/--help on every simos-* command prints its header and does nothing else
# (#12). Shell commands: a header comment, then this exact handler before any
# other line, so no sourcing, state or UI runs first. Python commands: the
# test suite runs them (tests/test_help.py). Adapted from #19.
HELP_LINE="    -h|--help) exec sed -n '1d; /^#/!q; s/^# \\{0,1\\}//p' \"\$0\" ;;"
for s in airootfs/usr/local/bin/simos-*; do
    grep -qE '^#!.*(bash|/sh)' < <(head -1 "$s") || continue
    first="$(awk 'NR > 1 && !/^#/ { print NR; exit }' "$s")"
    header="$(sed -n "2,$((first - 1))p" "$s" | grep -c '[[:alnum:]]')"
    if [ "$header" -lt 1 ] \
        || [ "$(sed -n "${first}p" "$s")" != 'case "${1:-}" in' ] \
        || [ "$(sed -n "$((first + 1))p" "$s")" != "$HELP_LINE" ] \
        || [ "$(sed -n "$((first + 2))p" "$s")" != 'esac' ]; then
        err "$s: -h/--help must print the header comment before anything runs (see simos-battery)"
    fi
done
ok

# The same files (scripts/shell-files.sh), severity and ShellCheck version as
# CI (validate.yml), so passing here means passing there. If ShellCheck is
# not installed, the official image of that version runs through docker.
SC_VERSION="$(sed -n 's/^ *SHELLCHECK_VERSION: *v\{0,1\}//p' .github/workflows/validate.yml | head -1)"
SC_IMAGE="docker.io/koalaman/shellcheck@sha256:58f379f5dc85dd049c9795f66706745f7cf9c8638f5149f4a5b87c0d42de4149"  # v0.12.0
SC=()
if command -v shellcheck >/dev/null 2>&1; then
    SC=(shellcheck)
    have="$(shellcheck --version | sed -n 's/^version: //p')"
    [ "$have" = "$SC_VERSION" ] \
        || warn "shellcheck $have is installed; CI uses $SC_VERSION, so results may differ"
elif command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    SC=(docker run --rm -v "$PWD:/mnt:ro" -w /mnt "$SC_IMAGE")
fi
if [ "${#SC[@]}" -gt 0 ]; then
    mapfile -t sh_files < <(scripts/shell-files.sh)
    if ! out="$("${SC[@]}" -S warning -f gcc "${sh_files[@]}" 2>&1)"; then
        err "shellcheck (${#sh_files[@]} files, as in CI):"$'\n'"$out"
    fi
    ok
else
    warn "neither shellcheck nor docker is available; skipping lint (CI still runs it)"
fi

# ---------------------------------------------------------------------------
section "broken symlinks inside airootfs"
# ---------------------------------------------------------------------------
# Only symlinks that point *within* airootfs can be checked offline; absolute
# links into /usr are resolved on the target at build time.
find airootfs -type l 2>/dev/null | while read -r l; do
    t="$(readlink "$l")"
    case "$t" in
        /*) continue ;;
    esac
    d="$(dirname "$l")"
    [ -e "$d/$t" ] || { red "  ERROR   broken relative symlink: $l -> $t"; echo x >>"$REPO/.validate_bs_fail"; }
done
if [ -f .validate_bs_fail ]; then
    ERRORS=$((ERRORS + $(wc -l < .validate_bs_fail))); rm -f .validate_bs_fail
fi
ok

# ---------------------------------------------------------------------------
printf '\n'
if [ "$ERRORS" -gt 0 ]; then
    red "FAILED: $ERRORS error(s), $WARNINGS warning(s)"
    exit 1
fi
if [ "$WARNINGS" -gt 0 ]; then
    yellow "PASSED with $WARNINGS warning(s)"
    exit 0
fi
green "PASSED: profile is internally consistent"
exit 0
