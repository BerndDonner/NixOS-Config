{ osConfig, pkgs, ... }:

{
  home.packages =
    (with pkgs; [
      # Both use unstable Blender; only NVIDIA workstations need CUDA.
      (if osConfig.hardware.nvidia.enabled then
        unstable.blender.override { cudaSupport = true; }
      else
        unstable.blender
      )
      (google-chrome.override {
        commandLineArgs = "--password-store=gnome-libsecret";
      })
      (discord.override {
        commandLineArgs = "--password-store=gnome-libsecret";
      })
      magic-wormhole
      (callPackage ../../pkgs/flake-maintenance.nix { })
      qtcreator
      processing
      stm32cubemx
      kicad
      ngspice
      # NVENC probe needs the NVIDIA driver runpath (nixpkgs #593181).
      (if osConfig.hardware.nvidia.enabled then
        obs-studio.override { cudaSupport = true; }
      else
        obs-studio
      )
      xournalpp
      inkscape
      rustc
      haruna
      qbittorrent
      vlc
      gimp
      lua54Packages.luarocks
      sqlite
      poppler-utils
      cargo
      opam
      gcc14
      nodejs
      wl-clipboard
      waypipe
      krita
    ])
    ++ (with pkgs.kdePackages; [
      akonadi
      qtserialport
      pulseaudio-qt
      plasma-thunderbolt
      plasma-browser-integration
      kdeconnect-kde
      kubrick
      ksvg
      kate
      kdenlive
      keepsecret # Native Secret Service GUI for OO7.
      wayland
    ]);
}
