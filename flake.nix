{
  # NowCaption for Nix and NixOS: `nix run github:Techlm77/NowCaption`, or the package in a NixOS
  # configuration (docs/INSTALL.md, NixOS). The package is packaging/nix/package.nix, built from this
  # checkout with the pinned nixpkgs below (flake.lock), or with yours through overlays.default.
  description = "NowCaption: on-device live captions for desktop audio, one app or the microphone";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";

  outputs =
    { self, nixpkgs }:
    let
      inherit (nixpkgs) lib;
      # Where sherpa-onnx, the speech engine, has upstream builds
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      forAllSystems = f: lib.genAttrs systems (system: f system nixpkgs.legacyPackages.${system});
    in
    {
      overlays.default = final: _prev: {
        nowcaption = final.callPackage ./packaging/nix/package.nix { };
      };

      packages = forAllSystems (
        _system: pkgs: {
          nowcaption = pkgs.callPackage ./packaging/nix/package.nix { };
          default = self.packages.${pkgs.stdenv.hostPlatform.system}.nowcaption;
        }
      );

      apps = forAllSystems (
        system: _pkgs: {
          default = {
            type = "app";
            program = lib.getExe self.packages.${system}.nowcaption;
            meta.description = self.packages.${system}.nowcaption.meta.description;
          };
        }
      );

      # The package's own checks run as it builds: NowCaption's core tests, then the installed
      # package's smoke test (two clips captioned, every typelib, GStreamer element and library)
      checks = forAllSystems (
        system: _pkgs: {
          nowcaption = self.packages.${system}.nowcaption;
        }
      );

      formatter = forAllSystems (_system: pkgs: pkgs.nixfmt);
    };
}
