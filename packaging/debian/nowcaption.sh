#!/bin/sh
# /usr/bin/nowcaption from NowCaption's Debian package. The app is in /usr/share/nowcaption (as in
# the Flatpak's /app/share/nowcaption) and its own copy of sherpa-onnx, the speech engine with ONNX
# Runtime inside, is in /usr/lib/nowcaption/vendor: both are on PYTHONPATH for NowCaption alone, so
# nothing goes into the system's Python. NowCaption's launch.py loads gtk4-layer-shell itself.
export PYTHONPATH=/usr/share/nowcaption:/usr/lib/nowcaption/vendor${PYTHONPATH:+:$PYTHONPATH}
# python -m would otherwise put the folder NowCaption was started from first on its path.
export PYTHONSAFEPATH=1
exec /usr/bin/python3 -m nowcaption "$@"
