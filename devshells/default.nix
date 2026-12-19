{ pkgs }:

let
  lib = pkgs.lib;

  # Each directory with default.nix supplies a description and a shell.
  # The folder name is the public devShell name. No independent flake inputs
  # or lockfiles: every shell uses the root flake's package set.
  entries = builtins.readDir ./.;
  names = builtins.filter
    (name: entries.${name} == "directory" && builtins.pathExists (./. + "/${name}/default.nix"))
    (builtins.attrNames entries);
  definitions = lib.genAttrs names (name: import (./. + "/${name}/default.nix") { inherit pkgs; });

  overview = lib.concatMapStringsSep "\n\n"
    (name: "${name}\n  ${definitions.${name}.description}\n  nix develop .#${name}")
    names;

  helpText = ''
    NixOS-Config — verfügbare Dev-Shells

    ${overview}

    Hinweis: nix develop ohne Shell-Namen zeigt nur diese Übersicht
    und kehrt jetzt automatisch zur ursprünglichen Shell zurück.
  '';
in
assert lib.assertMsg (!(builtins.elem "default" names))
  "devshells/default is reserved for the generated overview.";
lib.mapAttrs (_: definition: definition.shell) definitions // {
  default = pkgs.mkShellNoCC {
    # No packages or secrets from the named shells are loaded.
    shellHook = ''
      printf '%s\n' ${lib.escapeShellArg helpText}
      exit 0
    '';
  };
}
