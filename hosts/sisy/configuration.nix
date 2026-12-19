{ ... }:

{
  imports = [
    ../../modules/nixos/server.nix
    ./hardware-configuration.nix
    ./networking.nix
  ];

  networking.hostName = "sisy";

  system.stateVersion = "26.11";
}
