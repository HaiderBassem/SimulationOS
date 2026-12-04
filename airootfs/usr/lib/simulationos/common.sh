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

# simos_get KEY DEFAULT - read a setting (user file beats system file).
simos_get() {
    local key="$1" def="${2-}" file line val=""
    for file in /etc/xdg/simulationos/simos.conf "$SIMOS_CONFIG/simos.conf"; do
        [ -r "$file" ] || continue
        while IFS= read -r line; do
            case "$line" in
                "$key="*) val="${line#*=}" ;;
            esac
        done < "$file"
    done
    val="${val%\"}"; val="${val#\"}"
    printf '%s' "${val:-$def}"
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
# An on-screen indicator drawn by mako: it REPLACES the previous one with
# the same TAG instead of stacking, and shows a bar when PERCENT is given.
# Replacement uses only the x-canonical-private-synchronous hint: combining
# it with --replace-id crashes mako 1.11 (double free).
simos_osd() {
    local tag="$1" icon="$2" title="$3" pct="${4-}" args
    args=(-a SimulationOS-OSD -u low -t 1400 -i "$icon"
          -h string:x-canonical-private-synchronous:"simos-$tag")
    [ -n "$pct" ] && args+=(-h "int:value:$pct")
    notify-send "${args[@]}" "$title" 2>/dev/null || true
}

# Signal Waybar custom modules that use "signal": N to refresh now.
simos_waybar_refresh() { pkill -RTMIN+"${1:-8}" -x waybar 2>/dev/null || true; }

# Run a Lua snippet in the running Hyprland.
simos_hl() { hyprctl eval "$1" >/dev/null 2>&1; }
