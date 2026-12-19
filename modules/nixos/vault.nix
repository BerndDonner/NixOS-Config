# Shared encrypted workstation vault. Each disk and its contents remain local.
{ config, lib, ... }:

{
  imports = [ ./vault-directories.nix ];

  boot.initrd.luks.devices.vault = {
    device = "/dev/disk/by-partlabel/NIXOS_VAULT";
    allowDiscards = true;
  };

  fileSystems."/secrets" = {
    device = "/dev/mapper/vault";
    fsType = "ext4";
    options = [ "noauto" "nofail" "x-systemd.automount" ];
  };

  # If NetworkManager is used, all its system connection profiles belong
  # inside the same encrypted vault. Do not select a network backend here.
  networking.networkmanager.settings.keyfile.path =
    lib.mkIf config.networking.networkmanager.enable "/secrets/nm";
}
