# Evaluate the real host outputs and enter the actual local DevShells.
{ pkgs, hosts }:

let
  mkSmokeTest = import ./smoke-test.nix;
  contextTest = mkSmokeTest {
    inherit pkgs;
    shell = "context";
    command = [ "python3" "-B" "-c" ''
      import runpy
      import sys
      sys.path.insert(0, "pkgs/context")
      runpy.run_path("pkgs/context/verify-bundle.py")
      print("ConTeXt bundle verifier imports successfully.")
    '' ];
  };

  backupTest = mkSmokeTest {
    inherit pkgs;
    shell = "darkroom-backup";
    command = [ "bash" "-ec" ''
      : "''${RCLONE_CONFIG_DARKROOM_RAW_ACCOUNT:?Backup account missing}"
      : "''${RCLONE_CONFIG_DARKROOM_RAW_KEY:?Backup key missing}"
      : "''${RCLONE_CONFIG_DARKROOM_PASSWORD:?Backup crypt password missing}"
      : "''${RCLONE_CONFIG_DARKROOM_PASSWORD2?Backup crypt salt variable missing}"
      rclone listremotes | grep -Fx darkroom:
      rclone version
      pg_restore --version
    '' ];
  };

  amwTest = mkSmokeTest {
    inherit pkgs;
    shell = "arduino-maker-workshop";
    command = [ "bash" "-ec" ''
      node -e 'if (process.versions.node.split(".")[0] !== "24") throw new Error("Expected Node.js 24")'
      npm --version
      pkg-config --modversion libusb-1.0 libudev
      code --version
    '' ];
  };

  runner = pkgs.writeShellScript "nixos-config-smoke-test" ''
    set -euo pipefail
    for host in ${pkgs.lib.escapeShellArgs hosts}; do
      echo "Evaluating $host"
      nix eval --no-update-lock-file --raw ".#nixosConfigurations.$host.config.system.build.toplevel.drvPath"
      printf '\n'
    done
    ${contextTest.program}
    ${backupTest.program}
    ${amwTest.program}
    echo "Smoke test passed (host derivations and DevShells)."
  '';
in
{
  type = "app";
  program = "${runner}";
}
