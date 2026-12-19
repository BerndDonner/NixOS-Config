{ inputs }:

let
  inherit (inputs) nixpkgs-unstable;

  overlayUnstable = final: prev: {
    unstable = import nixpkgs-unstable {
      system = final.stdenv.hostPlatform.system;
      config = final.config;
    };
  };

  # Independent Codex source pin; build dependencies from unstable.
  overlayCodex = final: prev: {
    codex = final.unstable.callPackage ../pkgs/codex/codex.nix { };
  };

  overlayPygameAvx2 =
    import ./pygame-avx2.nix;

  # One source and package builder for both variants. They differ
  # only in their local patch stack and version marker.
  # The external filter/Vim modules are fixed by a separate flake input.
  mkContextPackage = import ../pkgs/context/package.nix { inherit inputs; };

  # The productive default, including all consumers of the exported
  # overlay, is the patched engine (not the unpatched comparison build).
  overlayContext = final: prev: {
    contextLmtx = mkContextPackage final {
      enginePatches = [
        ../pkgs/context/patches/luametatex-math-glue-noautobreak.patch
      ];
      localVersion = "2026.12.16-p1";
      patchLabel = "math-glue-noautobreak";
    };
  };

  overlayTioFork = final: prev: {
    tio-fork = prev.tio.overrideAttrs (_old: {
      pname = "tio-fork";
      version = "3.9-unstable-${builtins.substring 0 8 (inputs.tio-src.rev or "unknown")}";
      src = inputs.tio-src;
    });
  };

in
{
  unstable = overlayUnstable;
  codex = overlayCodex;
  pygame-avx2 = overlayPygameAvx2;
  context = overlayContext;
  tio-fork = overlayTioFork;
}
