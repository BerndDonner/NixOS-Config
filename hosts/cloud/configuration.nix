{ ... }:

{
  imports = [
    ../../modules/nixos/server.nix
    ../../modules/nixos/forgejo.nix
    ./hardware-configuration.nix
  ];

  networking.hostName = "cloud";
  networking.useDHCP = true;

  system.stateVersion = "26.05";
}
