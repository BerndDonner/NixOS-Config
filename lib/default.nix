{ pkgs }:

# Reusable development helpers
#
# Public API for external development flakes.
#
# Instead of:
#
#   import (nixos-config + "/lib/python-develop.nix")
#
# external flakes can use:
#
#   nixos-config.lib.mkPythonDevShell
#   nixos-config.lib.mkArduinoDevShell
#   nixos-config.lib.mkCDevShell
#   nixos-config.lib.mkElectronDevShell
{
  mkSecretShellHook =
    import ./secret-shell-hook.nix;

  mkSmokeTest =
    import ./smoke-test.nix;

  mkArduinoSmokeTest =
    import ./arduino-smoke-test.nix;

  mkArduinoDevShell = args:
    import ./arduino-develop.nix (
      { tioPackage = pkgs.tio-fork; } // args
    );

  mkCDevShell =
    import ./c-develop.nix;

  mkContextDevShell =
    import ./context-dev.nix;

  mkElectronDevShell =
    import ./electron-develop.nix;

  mkPythonDevShell =
    import ./python-develop.nix;

  mkPythonVenvDevShell =
    import ./python-venv-develop.nix;
}
