# Headless server profile. Applications, storage and networking stay host-specific.
{ config, lib, ... }:

let
  admin = config.donner.server.adminUser;
in
{
  imports = [ ./base.nix ];

  options.donner.server.adminUser = lib.mkOption {
    type = lib.types.str;
    description = "Existing interactive administrator of this server.";
  };

  config = {
    time.timeZone = "UTC";

    # Both existing VPSes use legacy BIOS/GRUB.
    boot.loader.grub = {
      enable = true;
      efiSupport = false;
    };

    # Administrative access is by SSH key only.
    services.openssh.settings = {
      PasswordAuthentication = false;
      KbdInteractiveAuthentication = false;
    };

    users.users.${admin} = {
      isNormalUser = true;
      extraGroups = [ "wheel" ];
      openssh.authorizedKeys.keyFiles = [ ../../keys/bernds-desktop.pub ];
    };

    # Passwordless remote administration of these servers. Service and
    # future runner/agent accounts must not be wheel or Nix trusted users.
    security.sudo.wheelNeedsPassword = false;
    nix.settings.trusted-users = [ admin ];

    # Each VPS has its OWN locally generated identity at this path.
    # No key generation and no SSH/GnuPG fallback or cross-host sharing.
    sops.age = {
      keyFile = "/var/lib/sops-nix/key.txt";
      generateKey = false;
      sshKeyPaths = [ ];
    };
    sops.gnupg.sshKeyPaths = [ ];
  };
}
