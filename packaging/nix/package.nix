# NowCaption for Nix and NixOS, in nixpkgs' style (callPackage, finalAttrs). The flake at the top
# of the repository builds it from this checkout (packages.default, apps.default, overlays.default);
# see README.md, NixOS. As in the pacman, Debian and RPM packages (packaging/arch, packaging/debian,
# packaging/rpm): the app in share/nowcaption with the models and the font, its own sherpa-onnx in
# lib/nowcaption/vendor, the core tests and packaging/arch/smoke-test.py at build time.
#
# The speech engine, sherpa-onnx, is upstream's build from PyPI, pinned to 2.0.1 (2.0.4 makes quiet
# English worse; nixpkgs' sherpa-onnx is another version), and private to NowCaption: it is on the
# launcher's PYTHONPATH only, never in a Python environment of its own.
{
  lib,
  stdenv,
  fetchurl,
  python3,
  autoPatchelfHook,
  gobject-introspection,
  wrapGAppsHook4,
  installShellFiles,
  makeShellWrapper,
  patchelf,
  appstream-glib,
  desktop-file-utils,
  gitMinimal,
  alsa-lib,
  fontconfig,
  glib,
  graphene,
  gst_all_1,
  gtk4,
  gtk4-layer-shell,
  libadwaita,
  libpulseaudio,
  librsvg,
  pango,
}:

