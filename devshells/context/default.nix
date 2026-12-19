{ pkgs }:

{
  description = "Integritätsprüfung der portablen ConTeXt-Pakete.";

  # Python is only needed for the bundle integrity verifier, not as a
  # system runtime dependency of ConTeXt.
  shell = pkgs.mkShellNoCC {
    packages = [ pkgs.python3 ];
  };
}
