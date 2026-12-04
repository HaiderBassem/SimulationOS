# shellcheck shell=sh
# SimulationOS: on hybrid-graphics laptops, run the desktop on the GPU that
# drives the built-in screen, so the NVIDIA GPU can stay powered off until a
# game or app asks for it (Super+Shift+D, or "simos-gpu run APP").
#
# Hyprland (Aquamarine) reads AQ_DRM_DEVICES at startup; SDDM sources this
# file for every login shell, fish included. Card numbers can change between
# boots, so the list is worked out at each login. Set AQ_DRM_DEVICES
# yourself (e.g. in ~/.profile) to override.
if [ -z "${AQ_DRM_DEVICES:-}" ]; then
    _simos_main='' _simos_nv='' _simos_nv_out=''
    for _simos_c in /sys/class/drm/card[0-9] /sys/class/drm/card[0-9][0-9]; do
        [ -e "$_simos_c/device/vendor" ] || continue
        _simos_n="${_simos_c##*/}"
        if [ "$(cat "$_simos_c/device/vendor")" = 0x10de ]; then
            _simos_nv="/dev/dri/$_simos_n"
            for _simos_o in "$_simos_c/$_simos_n"-*; do [ -e "$_simos_o" ] && _simos_nv_out=1; done
        elif [ -z "$_simos_main" ] || [ -e "$_simos_c/$_simos_n-eDP-1" ]; then
            _simos_main="/dev/dri/$_simos_n"
        fi
    done
    if [ -n "$_simos_nv" ] && [ -n "$_simos_main" ]; then
        # NVIDIA with its own outputs (e.g. HDMI wired to it): keep it, second.
        if [ -n "$_simos_nv_out" ]; then export AQ_DRM_DEVICES="$_simos_main:$_simos_nv"
        else export AQ_DRM_DEVICES="$_simos_main"; fi
    fi
    unset _simos_main _simos_nv _simos_nv_out _simos_c _simos_n _simos_o
fi
