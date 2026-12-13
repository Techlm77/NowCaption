#!/bin/sh
# /usr/bin/nowcaption from the RPM package (Fedora, openSUSE). The app is in /usr/share/nowcaption
# (as in the Flatpak's /app/share/nowcaption) and its own copy of sherpa-onnx, the speech engine
# with ONNX Runtime inside, is in @LIBDIR@/nowcaption/vendor (the spec fills in @LIBDIR@): both are
# on PYTHONPATH for NowCaption alone, so nothing goes into the system's site-packages.
# NowCaption's launch.py loads gtk4-layer-shell itself.
export PYTHONPATH=/usr/share/nowcaption:@LIBDIR@/nowcaption/vendor${PYTHONPATH:+:$PYTHONPATH}
# python -m would otherwise put the folder NowCaption was started from first on its path.
export PYTHONSAFEPATH=1
exec /usr/bin/python3 -m nowcaption "$@"
