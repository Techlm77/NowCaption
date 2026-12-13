#!/bin/sh
# Checks the installed nowcaption package without a display, audio devices or the network, as
# .github/workflows/apt-repo.yml does after installing it on each release:
#
#   sudo packaging/debian/check-installed.sh SOURCE
#
# SOURCE is a checkout of NowCaption (for tests/fixtures, packaging/arch/smoke-test.py and
# packaging/debian/check-layer-shell.py). As a user of its own (nowcaption-check, made if needed),
# through a copy of /usr/bin/nowcaption that runs a script in place of the app, so with the
# launcher's own environment, and with WAYLAND_DISPLAY set as on Wayland (nothing connects): the
# smoke test captions two clips and loads every library, gtk4-layer-shell included, and
# check-layer-shell.py checks that the system's gtk4-layer-shell is the one used where the system
# has it (it is recommended), NowCaption's own where it has none. Then `nowcaption --help`,
# dpkg --verify, the bytecode the postinst made, and sherpa-onnx's binding on the system's libasound.
set -eu
src=$(cd "$1" && pwd)
version=$(dpkg-query -W -f '${Version}' nowcaption)
user=nowcaption-check
id -u "$user" >/dev/null 2>&1 || useradd -m "$user"

if apt-cache policy gir1.2-gtk4layershell-1.0 | grep -q 'Candidate: [0-9]'; then
    dpkg-query -W -f '${Status}\n' gir1.2-gtk4layershell-1.0 | grep -q ' installed$'
    expect=system
else
    echo "This system has no gtk4-layer-shell: NowCaption's own is used"
    expect=own
fi
launcher=$(mktemp)
# shellcheck disable=SC2016 # the launcher's own line, $@ and all
sed 's|^exec /usr/bin/python3 -m nowcaption "\$@"$|exec /usr/bin/python3 "$@"|' /usr/bin/nowcaption > "$launcher"
grep -q '^exec /usr/bin/python3 "\$@"$' "$launcher"
chmod 755 "$launcher"
as_launched() { runuser -u "$user" -- env WAYLAND_DISPLAY=nowcaption-check-none sh "$launcher" "$@"; }
cd /tmp
as_launched "$src/packaging/arch/smoke-test.py" "$src/tests/fixtures" --version "${version%-*}" \
    --app /usr/share/nowcaption --vendor /usr/lib/nowcaption/vendor --models /usr/share/nowcaption/models
as_launched "$src/packaging/debian/check-layer-shell.py" --expect "$expect"
rm -f "$launcher"
runuser -u "$user" -- nowcaption --help | grep -q -- '--transcript'
dpkg --verify nowcaption
abi=$(python3 -c 'import sys; print(f"cpython-{sys.version_info[0]}{sys.version_info[1]}")')
test -f "/usr/share/nowcaption/nowcaption/__pycache__/__init__.$abi.pyc"
binding=$(ls /usr/lib/nowcaption/vendor/sherpa_onnx/lib/_sherpa_onnx."$abi"-*.so)
ldd "$binding" | grep -q 'libasound\.so\.2 => /'
if ldd "$binding" | grep 'not found'; then exit 1; fi
if ldd /usr/lib/nowcaption/gtk4-layer-shell/libgtk4-layer-shell.so.0 | grep 'not found'; then exit 1; fi
echo "nowcaption $version: all checks passed"
