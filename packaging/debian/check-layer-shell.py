#!/usr/bin/env python3
"""Which gtk4-layer-shell NowCaption gets on Wayland: run by check-installed.sh through a copy of
/usr/bin/nowcaption with this script in place of the app, and WAYLAND_DISPLAY set (no compositor
is needed: nothing connects).

    check-layer-shell.py --expect system|own

system: the launcher leaves gtk4-layer-shell to launch.py (Debian 13, Ubuntu 26.04), and the
system's library and typelib load. own: the launcher preloads NowCaption's own copy from
/usr/lib/nowcaption/gtk4-layer-shell with its typelib (Ubuntu 24.04), and launch.py takes it out
of LD_PRELOAD again for the programs NowCaption starts, without starting itself again.
"""
import argparse
import os
import sys
from pathlib import Path

OWN = '/usr/lib/nowcaption/gtk4-layer-shell'


def check(ok, message):
    print(('ok    ' if ok else 'FAIL  ') + message)
    if not ok:
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--expect', choices=('system', 'own'), required=True)
    expect = parser.parse_args().expect
    preload = os.environ.get('LD_PRELOAD', '')
    typelib_path = os.environ.get('GI_TYPELIB_PATH', '')
    check(bool(os.environ.get('WAYLAND_DISPLAY')), 'run with WAYLAND_DISPLAY set, as on Wayland')
    if expect == 'own':
        check(preload.split()[:1] == [f'{OWN}/libgtk4-layer-shell.so.0'], f'the launcher preloads {OWN}')
        check(typelib_path.split(':')[0] == f'{OWN}/girepository-1.0', 'and puts its typelib first')
        check(os.environ.get('NOWCAPTION_REEXEC') == '1', 'and tells launch.py it is preloaded')
        from nowcaption import launch
        launch.preload_layer_shell()  # would start NowCaption again if it had not been told
        check('layer-shell' not in os.environ.get('LD_PRELOAD', ''),
              'launch.py takes it out of LD_PRELOAD for the programs NowCaption starts')
    else:
        check(OWN not in preload and OWN not in typelib_path and 'NOWCAPTION_REEXEC' not in os.environ,
              "the launcher leaves gtk4-layer-shell to launch.py and the system's copy")

    import gi
    gi.require_version('Gtk', '4.0')
    gi.require_version('Gtk4LayerShell', '1.0')
    from gi.repository import Gtk4LayerShell
    version = '.'.join(str(f()) for f in (Gtk4LayerShell.get_major_version, Gtk4LayerShell.get_minor_version,
                                          Gtk4LayerShell.get_micro_version))
    typelib = gi.Repository.get_default().get_typelib_path('Gtk4LayerShell')
    loaded = sorted({line.split()[-1] for line in Path('/proc/self/maps').read_text().splitlines()
                     if 'libgtk4-layer-shell' in line})
    print(f'      gtk4-layer-shell {version}: typelib {typelib}, library {", ".join(loaded)}')
    check(len(loaded) == 1, 'one copy of the library is loaded')
    mine = typelib.startswith(OWN + '/') and loaded[0].startswith(OWN + '/')
    theirs = not typelib.startswith(OWN + '/') and not loaded[0].startswith(OWN + '/')
    check(mine if expect == 'own' else theirs, f'{"NowCaption" if expect == "own" else "the system"}\'s '
          'library and typelib are the ones that load')
    print('PASS')


if __name__ == '__main__':
    main()
