# NowCaption's own RPM repositories for Fedora and openSUSE Tumbleweed (not official Fedora or
# openSUSE packages). Built from a release tag and signed by .github/workflows/rpm-repo.yml, which
# sets Version and Release (from the tag) and the %%changelog entry; see README.md here. The speech
# engine, sherpa-onnx, is the same pinned build as in the Flatpak, the AppImage and the pacman
# package (2.0.1: 2.0.4 makes quiet English worse), kept private to NowCaption.
#
# One build serves every Fedora release whose Python is in %%pythons (and one every Tumbleweed
# snapshot): sherpa-onnx's binding and NowCaption's bytecode are included for each of them, so a
# Fedora upgrade or Tumbleweed's move to a newer Python needs no new build.

Name:           nowcaption
Version:        1.2.39
Release:        1%{?dist}
Summary:        On-device live captions for desktop audio, one app or the microphone
# NowCaption (MIT), the speech model (CC-BY-4.0), sherpa-onnx, the punctuation and sound models and
# OpenCC's tables for Traditional Chinese (Apache-2.0), the fonts (OFL-1.1), ONNX Runtime (MIT), and inside
# sherpa-onnx's wheel a copy of alsa-lib (LGPL-2.1-or-later), Eigen (MPL-2.0) and small libraries
# (MIT, BSD-2-Clause, BSD-3-Clause): see THIRD-PARTY-NOTICES.txt.
License:        MIT AND Apache-2.0 AND BSD-2-Clause AND BSD-3-Clause AND CC-BY-4.0 AND LGPL-2.1-or-later AND MPL-2.0 AND OFL-1.1
URL:            https://github.com/Techlm77/NowCaption
# sherpa-onnx's upstream builds exist for these two
ExclusiveArch:  x86_64 aarch64

# The Python versions sherpa-onnx's binding and the bytecode are included for: the python3 of
# every supported Fedora release (44: 3.14, 45: 3.15), or Tumbleweed's python3 and the next two
# (Tumbleweed ships them already, and its python3 moves to them in time). Oldest first; the
# workflow checks every week that each distribution's python3 is still among them.
%global pythons_fedora 3.14 3.15
%global pythons_opensuse 3.13 3.14 3.15
%if 0%{?suse_version}
%global pythons %{pythons_opensuse}
%else
%global pythons %{pythons_fedora}
%endif
# python3 must be one of them: from the first to before the next minor version after the last
%global python_min %{lua: print((rpm.expand("%{pythons}"):match("^%S+")))}
%global python_max %{lua: local x, y = rpm.expand("%{pythons}"):match("(%d+)%.(%d+)%s*$"); print(x .. "." .. (y + 1))}

%global sherpa 2.0.1
# The ONNX Runtime inside sherpa-onnx 2.0.1
%global ort 1.28.2
%global pypi https://files.pythonhosted.org/packages
%global wheel_tag manylinux2014
%global vendor %{_libdir}/%{name}/vendor

Source0:        %{url}/archive/v%{version}/NowCaption-%{version}.tar.gz
Source1:        %{url}/releases/download/models-v4/nowcaption-fastconformer-en-80ms-cc-by-v4.tar.bz2
Source2:        https://github.com/k2-fsa/sherpa-onnx/releases/download/punctuation-models/sherpa-onnx-online-punct-en-2024-08-06.tar.bz2
Source3:        %{url}/releases/download/models-sound-v2/nowcaption-sound-ced-tiny-v2.tar.bz2
Source4:        https://raw.githubusercontent.com/microsoft/onnxruntime/v%{ort}/LICENSE#/onnxruntime-%{ort}-LICENSE
Source5:        https://raw.githubusercontent.com/microsoft/onnxruntime/v%{ort}/ThirdPartyNotices.txt#/onnxruntime-%{ort}-ThirdPartyNotices.txt
Source6:        nowcaption.sh
# sherpa-onnx's wheels from PyPI, for both architectures (a source package holds them all; %%prep
# takes this machine's): the core libraries, and the binding for each Python in %%pythons
Source10:       %{pypi}/py3/s/sherpa-onnx-core/sherpa_onnx_core-%{sherpa}-py3-none-%{wheel_tag}_x86_64.whl
Source11:       %{pypi}/cp313/s/sherpa-onnx/sherpa_onnx-%{sherpa}-cp313-cp313-%{wheel_tag}_x86_64.manylinux_2_17_x86_64.whl
Source12:       %{pypi}/cp314/s/sherpa-onnx/sherpa_onnx-%{sherpa}-cp314-cp314-%{wheel_tag}_x86_64.manylinux_2_17_x86_64.whl
Source13:       %{pypi}/cp315/s/sherpa-onnx/sherpa_onnx-%{sherpa}-cp315-cp315-%{wheel_tag}_x86_64.manylinux_2_17_x86_64.whl
Source20:       %{pypi}/py3/s/sherpa-onnx-core/sherpa_onnx_core-%{sherpa}-py3-none-%{wheel_tag}_aarch64.whl
Source21:       %{pypi}/cp313/s/sherpa-onnx/sherpa_onnx-%{sherpa}-cp313-cp313-%{wheel_tag}_aarch64.manylinux_2_17_aarch64.whl
Source22:       %{pypi}/cp314/s/sherpa-onnx/sherpa_onnx-%{sherpa}-cp314-cp314-%{wheel_tag}_aarch64.manylinux_2_17_aarch64.whl
Source23:       %{pypi}/cp315/s/sherpa-onnx/sherpa_onnx-%{sherpa}-cp315-cp315-%{wheel_tag}_aarch64.manylinux_2_17_aarch64.whl