let
  sherpaVersion = "2.0.1";
  # ONNX Runtime inside sherpa-onnx 2.0.1: its licence and notices are installed with NowCaption's
  onnxruntimeVersion = "1.28.2";

  pythonEnv = python3.withPackages (
    ps: with ps; [
      numpy
      pycairo
      pygobject3
    ]
  );

  # sherpa-onnx's wheels on PyPI (their sums are PyPI's, as in packaging/debian/downloads.txt): the
  # core libraries, with ONNX Runtime inside, and the binding for each CPython 2.0.1 is built for.
  # Python loads only the binding built for itself, so only that one is fetched.
  wheels = {
    x86_64-linux = {
      arch = "x86_64";
      core = "sha256-9O4KuRxK5Zbg5J194yUiqUYpXgOKZS8cGITYkBTuTsI=";
      "3.12" = "sha256-x3gNivaSHBjo6SA3azLXcHKU5c04OPR2LPdGq5GbzEA=";
      "3.13" = "sha256-pSYGBZqESVN0u9dSyN4rNtPwGM1xXt2sVZaGtOaGh4k=";
      "3.14" = "sha256-Y0udvcf3ie+koyc/j7lKsEgMnNXlvgyi2afw8JDH2j0=";
      "3.15" = "sha256-EuW76Nck3mM/lHXogs20cVFcdOpaiO57KZ7pCA5y2gk=";
    };
    aarch64-linux = {
      arch = "aarch64";
      core = "sha256-SoVaXInImIURHk6cVw5doa7WM3PAMbdX2ARnktlf6P4=";
      "3.12" = "sha256-kp+Sb5rhtEJjOStLz+4/oeTHZD7kYNk8hg4hEyYHIuk=";
      "3.13" = "sha256-2unIly4t/h/KzNxI90ZfDbLkIg8feymbTAlwpfRsZuI=";
      "3.14" = "sha256-NRjJJmCcLeo4TLDgMvX8gxxpUot7XP+BNIepuRfp0Kc=";
      "3.15" = "sha256-EOjJevz765kXBhgFLY6XD37kwQPLpaWVxT50aj+qbFs=";
    };
  };
  system = stdenv.hostPlatform.system;
  platformWheels =
    wheels.${system} or (throw "nowcaption: sherpa-onnx ${sherpaVersion} has no build for ${system}");
  pyTag = "cp" + lib.replaceStrings [ "." ] [ "" ] python3.pythonVersion;
  pypi = "https://files.pythonhosted.org/packages";
  sherpaWheels = [
    (fetchurl {
      url = "${pypi}/py3/s/sherpa-onnx-core/sherpa_onnx_core-${sherpaVersion}-py3-none-manylinux2014_${platformWheels.arch}.whl";
      hash = platformWheels.core;
    })
    (fetchurl {
      url = "${pypi}/${pyTag}/s/sherpa-onnx/sherpa_onnx-${sherpaVersion}-${pyTag}-${pyTag}-manylinux2014_${platformWheels.arch}.manylinux_2_17_${platformWheels.arch}.whl";
      hash =
        platformWheels.${python3.pythonVersion}
          or (throw "nowcaption: sherpa-onnx ${sherpaVersion} has no binding for Python ${python3.pythonVersion}");
    })
  ];

  # The models, as in the Flatpak (io.github.Techlm77.NowCaption.yml has the same sums)
  models = {
    nowcaption-fastconformer-en-80ms-cc-by-v4 = fetchurl {
      url = "https://github.com/Techlm77/NowCaption/releases/download/models-v4/nowcaption-fastconformer-en-80ms-cc-by-v4.tar.bz2";
      hash = "sha256-yq06hLlUek7EFDtmjNHRes92mtoA+pZNgHgcEk0VmO8=";
    };
    sherpa-onnx-online-punct-en-2024-08-06 = fetchurl {
      url = "https://github.com/k2-fsa/sherpa-onnx/releases/download/punctuation-models/sherpa-onnx-online-punct-en-2024-08-06.tar.bz2";
      hash = "sha256-n15acsfSgpY1vQdPzpK2u9W3jailLnrY7RvpM/NmuZ0=";
    };
    nowcaption-sound-ced-tiny-v1 = fetchurl {
      url = "https://github.com/Techlm77/NowCaption/releases/download/models-sound-v1/nowcaption-sound-ced-tiny-v1.tar.bz2";
      hash = "sha256-xbHaY7XzQyMQWYy6k6zMrf/qL4KyNGDIE/HTZCPxSsc=";
    };
  };
  onnxruntimeLicense = fetchurl {
    url = "https://raw.githubusercontent.com/microsoft/onnxruntime/v${onnxruntimeVersion}/LICENSE";
    hash = "sha256-LwfHJ1Gu2ZeQuKSGnPIxHfhahgsi3tBfoigDWHpIkiw=";
  };
  onnxruntimeNotices = fetchurl {
    url = "https://raw.githubusercontent.com/microsoft/onnxruntime/v${onnxruntimeVersion}/ThirdPartyNotices.txt";
    hash = "sha256-Dge5XzqNYjADdwfFxKK1VNEsTLZzaWaawlVjVSj/zuI=";
  };

  # What the launcher sets besides wrapGAppsHook4's typelib, GStreamer and data paths. The app and
  # its sherpa-onnx come first on PYTHONPATH, as the other packages' launchers put them; the models
  # are NowCaption's own unless NOWCAPTION_MODELS is set already. gtk4-layer-shell docks the
  # captions on Wayland desktops that have layer shell (KDE Plasma, COSMIC, Hyprland, Sway, ...): it
  # must load before libwayland-client, so it is preloaded here as the Debian package does with its
  # own copy, and launch.py takes it out of LD_PRELOAD again (NOWCAPTION_REEXEC,
  # NOWCAPTION_HOST_LD_PRELOAD) so programs started from NowCaption do not get it.
  layerShell = "${gtk4-layer-shell}/lib/libgtk4-layer-shell.so.0";
  launcherArgs = out: [
    "--prefix"
    "PYTHONPATH"
    ":"
    "${out}/share/nowcaption:${out}/lib/nowcaption/vendor"
    # python -m would otherwise put the folder NowCaption was started from first on its path
    "--set"
    "PYTHONSAFEPATH"
    "1"
    "--set-default"
    "NOWCAPTION_MODELS"
    "${out}/share/nowcaption/models"
    "--run"
    ''
      if [ -n "''${WAYLAND_DISPLAY:-}" ]; then
          case ''${LD_PRELOAD:-} in
              *layer-shell*) ;;
              *) export NOWCAPTION_REEXEC=1 NOWCAPTION_HOST_LD_PRELOAD="''${LD_PRELOAD:-}"
                 export LD_PRELOAD="${layerShell}''${LD_PRELOAD:+ $LD_PRELOAD}" ;;
          esac
      fi''
  ];
