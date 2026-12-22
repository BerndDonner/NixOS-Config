{ writeShellApplication, git, openssh, python3 }:

writeShellApplication {
  name = "flake-maintenance";
  runtimeInputs = [ git openssh ];
  text = ''
    exec ${python3}/bin/python3 ${../scripts/flake-maintenance.py} "$@"
  '';
}