# The interpreters the bytecode is made with (one per Python in %%pythons), by file so that each
# distribution's package is found
%{lua: for v in string.gmatch(rpm.expand("%{pythons}"), "%S+") do print("BuildRequires:  /usr/bin/python" .. v .. "\n") end}
# %%check: NowCaption's tests and the smoke test load what the app loads at run time
BuildRequires:  desktop-file-utils
BuildRequires:  git-core
BuildRequires:  fontconfig
BuildRequires:  python3-numpy
%if 0%{?suse_version}
BuildRequires:  appstream-glib
BuildRequires:  gstreamer
BuildRequires:  gstreamer-plugins-base
BuildRequires:  gstreamer-plugins-good
BuildRequires:  libgtk4-layer-shell0
BuildRequires:  libpulse0
BuildRequires:  python3
BuildRequires:  python3-cairo
BuildRequires:  python3-gobject
BuildRequires:  python3-gobject-cairo
BuildRequires:  typelib(Adw) = 1
BuildRequires:  typelib(GLibUnix) = 2.0
BuildRequires:  typelib(GdkX11) = 4.0
BuildRequires:  typelib(Graphene) = 1.0
BuildRequires:  typelib(Gst) = 1.0
BuildRequires:  typelib(GstApp) = 1.0
BuildRequires:  typelib(Gtk) = 4.0
BuildRequires:  typelib(Gtk4LayerShell) = 1.0
BuildRequires:  typelib(Pango) = 1.0
BuildRequires:  typelib(PangoCairo) = 1.0
%else
BuildRequires:  glib2
BuildRequires:  graphene
BuildRequires:  gstreamer1
BuildRequires:  gstreamer1-plugins-base
BuildRequires:  gstreamer1-plugins-good
BuildRequires:  gtk4
BuildRequires:  gtk4-layer-shell
BuildRequires:  libadwaita
BuildRequires:  libappstream-glib
BuildRequires:  pango
BuildRequires:  pulseaudio-libs
BuildRequires:  python3-cairo
BuildRequires:  python3-gobject
%endif

# /usr/bin/nowcaption runs the system's python3: one this build has bytecode and a binding for
Requires:       python3 >= %{python_min}
Requires:       python3 < %{python_max}
Requires:       fontconfig
# The sound server captions are made from (PipeWire's pulse server, or PulseAudio)
Requires:       pulseaudio-daemon
Requires:       python3-cairo
Requires:       python3-gobject
Requires:       python3-numpy
%if 0%{?suse_version}
Requires:       gstreamer
Requires:       gstreamer-plugins-base
Requires:       gstreamer-plugins-good
# subtitles from files with AAC sound, such as most MP4s
Recommends:     gstreamer-plugins-libav
Requires:       libgtk4-layer-shell0
Requires:       libpulse0
Requires:       python3-gobject-cairo
Requires:       typelib(Adw) = 1
Requires:       typelib(GLibUnix) = 2.0
Requires:       typelib(GdkX11) = 4.0
Requires:       typelib(Graphene) = 1.0
Requires:       typelib(Gst) = 1.0
Requires:       typelib(GstApp) = 1.0
Requires:       typelib(Gtk) = 4.0
Requires:       typelib(Gtk4LayerShell) = 1.0
Requires:       typelib(Pango) = 1.0
Requires:       typelib(PangoCairo) = 1.0
%else
Requires:       glib2%{?_isa}
Requires:       graphene%{?_isa}
# Owns the icon's folders (on openSUSE GTK brings it, and rpmlint wants no requirement on it)
Requires:       hicolor-icon-theme
Requires:       gstreamer1%{?_isa}
# audioconvert, audioresample, appsink
Requires:       gstreamer1-plugins-base%{?_isa}
# pulsesrc
Requires:       gstreamer1-plugins-good%{?_isa}
Requires:       gtk4%{?_isa}
# captions docked or over other windows on Plasma, Hyprland, Sway, ...
Requires:       gtk4-layer-shell%{?_isa}
Requires:       libadwaita%{?_isa}
Requires:       pango%{?_isa}
# one app's sound, through ctypes
Requires:       pulseaudio-libs%{?_isa}
# subtitles from files with AAC sound, such as most MP4s
Recommends:     gstreamer1-plugin-libav%{?_isa}
%endif

