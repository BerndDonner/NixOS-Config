{ config, pkgs, lib, inputs, ... }:

{
  home.packages =
    (with pkgs; [
      firefox
      google-chrome
      discord
      magic-wormhole
      github-desktop
      qtcreator
      processing
      stm32cubemx
      kicad
      ngspice
      obs-studio
      xournalpp
      inkscape
      rustc
      haruna
      qbittorrent
      vlc
      gimp
      lua54Packages.luarocks
      ripgrep
      poppler-utils
      lazygit
      cargo
      opam
      gcc14
      tree
      gdu
      bottom
      nodejs
      wl-clipboard
      waypipe
      rclone
      age
      sops
      krita
      xinput_calibrator
    ])
    ++ (with pkgs.kdePackages; [
      akonadi
      qtserialport
      pulseaudio-qt
      plasma-thunderbolt
      plasma-browser-integration
      sddm-kcm
      kdeconnect-kde
      kubrick
      ksvg
      kate
      kwallet
      kwalletmanager
      wayland
    ]);
}
