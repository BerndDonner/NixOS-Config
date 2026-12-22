{ inputs, pkgs }:

let
  mkContextPackage = import ./context/package.nix { inherit inputs; };
  # Unpatched reference of exactly the same locked source, for regression tests.
  contextUpstream = mkContextPackage pkgs { enginePatches = [ ]; };
in
# Packages
#
# Public flake API (one ConTeXt source, two build variants):
#   .#context                 patched productive default, 2026.12.16-p1
#   .#context-upstream        unpatched build of the same source
#   .#context-sandbox-patched portable archive of the default
#   .#context-docs            documentation archive of the default
{
  bootdev-cli =
    pkgs.callPackage ./bootdev-cli/bootdev-cli.nix { };

  # This is *also* pkgs.contextLmtx from overlays.context.
  context = pkgs.contextLmtx;
  context-upstream = contextUpstream;

  # Exactly one portable engine: the productive, patched default.
  context-sandbox-patched = pkgs.callPackage ./context/sandbox.nix {
    contextPackage = pkgs.contextLmtx;
  };

  context-docs = pkgs.callPackage ./context/docs.nix {
    contextPackage = pkgs.contextLmtx;
    contextRevision = inputs.context-src.rev or "unknown";
  };

  codex = pkgs.codex;

  tio-fork = pkgs.tio-fork;
  flake-maintenance = pkgs.writeShellApplication {
    name = "flake-maintenance";
    runtimeInputs = [ pkgs.git pkgs.openssh ];
    text = ''
      exec ${pkgs.python3}/bin/python3 ${../scripts/flake-maintenance.py} "$@"
    '';
  };

  devflake-update = import ../lib/devflake-update.nix { inherit pkgs; };
}
