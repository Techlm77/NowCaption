#!/bin/sh
# Build and install the Flatpak for the current user from this checkout.
#   tools/build-flatpak.sh [--bundle FILE]   with --bundle, write a single-file bundle instead of installing
# Needs: flatpak, and once: flatpak install --user flathub org.flatpak.Builder org.gnome.Sdk//51 org.gnome.Platform//51
# If dist/ holds a model archive (before it is uploaded to a GitHub release), that file is used:
# the speech model's, or the sound model's (tools/export-sound-model.py).
set -eu
cd "$(dirname "$0")/.."
bundle=
if [ "${1:-}" = --bundle ]; then bundle=${2:?--bundle needs a file name}; fi
manifest=io.github.Techlm77.NowCaption.yml
local_archive() {  # archive-glob release-pattern: point the manifest at the archive in dist/, if there is one
    if ls dist/$1 >/dev/null 2>&1; then
        archive=$(ls dist/$1 | head -1)
        sed "s|url: https://github.com/Techlm77/NowCaption/releases/download/$2/.*|path: $archive|" \
            $manifest > .local-manifest.yml.new
        mv .local-manifest.yml.new .local-manifest.yml
        manifest=.local-manifest.yml
    fi
}
local_archive 'nowcaption-fastconformer-*.tar.bz2' 'models-v[0-9]*'
local_archive 'nowcaption-sound-*.tar.bz2' 'models-sound-v[0-9]*'
if command -v flatpak-builder >/dev/null; then
    builder=flatpak-builder
else  # the Flathub-packaged builder; give it the real user installation
    builder="flatpak run --env=FLATPAK_USER_DIR=$HOME/.local/share/flatpak --command=flatpak-builder org.flatpak.Builder"
fi
$builder --user --force-clean --repo=repo build-dir "$manifest"
if [ -n "$bundle" ]; then
    flatpak build-bundle repo "$bundle" io.github.Techlm77.NowCaption
    echo "Bundle: $bundle"
    exit 0
fi
# Install with this system's flatpak, not the builder's: an app the sandboxed builder installs
# gets a menu entry that runs its private /app/bin/flatpak, which does not exist outside it.
flatpak --user remote-add --if-not-exists --no-gpg-verify nowcaption-local "$PWD/repo"
flatpak --user install -y --noninteractive --reinstall nowcaption-local io.github.Techlm77.NowCaption
echo "Installed. Start NowCaption from the app menu, or: flatpak run io.github.Techlm77.NowCaption"
