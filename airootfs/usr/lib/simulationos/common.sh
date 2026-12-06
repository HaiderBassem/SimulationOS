# shellcheck shell=bash
# SimulationOS - shared helpers for the simos-* commands.
# Source it:   . /usr/lib/simulationos/common.sh
#
# Settings live in one plain KEY=value file per user, with system defaults:
#   /etc/xdg/simulationos/simos.conf      (shipped defaults)
#   ~/.config/simulationos/simos.conf     (the user's overrides; wins)

SIMOS_CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/simulationos"
SIMOS_STATE="${XDG_STATE_HOME:-$HOME/.local/state}/simulationos"
SIMOS_RUNTIME="${XDG_RUNTIME_DIR:-/tmp}/simulationos"
mkdir -p "$SIMOS_CONFIG" "$SIMOS_STATE" "$SIMOS_RUNTIME" 2>/dev/null

simos_has() { command -v "$1" >/dev/null 2>&1; }

# Messages in the user's language: GNU gettext, domain "simulationos"
# (docs/translating.md). In a command:
#     "$(gettext "Battery")"   "$(eval_gettext "Install \$n updates")"
#     "$(eval_ngettext "\$n update" "\$n updates" "$n")"
# Variables are written \$name so a translation can move them and msgfmt can
# check it kept them. gettext.sh comes with gettext, which base requires; if
# it is ever missing, the English text is shown with its variables filled in.
export TEXTDOMAIN=simulationos
export TEXTDOMAINDIR="${SIMOS_LOCALEDIR:-/usr/share/locale}"
if ! . gettext.sh 2>/dev/null; then
    gettext() { printf '%s' "$1"; }
    eval_gettext() {
        local in="$1" out="" v
        while [[ $in =~ ^([^\$]*)\$([A-Za-z_][A-Za-z0-9_]*)(.*)$ ]]; do
            out+="${BASH_REMATCH[1]}"; v="${BASH_REMATCH[2]}"; out+="${!v-}"; in="${BASH_REMATCH[3]}"
        done
        printf '%s' "$out$in"
    }
    eval_ngettext() { if [ "$3" = 1 ]; then eval_gettext "$1"; else eval_gettext "$2"; fi; }
fi

# simos_get KEY DEFAULT - read a setting: yours if valid, else the system
# default if valid, else DEFAULT. Valid means what the schema says
# (/usr/lib/simulationos/simos/config.py, exported for the shell as
# simos.conf.schema), so a typo in your file never breaks a command;
# `simos config check` says what was wrong.
SIMOS_SYSTEM_CONF="${SIMOS_SYSTEM_CONF:-/etc/xdg/simulationos/simos.conf}"
SIMOS_SCHEMA="${SIMOS_SCHEMA:-/usr/lib/simulationos/simos.conf.schema}"
simos_get() {
    local key="$1" def="${2-}" line sys="" usr=""
    if [ -r "$SIMOS_SYSTEM_CONF" ]; then
        while IFS= read -r line; do
            case "$line" in "$key="*) sys="${line#*=}" ;; esac
        done < "$SIMOS_SYSTEM_CONF"
    fi
    if [ -r "$SIMOS_CONFIG/simos.conf" ]; then
        while IFS= read -r line; do
            case "$line" in "$key="*) usr="${line#*=}" ;; esac
        done < "$SIMOS_CONFIG/simos.conf"
    fi
    _simos_trim usr; _simos_trim sys
    if [ -n "$usr" ] && _simos_valid "$key" "$usr"; then printf '%s' "$usr"
    elif [ -n "$sys" ] && _simos_valid "$key" "$sys"; then printf '%s' "$sys"
    else printf '%s' "$def"
    fi
}

