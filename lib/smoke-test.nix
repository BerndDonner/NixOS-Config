# Local smoke test using the consumer's actual working tree and DevShell.
{ pkgs
, command
, shell ? "default" # null: run the command outside a DevShell
}:

let
  lib = pkgs.lib;
  coreutils = "${pkgs.coreutils}/bin";

  # Run inside the selected DevShell, inheriting its exported environment.
  # The marker is written only if the requested command really ran and passed.
  testCommand = pkgs.writeShellScript "smoke-test-command" ''
    set -euo pipefail
    ${lib.escapeShellArgs command}
    : > "$1"
  '';

  invoke = if shell == null then
    "${testCommand}"
  else
    "nix develop --no-update-lock-file ${lib.escapeShellArg ".#devShells.${pkgs.stdenv.hostPlatform.system}.${shell}"} --command ${testCommand}";

  runner = pkgs.writeShellScript "smoke-test" ''
    set -euo pipefail

    if [[ ! -f flake.nix || ! -f flake.lock ]]; then
      echo 'Run the smoke test from the locked project flake directory.' >&2
      exit 1
    fi

    workdir="$(${coreutils}/mktemp -d)"
    trap '${coreutils}/rm -rf -- "$workdir"' EXIT

    ${invoke} "$workdir/complete"

    if [[ ! -f "$workdir/complete" ]]; then
      echo 'Smoke test failed: the command was not completed (a shellHook may have exited early).' >&2
      exit 1
    fi

    echo 'Smoke test passed.'
  '';
in
assert lib.assertMsg (builtins.isList command && command != [ ] && builtins.all builtins.isString command && builtins.head command != "")
  "mkSmokeTest: command must be a non-empty list of strings (executable and arguments).";
assert lib.assertMsg (shell == null || (builtins.isString shell && shell != ""))
  "mkSmokeTest: shell must be a non-empty name or null.";
{
  type = "app";
  program = "${runner}";
}