# sherpa-onnx's libraries are upstream's builds, kept as they are: nothing to strip, no debug
# package, and no /usr/lib/.build-id links (another package with the same libraries would clash)
%global debug_package %{nil}
%global __strip /bin/true
%global __brp_strip %{nil}
%global __brp_strip_comment_note %{nil}
%global __brp_strip_lto %{nil}
%global __brp_strip_static_archive %{nil}
%global _build_id_links none
# Its libraries are NowCaption's alone: offered to nothing else, and found through its own RPATH
%global __provides_exclude_from ^%{_libdir}/%{name}/
%global __requires_exclude ^(libonnxruntime\\.so|libasound-[0-9a-f]+\\.so[.0-9]*)\\(

%description
NowCaption shows what is being said in videos, calls, streams and games, or
into your microphone, as live captions in a small window that floats over your
desktop or docks to one of its edges. Captions are made on your computer,
offline, by NowCaption's own speech model: no account, and audio never leaves
the computer. It adds punctuation and capital letters, can label sounds such as
[Laughter] and [Applause], keeps a transcript, and can download speech models
for other languages.

This package comes from NowCaption's own repository, signed with the same key
as its Flatpak repository. It includes its own copy of the speech engine and
the English speech, punctuation and sound models.

%prep
# A git repository of the release's files, as some of NowCaption's tests list them with git
%autosetup -S git -n NowCaption-%{version}

# Everything but the tagged source is pinned: the models' sums are those of the Flatpak manifest
# and tools/fetch-models.sh, the wheels' PyPI's (https://pypi.org/pypi/sherpa-onnx/<version>/json)
sha256sum --strict --quiet -c - <<EOF
caad3a84b9547a4ec4143b668cd1d17acf769ada00fa964d80781c124d1598ef  %{SOURCE1}
9f5e5a72c7d2829635bd074fce92b6bbd5b78da8a52e7ad8ed1be933f366b99d  %{SOURCE2}
0ede8210ee431b60ac59c52a948672b051ec674c86b511826d882e67fa2db382  %{SOURCE3}
2f07c72751aed99790b8a4869cf2311df85a860b22ded05fa22803587a48922c  %{SOURCE4}
0e07b95f3a8d6230037707c5c4a2b554d12c4cb67369669ac255635528ffcee2  %{SOURCE5}
f4ee0ab91c4ae596e0e49d7de32522a946295e038a652f1c1884d89014ee4ec2  %{SOURCE10}
a52606059a84495374bbd752c8de2b36d3f018cd715eddac559686b4e6868789  %{SOURCE11}
634b9dbdc7f789efa4a3273f8fb94ab0480c9cd5e5be0ca2d9a7f0f090c7da3d  %{SOURCE12}
12e5bbe8d724de633f9475e882cdb471515c74ea5a88ee7b299ee9080e72da09  %{SOURCE13}
4a855a5c89c89885111e4e9c570e5da1aed63373c031b757d8046792d95fe8fe  %{SOURCE20}
dae9c8972e2dfe1fcaccdc48f7465f0db2e4220f1f7b299b4c0970a5f46c66e2  %{SOURCE21}
3518c926609c2dea384cb0e032f5fc831c69528b7b5cff813487a9b917e9d0a7  %{SOURCE22}
10e8c97afcfbeb99170618052d8e970f7ee4c103cba5a595c53e746a3faa6c5b  %{SOURCE23}
EOF

# The models, as the Flatpak has them
mkdir models
for archive in %{SOURCE1} %{SOURCE2} %{SOURCE3}; do
  tar -xjf "$archive" -C models
done

# sherpa-onnx's wheels for this machine, unpacked together into one private folder (the bindings
# for each Python differ only in their file names), without what the Python binding does not use:
# the wheels' metadata (it would describe one wheel, not the folder), the sherpa-onnx-cli tool (it
# needs Python modules that are not installed), and the C and C++ API with its headers
mkdir vendor
%ifarch x86_64
wheels="%{SOURCE10} %{SOURCE11} %{SOURCE12} %{SOURCE13}"
%endif
%ifarch aarch64
wheels="%{SOURCE20} %{SOURCE21} %{SOURCE22} %{SOURCE23}"
%endif
for wheel in $wheels; do
  /usr/bin/python3 -I -m zipfile -e "$wheel" vendor
done
rm -rf vendor/*.dist-info vendor/sherpa_onnx/{include,cli.py,__main__.py,_info.py} \
  vendor/sherpa_onnx/lib/libsherpa-onnx-c{,xx}-api.so
for py in %{pythons}; do
  test -f "vendor/sherpa_onnx/lib/_sherpa_onnx.cpython-${py/./}-%{_arch}-linux-gnu.so" ||
    { echo "No sherpa-onnx binding for CPython $py among the wheels" >&2; exit 1; }
done

cp -p %{SOURCE4} onnxruntime-LICENSE
cp -p %{SOURCE5} onnxruntime-ThirdPartyNotices.txt
cp -p models/nowcaption-sound-ced-tiny-v2/LICENSE sound-model-LICENSE
cp -p data/fonts/OFL.txt NowCaptionSansSC-OFL.txt

%build
# Nothing to compile: NowCaption is Python, and sherpa-onnx comes built

%install
share=%{buildroot}%{_datadir}/%{name}
vendor=%{buildroot}%{vendor}
install -d "$share" "$vendor"
cp -R src/nowcaption "$share/"
cp -R vendor/. "$vendor/"
find "$share" "$vendor" -name __pycache__ -prune -exec rm -rf {} +
find "$share" "$vendor" -type d -exec chmod 755 {} +
find "$share" "$vendor" -type f -exec chmod 644 {} +
find "$vendor" -type f -name '*.so*' -exec chmod 755 {} +
# Bytecode for each Python in %%pythons, as the paths it is installed at, checked by hash (so the
# same for every build, and right whatever the files' times)
for py in %{pythons}; do
  /usr/bin/python$py -m compileall -q --invalidation-mode checked-hash -s %{buildroot} -p / \
    "$share/nowcaption" "$vendor/sherpa_onnx"
done

# The models, the files the app loads and their notices, as in the Flatpak
models=$share/models
model=nowcaption-fastconformer-en-80ms-cc-by-v4
install -Dpm644 -t "$models/$model" models/$model/{tokens.txt,{encoder,decoder,joiner}.int8.onnx,README.md}
model=sherpa-onnx-online-punct-en-2024-08-06
install -Dpm644 -t "$models/$model" models/$model/{model.int8.onnx,bpe.vocab,README.md}
model=nowcaption-sound-ced-tiny-v2
install -Dpm644 -t "$models/$model" \
  models/$model/{model.int8.onnx,class_labels_indices.csv,LICENSE,README.md}
install -Dpm644 -t "$share/fonts" data/fonts/NowCaptionSansSC.ttf data/fonts/NowCaptionSansJP.ttf data/fonts/NowCaptionSansDevanagari.ttf data/fonts/NowCaptionSansTC.ttf data/fonts/OFL.txt

install -d %{buildroot}%{_bindir}
sed 's|@LIBDIR@|%{_libdir}|g' %{SOURCE6} > %{buildroot}%{_bindir}/%{name}
chmod 755 %{buildroot}%{_bindir}/%{name}
install -Dpm644 -t %{buildroot}%{_datadir}/applications data/io.github.Techlm77.NowCaption.desktop
install -Dpm644 -t %{buildroot}%{_datadir}/kio/servicemenus data/kio/*.desktop
install -Dpm644 -t %{buildroot}%{_datadir}/metainfo data/io.github.Techlm77.NowCaption.metainfo.xml
install -Dpm644 -t %{buildroot}%{_datadir}/icons/hicolor/scalable/apps \
  data/icons/io.github.Techlm77.NowCaption.svg
# The manual page the Debian package has (from 1.2.13)
install -Dpm644 -t %{buildroot}%{_mandir}/man1 packaging/debian/debian/nowcaption.1

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/io.github.Techlm77.NowCaption.desktop
appstream-util validate-relax --nonet %{buildroot}%{_datadir}/metainfo/io.github.Techlm77.NowCaption.metainfo.xml
for py in %{pythons}; do
  test -n "$(find %{buildroot}%{_datadir}/%{name}/nowcaption -name "launch.cpython-${py/./}.pyc")" ||
    { echo "No bytecode for Python $py" >&2; exit 1; }
done
# NowCaption's core tests: the engine, the app's logic and its scripts, without a display, audio
# or the network
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 tests/run.py
# The installed files together (the app, its sherpa-onnx, the models and the font), with the
# launcher's PYTHONPATH and this system's python3: captions two clips
grep -q '^export PYTHONPATH=%{_datadir}/%{name}:%{vendor}\${PYTHONPATH' %{buildroot}%{_bindir}/%{name}
PYTHONDONTWRITEBYTECODE=1 PYTHONSAFEPATH=1 \
  PYTHONPATH=%{buildroot}%{_datadir}/%{name}:%{buildroot}%{vendor} \
  NOWCAPTION_MODELS=%{buildroot}%{_datadir}/%{name}/models \
  /usr/bin/python3 packaging/arch/smoke-test.py tests/fixtures --version %{version} \
  --app %{buildroot}%{_datadir}/%{name} --vendor %{buildroot}%{vendor} \
  --models %{buildroot}%{_datadir}/%{name}/models

%files
%license LICENSE MODEL-LICENSES.md THIRD-PARTY-NOTICES.txt NowCaptionSansSC-OFL.txt onnxruntime-LICENSE
%license onnxruntime-ThirdPartyNotices.txt sound-model-LICENSE
# docs/ has the guides the README links to (in releases after 1.2.38)
%doc README.md docs
%{_bindir}/%{name}
%{_mandir}/man1/%{name}.1*
%{_datadir}/%{name}/
%{_libdir}/%{name}/
%{_datadir}/applications/io.github.Techlm77.NowCaption.desktop
%dir %{_datadir}/kio
%dir %{_datadir}/kio/servicemenus
%{_datadir}/kio/servicemenus/io.github.Techlm77.NowCaption*.desktop
%dir %{_datadir}/metainfo
%{_datadir}/metainfo/io.github.Techlm77.NowCaption.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/io.github.Techlm77.NowCaption.svg

%changelog
* Thu Dec 31 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.39-1
- NowCaption 1.2.39: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.39

* Wed Dec 30 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.38-1
- NowCaption 1.2.38: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.38

* Wed Dec 30 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.37-1
- NowCaption 1.2.37: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.37

* Wed Dec 30 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.36-1
- NowCaption 1.2.36: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.36

* Wed Dec 30 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.35-1
- NowCaption 1.2.35: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.35

* Wed Dec 30 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.34-1
- NowCaption 1.2.34: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.34

* Mon Dec 28 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.33-1
- NowCaption 1.2.33: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.33

* Mon Dec 28 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.32-1
- NowCaption 1.2.32: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.32

* Sun Dec 27 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.31-1
- NowCaption 1.2.31: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.31

* Sat Dec 26 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.30-1
- NowCaption 1.2.30: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.30

* Sat Dec 26 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.29-1
- NowCaption 1.2.29: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.29

* Wed Dec 23 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.28-1
- NowCaption 1.2.28: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.28

* Tue Dec 22 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.27-1
- NowCaption 1.2.27: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.27

* Mon Dec 21 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.26-1
- NowCaption 1.2.26: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.26

* Mon Dec 21 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.25-1
- NowCaption 1.2.25: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.25

* Sun Dec 20 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.24-1
- NowCaption 1.2.24: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.24

* Sun Dec 20 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.23-1
- NowCaption 1.2.23: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.23

* Sun Dec 20 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.22-1
- NowCaption 1.2.22: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.22

* Sat Dec 19 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.21-1
- NowCaption 1.2.21: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.21

* Fri Dec 18 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.20-1
- NowCaption 1.2.20: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.20

* Thu Dec 17 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.19-1
- NowCaption 1.2.19: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.19

* Thu Dec 17 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.18-1
- NowCaption 1.2.18: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.18

* Wed Dec 16 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.17-1
- NowCaption 1.2.17: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.17

* Wed Dec 16 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.16-1
- NowCaption 1.2.16: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.16

* Mon Dec 14 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.15-1
- NowCaption 1.2.15: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.15

* Sun Dec 13 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.14-1
- NowCaption 1.2.14: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.14

* Sun Dec 13 2026 Techlm77 <69091432+Techlm77@users.noreply.github.com> - 1.2.13-1
- NowCaption 1.2.13: https://github.com/Techlm77/NowCaption/releases/tag/v1.2.13