# _simos_trim VAR - in place, without a subshell: spaces around the value and
# one pair of double quotes are not part of it.
_simos_trim() {
    local _t="${!1}"
    _t="${_t#"${_t%%[![:space:]]*}"}"; _t="${_t%"${_t##*[![:space:]]}"}"
    _t="${_t%\"}"; _t="${_t#\"}"
    printf -v "$1" '%s' "$_t"
}

# _simos_valid KEY VALUE - does VALUE satisfy KEY's schema line? Keys the
# schema does not know, or a missing schema, count as valid. Numbers with a
# fraction are checked for form only (bash has no floating point).
_simos_valid() {
    local key="$1" v="$2" k kind _def lo hi ch pat n c
    [ -r "$SIMOS_SCHEMA" ] || return 0
    while IFS=';' read -r k kind _def lo hi ch pat; do
        [ "$k" = "$key" ] || continue
        case "$kind" in
            bool)   [ "$v" = 0 ] || [ "$v" = 1 ]; return ;;
            int)    [[ $v =~ ^-?[0-9]{1,9}$ ]] || return 1
                    n=$((10#${v#-})); [ "${v:0:1}" = - ] && n=$((-n))
                    { [ -z "$lo" ] || [ "$n" -ge "$lo" ]; } && { [ -z "$hi" ] || [ "$n" -le "$hi" ]; }
                    return ;;
            float)  [[ $v =~ ^-?[0-9]+(\.[0-9]+)?$ ]]; return ;;
            choice) local IFS='|'
                    for c in $ch; do [ "$v" = "$c" ] && return 0; done
                    return 1 ;;
            *)      [ -z "$pat" ] || [[ $v =~ ^($pat)$ ]]; return ;;
        esac
    done < "$SIMOS_SCHEMA"
    return 0
}

# simos_set KEY VALUE - persist a user setting.
simos_set() {
    local file="$SIMOS_CONFIG/simos.conf" tmp
    tmp="$(mktemp "$SIMOS_CONFIG/.simos.conf.XXXXXX")"
    [ -f "$file" ] && grep -v "^$1=" "$file" > "$tmp"
    printf '%s=%s\n' "$1" "$2" >> "$tmp"
    mv -f "$tmp" "$file"
}

# simos_notify [-u urgency] [-i icon] TITLE [BODY]
simos_notify() {
    local urgency=normal icon=simulationos
    while [ $# -gt 0 ]; do
        case "$1" in
            -u) urgency="$2"; shift 2 ;;
            -i) icon="$2"; shift 2 ;;
            *) break ;;
        esac
    done
    if simos_has notify-send; then
        notify-send -a SimulationOS -u "$urgency" -i "$icon" "$1" "${2-}"
    else
        printf '%s: %s\n' "$1" "${2-}" >&2
    fi
}

# simos_osd TAG ICON TITLE [PERCENT]
# A short on-screen indicator: it REPLACES the previous one with the same TAG
# instead of stacking (x-canonical-private-synchronous), shows a bar when
# PERCENT is given, never lands in the notification center (transient, and
# the SimulationOS-OSD rule in swaync/config.json), and still shows during
# Do Not Disturb because it answers a key you just pressed.
simos_osd() {
    local tag="$1" icon="$2" title="$3" pct="${4-}" args
    args=(-a SimulationOS-OSD -u low -t 1400 -e -i "$icon"
          -h string:x-canonical-private-synchronous:"simos-$tag"
          -h int:SWAYNC_BYPASS_DND:1)
    [ -n "$pct" ] && args+=(-h "int:value:$pct")
    notify-send "${args[@]}" "$title" 2>/dev/null || true
}

# simos_dnd on|off - Do Not Disturb in the notification center.
simos_dnd() {
    simos_has swaync-client || return 0
    case "$1" in
        on)  swaync-client -dn -sw >/dev/null 2>&1 ;;
        off) swaync-client -df -sw >/dev/null 2>&1 ;;
    esac
}

# Signal Waybar custom modules that use "signal": N to refresh now.
simos_waybar_refresh() { pkill -RTMIN+"${1:-8}" -x waybar 2>/dev/null || true; }

# Run a Lua snippet in the running Hyprland.
simos_hl() { hyprctl eval "$1" >/dev/null 2>&1; }
