{ ... }:

{
  imports = [
    ../../modules/nixos/server.nix
    ../../modules/nixos/forgejo.nix
    ./hardware-configuration.nix
    ./secrets.nix
  ];

  networking.hostName = "cloud";
  networking.useDHCP = true;

  boot.loader.grub.enable = true;

  users.users.bleau = {
    isNormalUser = true;
    extraGroups = [ "wheel" ];

    openssh.authorizedKeys.keyFiles = [
      ./bernds-desktop.pub
    ];
  };

  security.sudo.wheelNeedsPassword = false;

  nix.settings.trusted-users = [
    "bleau"
  ];

  system.stateVersion = "26.05";
}