in
stdenv.mkDerivation (finalAttrs: {
  pname = "nowcaption";
  version = "1.2.26";

  # This checkout, without what .gitignore keeps out of it (models fetched for development,
  # builds). For nixpkgs: fetchFromGitHub { owner = "Techlm77"; repo = "NowCaption";
  # tag = "v${finalAttrs.version}"; hash = ...; }
  src = lib.fileset.toSource {
    root = ../..;
    fileset = lib.fileset.difference ../.. (
      lib.fileset.unions (
        map lib.fileset.maybeMissing [
          ../../.git
          ../../.venv
          ../../.cache
          ../../models
          ../../build-dir
          ../../repo
          ../../.flatpak-builder
          ../../dist
          ../../benchmark/data
          ../../benchmark/april
          ../../benchmark/models
        ]
        # bytecode, Flatpak bundles, and links such as nix-build's result
        ++ [
          (lib.fileset.fileFilter (
            file: file.hasExt "pyc" || file.hasExt "flatpak" || file.type == "symlink"
          ) ../..)
        ]
      )
    );
  };

  strictDeps = true;
  __structuredAttrs = true;

  nativeBuildInputs = [
    autoPatchelfHook
    gobject-introspection
    installShellFiles
    makeShellWrapper
    patchelf
    pythonEnv
    wrapGAppsHook4
  ];

  buildInputs = [
    alsa-lib # for sherpa-onnx's binding, in place of the copy in its wheel
    glib
    graphene
    gst_all_1.gst-libav # subtitles from files with AAC sound, such as most MP4s
    gst_all_1.gst-plugins-base # audioconvert, audioresample, appsink, GstApp; reading files
    gst_all_1.gst-plugins-good # pulsesrc; MP4, MKV and MP3 files
    gst_all_1.gstreamer
    gtk4
    gtk4-layer-shell
    libadwaita
    librsvg # the app's SVG icon
    pango
    stdenv.cc.cc.lib # libstdc++ for sherpa-onnx's libraries
  ];

  nativeCheckInputs = [ gitMinimal ];

  nativeInstallCheckInputs = [
    appstream-glib
    desktop-file-utils
  ];

  # sherpa-onnx's wheels, unpacked together into one private folder, without what the Python
  # binding does not use: the wheels' metadata (it would describe one wheel, not the folder), the
  # sherpa-onnx-cli tool (it needs Python modules that are not installed), and the C and C++ API
  # with its headers. The binding's own copy of alsa-lib (only sherpa-onnx's microphone examples
  # use it) is replaced by nixpkgs' alsa-lib, as the Debian package does with Debian's.
  buildPhase = ''
    runHook preBuild

    vendor=$NIX_BUILD_TOP/vendor models=$NIX_BUILD_TOP/models
    mkdir "$vendor" "$models"
    for wheel in ${lib.escapeShellArgs sherpaWheels}; do
      ${pythonEnv.interpreter} -I -m zipfile -e "$wheel" "$vendor"
    done
    rm -rf "$vendor"/*.dist-info "$vendor"/sherpa_onnx/{include,cli.py,__main__.py,_info.py} \
      "$vendor"/sherpa_onnx/lib/libsherpa-onnx-c{,xx}-api.so
    binding=$vendor/sherpa_onnx/lib/_sherpa_onnx.cpython-${
      lib.replaceStrings [ "." ] [ "" ] python3.pythonVersion
    }-${platformWheels.arch}-linux-gnu.so
    bundled=$(patchelf --print-needed "$binding" | grep '^libasound-')
    patchelf --replace-needed "$bundled" libasound.so.2 "$binding"
    rm -rf "$vendor"/sherpa_onnx.libs

    ${lib.concatMapStringsSep "\n" (model: "tar -xjf ${model} -C \"$models\"") (lib.attrValues models)}

    runHook postBuild
  '';

  # NowCaption's core tests: the engine, the app's logic and its scripts, without a display, audio
  # or the network
  doCheck = true;
  checkPhase = ''
    runHook preCheck
    # A git repository of the source's files, as some tests list them with git (the RPM package's
    # %autosetup -S git does the same)
    git init --quiet
    git add --all
    HOME=$(mktemp -d) PYTHONDONTWRITEBYTECODE=1 ${pythonEnv.interpreter} tests/run.py
    runHook postCheck
  '';

  installPhase = ''
    runHook preInstall

    share=$out/share/nowcaption vendor=$out/lib/nowcaption/vendor models=$NIX_BUILD_TOP/models
    install -d "$share" "$vendor"
    cp -R src/nowcaption "$share/"
    cp -R "$NIX_BUILD_TOP"/vendor/. "$vendor/"
    find "$share" "$vendor" -name __pycache__ -prune -exec rm -rf {} +
    # Libraries NowCaption loads through ctypes, by their place in the store: NixOS has no
    # system-wide library path for them to be found in. Changed in the installed app only, after the
    # tests have run on the source as it is.
    substituteInPlace "$share/nowcaption/engine/pulse.py" \
      --replace-fail "LIBRARY = 'libpulse.so.0'" "LIBRARY = '${lib.getLib libpulseaudio}/lib/libpulse.so.0'"
    substituteInPlace "$share/nowcaption/desktop/fonts.py" \
      --replace-fail "ctypes.util.find_library('fontconfig') or 'libfontconfig.so.1'" \
                     "'${lib.getLib fontconfig}/lib/libfontconfig.so.1'"
    # Bytecode, checked against the sources by hash (the store's file times are all the same)
    ${pythonEnv.interpreter} -m compileall -q --invalidation-mode checked-hash \
      "$share/nowcaption" "$vendor/sherpa_onnx"

    # The models, the files the app loads and their notices, as in the Flatpak
    model=nowcaption-fastconformer-en-80ms-cc-by-v4
    install -Dm644 -t "$share/models/$model" "$models/$model"/{tokens.txt,{encoder,decoder,joiner}.int8.onnx,README.md}
    model=sherpa-onnx-online-punct-en-2024-08-06
    install -Dm644 -t "$share/models/$model" "$models/$model"/{model.int8.onnx,bpe.vocab,README.md}
    model=nowcaption-sound-ced-tiny-v1
    install -Dm644 -t "$share/models/$model" \
      "$models/$model"/{model.int8.onnx,class_labels_indices.csv,LICENSE,LABELS-LICENSE.md,README.md}
    install -Dm644 -t "$share/fonts" data/fonts/NowCaptionSansSC.ttf data/fonts/NowCaptionSansJP.ttf data/fonts/NowCaptionSansDevanagari.ttf data/fonts/OFL.txt

    install -Dm644 -t $out/share/applications data/io.github.Techlm77.NowCaption.desktop
    install -Dm644 -t $out/share/kio/servicemenus data/kio/*.desktop
    install -Dm644 -t $out/share/metainfo data/io.github.Techlm77.NowCaption.metainfo.xml
    install -Dm644 -t $out/share/icons/hicolor/scalable/apps data/icons/io.github.Techlm77.NowCaption.svg
    # The manual page the Debian and RPM packages have, with this package's folder
    substitute packaging/debian/debian/nowcaption.1 "$NIX_BUILD_TOP/nowcaption.1" \
      --replace-fail /usr/share/nowcaption/ $out/share/nowcaption/
    installManPage "$NIX_BUILD_TOP/nowcaption.1"

    licenses=$out/share/licenses/nowcaption
    install -Dm644 -t $licenses LICENSE MODEL-LICENSES.md THIRD-PARTY-NOTICES.txt
    install -Dm644 data/fonts/OFL.txt $licenses/NowCaptionSansSC-OFL.txt
    install -Dm644 ${onnxruntimeLicense} $licenses/onnxruntime-LICENSE
    install -Dm644 ${onnxruntimeNotices} $licenses/onnxruntime-ThirdPartyNotices.txt
    install -Dm644 "$models/$model"/LICENSE $licenses/sound-model-LICENSE
    install -Dm644 "$models/$model"/LABELS-LICENSE.md $licenses/sound-names-LICENSE.md

    runHook postInstall
  '';

  # sherpa-onnx's libraries are upstream's builds, kept as they are (autoPatchelfHook only points
  # them at nixpkgs' C++ library and alsa-lib)
  dontStrip = true;

  # The launcher is made here, once wrapGAppsHook4 has gathered its arguments, instead of wrapping
  # a launcher twice; a shell script, for gtk4-layer-shell's --run above
  dontWrapGApps = true;
  preFixup = ''
    makeShellWrapper ${pythonEnv.interpreter} $out/bin/nowcaption \
      "''${gappsWrapperArgs[@]}" \
      ${lib.escapeShellArgs (launcherArgs (placeholder "out"))} \
      --add-flags "-m nowcaption"
  '';

  # The installed package: its desktop file and metainfo, then the app, its sherpa-onnx, the
  # models and the font together, in the launcher's environment, with this Python: the smoke test
  # captions two clips, runs the sound model and loads every typelib, GStreamer element and library
  # NowCaption uses (by their usual names, which NixOS does not resolve: LD_LIBRARY_PATH for the
  # test alone; the app itself has their store paths, checked next)
  doInstallCheck = true;
  installCheckPhase = ''
    runHook preInstallCheck

    desktop-file-validate $out/share/applications/io.github.Techlm77.NowCaption.desktop
    appstream-util validate-relax --nonet $out/share/metainfo/io.github.Techlm77.NowCaption.metainfo.xml

    export HOME=$(mktemp -d) FONTCONFIG_FILE=${fontconfig.out}/etc/fonts/fonts.conf
    makeShellWrapper ${pythonEnv.interpreter} launcher-env \
      "''${gappsWrapperArgs[@]}" \
      ${lib.escapeShellArgs (launcherArgs (placeholder "out"))}
    LD_LIBRARY_PATH=${
      lib.makeLibraryPath [
        libpulseaudio
        fontconfig
        gtk4-layer-shell
      ]
    } ./launcher-env packaging/arch/smoke-test.py tests/fixtures \
      --version ${finalAttrs.version} --app $out/share/nowcaption \
      --vendor $out/lib/nowcaption/vendor --models $out/share/nowcaption/models
    ./launcher-env -c '
    from nowcaption.desktop import fonts
    from nowcaption.engine import pulse
    pulse.library()
    assert fonts.add_own_fonts(), "no fontconfig"
    print("ok    libpulse and fontconfig from the store")
    '
    # On Wayland the launcher preloads gtk4-layer-shell, and launch.py keeps it from programs
    # NowCaption starts
    WAYLAND_DISPLAY=wayland-check LD_PRELOAD= ./launcher-env -c '
    import os
    from nowcaption import launch
    assert "/libgtk4-layer-shell.so" in open("/proc/self/maps").read(), "gtk4-layer-shell is not loaded"
    launch.preload_layer_shell()
    assert "LD_PRELOAD" not in os.environ and "NOWCAPTION_REEXEC" not in os.environ, os.environ
    print("ok    gtk4-layer-shell preloaded on Wayland, not passed on")
    '
    $out/bin/nowcaption --help > "$NIX_BUILD_TOP/help.txt"
    grep -q -- --transcript "$NIX_BUILD_TOP/help.txt"

    runHook postInstallCheck
  '';

  meta = {
    description = "On-device live captions for desktop audio, one app or the microphone";
    longDescription = ''
      NowCaption shows live captions for videos, calls, streams and games, or for the microphone.
      Speech is recognised on the computer itself, offline, with its own English model; more
      languages can be downloaded in the app.
    '';
    homepage = "https://github.com/Techlm77/NowCaption";
    changelog = "https://github.com/Techlm77/NowCaption/releases/tag/v${finalAttrs.version}";
    # NowCaption (MIT), the speech model (CC-BY-4.0), sherpa-onnx, the punctuation and sound
    # models (Apache-2.0), the sound names (CC-BY-SA-4.0), the fonts (OFL-1.1), ONNX Runtime
    # (MIT), and inside sherpa-onnx's wheel a copy of alsa-lib (LGPL-2.1-or-later), Eigen (MPL-2.0)
    # and small libraries (MIT, BSD): see THIRD-PARTY-NOTICES.txt
    license = with lib.licenses; [
      mit
      asl20
      cc-by-40
      cc-by-sa-40
      ofl
      bsd2
      bsd3
      mpl20
      lgpl21Plus
    ];
    # sherpa-onnx and ONNX Runtime are upstream's builds from PyPI
    sourceProvenance = with lib.sourceTypes; [
      fromSource
      binaryNativeCode
    ];
    platforms = lib.attrNames wheels;
    mainProgram = "nowcaption";
    maintainers = [ ];
  };
})
