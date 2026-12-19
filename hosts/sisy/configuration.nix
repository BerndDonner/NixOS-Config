{ ... }:

{
  imports = [
    ../../modules/nixos/server.nix
    ./hardware-configuration.nix
    ./networking.nix
    ./secrets.nix
  ];

  networking.hostName = "sisy";

  # Contabo VM boots in legacy BIOS mode. Disko supplies the GRUB device.
  boot.loader.grub.enable = true;
  boot.loader.grub.efiSupport = false;

  users.users.bernd = {
    isNormalUser = true;
    extraGroups = [ "wheel" ];

    openssh.authorizedKeys.keyFiles = [
      ./bernds-desktop.pub
    ];
  };

  # Administrative remote deployment, like cloud. Future runner and agent
  # accounts must not be members of wheel or Nix trusted-users.
  security.sudo.wheelNeedsPassword = false;
  nix.settings.trusted-users = [ "bernd" ];

  system.stateVersion = "26.11";
}
