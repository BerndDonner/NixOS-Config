# Framework 16 (kitty) – host-specific configuration.
{ pkgs, ... }:

{
  imports = [
    ../../modules/nixos/workstation.nix
    ./hardware-configuration.nix
    ./networking.nix
  ];

  # Hibernate (swap partition).
  boot.resumeDevice = "/dev/disk/by-uuid/c4072834-5654-415d-a8af-95e8e160dc5b";

  # Stay on the 7.3 series until the hibernate/resume issue is resolved.
  # See TODO.md in the repository root.
  boot.kernelPackages = pkgs.unstable.linuxPackages_7_3;

  networking.hostName = "kitty";

  hardware.bluetooth.enable = true;

  # Framework EC utility, e.g. for adjusting the battery charge limit.
  environment.systemPackages = with pkgs; [
    framework-tool
  ];

  # Preserve the original host-specific compatibility baseline.
  system.stateVersion = "25.11";
}
