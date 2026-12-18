# Common NixOS base for all managed hosts, independent of their role.
{ ... }:

{
  imports = [
    ./bash.nix
    ./starship.nix
  ];

  nix.settings.experimental-features = [ "nix-command" "flakes" ];

  services.openssh = {
    enable = true;
    settings.PermitRootLogin = "no";
  };
}
