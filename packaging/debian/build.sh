#!/bin/sh
# Build NowCaption's Debian package from a NowCaption release:
#
#   packaging/debian/build.sh SOURCE VERSION REVISION
#
# SOURCE is NowCaption's source at the tag vVERSION (a clean checkout: this adds debian/ to it).
# Downloads what packaging/debian/downloads.txt lists for this architecture (amd64 or arm64)
# into SOURCE/debian/downloads, checks each against its sha256, writes debian/changelog for
# VERSION-REVISION and runs dpkg-buildpackage, which also runs the tests (debian/rules). The
# package is left next to SOURCE, as nowcaption_VERSION-REVISION_ARCH.deb, then lintian checks it.
# Needs the Build-Depends in debian/control (apt-get build-dep SOURCE), curl and lintian; runs as
# any user. CACHE=folder: look for the downloads there first, and keep them there.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
[ $# = 3 ] || { echo "Usage: $0 SOURCE VERSION REVISION" >&2; exit 2; }
src=$(cd "$1" && pwd) version=$2 revision=$3
case $version in *[!0-9.]* | '' | .* | *.) echo "Version '$version' is not numbers and dots" >&2; exit 2 ;; esac
case $revision in *[!0-9]* | '' | 0*) echo "Revision '$revision' is not a whole number from 1" >&2; exit 2 ;; esac
found=$(sed -n 's/^version = "\(.*\)"$/\1/p' "$src/pyproject.toml")
[ "$found" = "$version" ] || { echo "$src is NowCaption $found, not $version" >&2; exit 1; }
[ ! -e "$src/debian" ] || { echo "$src already has a debian folder: use a clean checkout" >&2; exit 1; }
arch=$(dpkg --print-architecture)

cp -R "$here/debian" "$src/debian"
cp "$here/nowcaption.sh" "$src/debian/nowcaption.sh"
cp "$here/../arch/smoke-test.py" "$src/debian/smoke-test.py"
mkdir "$src/debian/downloads"
grep -E "^(all|$arch) " "$here/downloads.txt" | while read -r _ sha url name; do
    name=${name:-${url##*/}}
    file=$src/debian/downloads/$name
    if [ -n "${CACHE:-}" ] && [ -f "$CACHE/$name" ]; then cp "$CACHE/$name" "$file"; fi
    if ! echo "$sha  $file" | sha256sum -c --quiet - 2>/dev/null; then
        echo "Downloading $url"
        curl -fsSL --retry 3 -o "$file" "$url"
        echo "$sha  $file" | sha256sum -c --quiet -
    fi
    if [ -n "${CACHE:-}" ] && [ ! -f "$CACHE/$name" ]; then mkdir -p "$CACHE" && cp "$file" "$CACHE/"; fi
done

# The release's own date, so building it again gives the same files
if [ -z "${SOURCE_DATE_EPOCH:-}" ]; then
    SOURCE_DATE_EPOCH=$(git -C "$src" log -1 --format=%ct 2>/dev/null || date +%s)
fi
export SOURCE_DATE_EPOCH
cat > "$src/debian/changelog" <<EOF
nowcaption ($version-$revision) stable; urgency=medium

  * NowCaption $version. What is new:
    https://github.com/Techlm77/NowCaption/releases/tag/v$version

 -- Techlm77 <69091432+Techlm77@users.noreply.github.com>  $(LC_ALL=C date -u -R -d "@$SOURCE_DATE_EPOCH")
EOF

cd "$src"
dpkg-buildpackage --build=any --no-sign
deb=../nowcaption_${version}-${revision}_$arch.deb
dpkg-deb --info "$deb"
lintian --fail-on error --display-info "$deb"
