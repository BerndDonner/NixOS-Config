# Interactive workstation profile (kitty and tracy).
{ config, lib, pkgs, ... }:

{
  imports = [
    ./base.nix
    ./desktop.nix
    ./virtualisation.nix
    ./brother-hl2140.nix
    ./vault.nix
    ./initrd-ssh-unlock.nix
  ];

  boot.loader.systemd-boot.enable = true;
  boot.loader.systemd-boot.configurationLimit = 3;
  boot.loader.efi.canTouchEfiVariables = true;

  # Both workstations support removable exFAT media.
  boot.supportedFilesystems.exfat = true;

  time.timeZone = "Europe/Berlin";
  i18n.defaultLocale = "en_US.UTF-8";
  console = {
    font = "Lat2-Terminus16";
    useXkbConfig = true;
  };
  services.gpm.enable = true;

  # Firmware updates via LVFS on both interactive hosts.
  services.fwupd.enable = true;

  users.users.bernd = {
    isNormalUser = true;
    extraGroups = [ "wheel" "dialout" "audio" "nordvpn" ]
      ++ lib.optional config.networking.networkmanager.enable "networkmanager";

    openssh.authorizedKeys.keys = [
      "ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABgQDD18j4MrhelwgKsBMftVpClYd1YOzVAfyUmwo33nW/dk2pJn3qv2FHyYFj2Fn/od8lBLuKqymImCUy60Q8VjCSscnzVeNaaTY7rPUeznmzSEKTULMXBhXpu0fs4RdMP+OIm00inH3aP4M5VLqP6q0OKCWxWskR4Q1QP33kMZhEyzxfGVsxNrT8rJDEnyycVFGV0itPIeWxKFp+PV9kAFLBmiIu0ymxCoTYNItYlJRyXhrUZcyfAbBpQEkbwjZbchEuFFf5Idnan0CPQeeExZWePHT+FHHrVYsSdeijELPAl7tCzPdckrCO4Iz+g6vAn5suyJM6YngnJGjvx8iYDs2kUgdh8A6W45He4ezRa6GbvD7chH3LQ3lHJ6qyw6thoTHqUnIlKuQlAi9aplJ2b7h/QLjOLhDe6wsYSKjx7cQg/bi2WEalMw/aGVVPFvou1ZScNCAI++BOhSJy7pJWTp+yjOV9+tt1KpG2W7s6ONro5jZC+hBak28JzVI5s6KvWak= levi@lenzi"
      (lib.removeSuffix "\n" (builtins.readFile ../../keys/bernds-desktop.pub))
    ];
    packages = with pkgs; [ ];
  };

  nixpkgs.config.allowUnfree = true;

  environment.systemPackages = with pkgs; [
    cryptsetup
    e2fsprogs
    exfatprogs
    usbutils
    pciutils
    imagemagick
    ghostscript
    mesa-demos
    vulkan-tools
    wayland-utils
  ];

  # Use the NixOS NordVPN module (CLI and GUI) rather than the old local package.
  services.nordvpn.enable = true;
  networking.firewall.checkReversePath = "loose";
}
