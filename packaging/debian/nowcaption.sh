#!/bin/sh
# /usr/bin/nowcaption from NowCaption's Debian package. The app is in /usr/share/nowcaption (as in
# the Flatpak's /app/share/nowcaption) and its own copy of sherpa-onnx, the speech engine with ONNX
# Runtime inside, is in /usr/lib/nowcaption/vendor: both are on PYTHONPATH for NowCaption alone, so
# nothing goes into the system's Python.
export PYTHONPATH=/usr/share/nowcaption:/usr/lib/nowcaption/vendor${PYTHONPATH:+:$PYTHONPATH}
# python -m would otherwise put the folder NowCaption was started from first on its path.
export PYTHONSAFEPATH=1

# gtk4-layer-shell docks the captions on Wayland desktops that have layer shell (KDE Plasma, COSMIC,
# Sway, Hyprland, ...). Where the system has its own (Debian 13, Ubuntu 26.04), NowCaption's
# launch.py finds it and preloads it, as everywhere else. Where it has none (Ubuntu 24.04 and the
# systems built on it), NowCaption's own copy in /usr/lib/nowcaption/gtk4-layer-shell is used, the
# way the AppImage uses its bundled one: preloaded here (it must load before libwayland-client),
# with its typelib on GI_TYPELIB_PATH, and launch.py takes it out of LD_PRELOAD again
# (NOWCAPTION_REEXEC, NOWCAPTION_HOST_LD_PRELOAD) so programs started from NowCaption do not load it.
own=/usr/lib/nowcaption/gtk4-layer-shell
system_has_layer_shell() {  # where launch.py looks: ldconfig's cache, then these folders
    /sbin/ldconfig -p 2>/dev/null | grep -q 'libgtk4-layer-shell\.so\.0 ' && return 0
    for dir in /usr/lib /usr/local/lib /usr/lib64 /usr/lib/x86_64-linux-gnu /usr/lib/aarch64-linux-gnu; do
        [ -e "$dir/libgtk4-layer-shell.so.0" ] && return 0
    done
    return 1
}
if [ -n "${WAYLAND_DISPLAY:-}" ] && [ -e "$own/libgtk4-layer-shell.so.0" ]; then
    case ${LD_PRELOAD:-} in
        *layer-shell*) ;;  # preloaded already: launch.py leaves it so
        *)
            if ! system_has_layer_shell; then
                export NOWCAPTION_REEXEC=1 NOWCAPTION_HOST_LD_PRELOAD="${LD_PRELOAD:-}"
                export LD_PRELOAD="$own/libgtk4-layer-shell.so.0${LD_PRELOAD:+ $LD_PRELOAD}"
                export GI_TYPELIB_PATH="$own/girepository-1.0${GI_TYPELIB_PATH:+:$GI_TYPELIB_PATH}"
            fi ;;
    esac
fi
exec /usr/bin/python3 -m nowcaption "$@"
