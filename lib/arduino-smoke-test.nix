# Compile a real sketch using the project's Arduino CLI and installed Uno core.
{ pkgs
, shell ? "default"
, checkPatchedToolchain ? false
}:

let
  coreutils = "${pkgs.coreutils}/bin";
  compileSketch = pkgs.writeShellScript "arduino-smoke-test" ''
    set -euo pipefail

    arduino-cli version

    ${pkgs.lib.optionalString checkPatchedToolchain ''
      # Native VS Code's hook may only warn on failure. Re-run the project's
      # idempotent patch/IntelliSense check so its exit status is authoritative.
      mct-patch-avr
    ''}

    workdir="$(${coreutils}/mktemp -d)"
    trap '${coreutils}/rm -rf -- "$workdir"' EXIT

    ${coreutils}/mkdir -p "$workdir/SmokeTest"
    printf '%s\n' 'void setup() {}' 'void loop() {}' > "$workdir/SmokeTest/SmokeTest.ino"

    # Do not install a core, change Arduino CLI configuration, or upload.
    arduino-cli compile --clean --fqbn arduino:avr:uno --build-path "$workdir/build" "$workdir/SmokeTest"
  '';
in
assert pkgs.lib.assertMsg (shell != null) "mkArduinoSmokeTest requires a DevShell.";
import ./smoke-test.nix {
  inherit pkgs shell;
  command = [ "${compileSketch}" ];
}
