# Desktop with NVIDIA GPU and XP-Pen tablet (tracy).
{ config, pkgs, ... }:

{
  imports = [
    ../../modules/nixos/workstation.nix
    ../../modules/nixos/initrd-ssh-unlock.nix
    ./hardware-configuration.nix
    ./nvidia/vaapi.nix
    ./vault.nix
  ];

  networking.hostName = "tracy";
  networking.interfaces.enp4s0.wakeOnLan.enable = true;

  # CUDA is needed on this workstation; the NVIDIA module supplies VA-API
  # support through hardware.graphics.extraPackages.
  environment.systemPackages = [ pkgs.cudatoolkit ];

  # Despite its name, this option activates the NixOS NVIDIA driver
  # integration for Wayland and CUDA as well as X11 clients.
  services.xserver.videoDrivers = [ "nvidia" ];

  # The pinned NVIDIA module only adds these when Xorg is enabled.
  # Keep explicit module loading for the Wayland-only desktop.
  boot.kernelModules = [
    "nvidia"
    "nvidia_modeset"
    "nvidia_drm"
  ];

  # Retain this until automatic GBM backend selection is tested on tracy.
  environment.variables.GBM_BACKEND = "nvidia-drm";

  hardware.nvidia = {
    # NixOS also sets fbdev automatically when modesetting is enabled.
    modesetting.enable = true;

    # Preserve VRAM across suspend/resume. With open modules and driver
    # >= 595, NixOS automatically uses the kernel suspend notifiers.
    powerManagement.enable = true;

    # The open kernel modules are recommended for Ada Lovelace.
    open = true;
    nvidiaSettings = false;
    package = config.boot.kernelPackages.nvidiaPackages.stable;

    # Keep the existing Firefox VA-API path until Vulkan Video is tested.
    vaapi = {
      enable = true;
      firefox.enable = true;
    };
  };

  # Use the same DHCPv4 client identifier in stage 1 and stage 2.
  boot.initrd.systemd.network.networks."10-initrd-ethernet".dhcpV4Config.ClientIdentifier = "mac";
  networking.dhcpcd.extraConfig = ''
    interface enp4s0
    clientid
  '';

  # Preserve tracy's original host-specific compatibility baseline.
  system.stateVersion = "23.11";
}
