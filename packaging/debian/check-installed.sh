#!/bin/sh
# Checks the installed nowcaption package without a display, audio devices or the network, as
# .github/workflows/apt-repo.yml does after installing it on each release:
#
#   sudo packaging/debian/check-installed.sh SOURCE
#
# SOURCE is a checkout of NowCaption (for tests/fixtures and packaging/arch/smoke-test.py). As a user
# of its own (nowcaption-check, made if needed) with the PYTHONPATH /usr/bin/nowcaption sets, the
# smoke test captions two clips and loads every library; then `nowcaption --help`, dpkg --verify,
# the bytecode the postinst made, sherpa-onnx's binding on the system's libasound, and
# gtk4-layer-shell installed wherever the system has it (it is only recommended).
set -eu
src=$(cd "$1" && pwd)
version=$(dpkg-query -W -f '${Version}' nowcaption)
user=nowcaption-check
id -u "$user" >/dev/null 2>&1 || useradd -m "$user"

if apt-cache policy gir1.2-gtk4layershell-1.0 | grep -q 'Candidate: [0-9]'; then
    dpkg-query -W -f '${Status}\n' gir1.2-gtk4layershell-1.0 | grep -q ' installed$'
    optional=
else
    echo "This system has no gtk4-layer-shell: the captions float"
    optional=--layer-shell-optional
fi
cd /tmp
# shellcheck disable=SC2016,SC2086 # the inner shell expands; $optional is empty or one option
runuser -u "$user" -- sh -c 'eval "$(grep -E "^export PYTHON(PATH|SAFEPATH)=" /usr/bin/nowcaption)" &&
    exec /usr/bin/python3 "$@"' sh "$src/packaging/arch/smoke-test.py" "$src/tests/fixtures" \
    --version "${version%-*}" --app /usr/share/nowcaption --vendor /usr/lib/nowcaption/vendor \
    --models /usr/share/nowcaption/models $optional
runuser -u "$user" -- nowcaption --help | grep -q -- '--transcript'
dpkg --verify nowcaption
abi=$(python3 -c 'import sys; print(f"cpython-{sys.version_info[0]}{sys.version_info[1]}")')
test -f "/usr/share/nowcaption/nowcaption/__pycache__/__init__.$abi.pyc"
binding=$(ls /usr/lib/nowcaption/vendor/sherpa_onnx/lib/_sherpa_onnx."$abi"-*.so)
ldd "$binding" | grep -q 'libasound\.so\.2 => /'
if ldd "$binding" | grep 'not found'; then exit 1; fi
echo "nowcaption $version: all checks passed"
