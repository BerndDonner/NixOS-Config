{ config, pkgs, lib, inputs, ... }:

{
  home.packages =
    (with pkgs; [
      firefox
      (google-chrome.override {
        commandLineArgs = "--password-store=gnome-libsecret";
      })
      (discord.override {
        commandLineArgs = "--password-store=gnome-libsecret";
      })
      magic-wormhole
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
      keepsecret # Native Secret Service GUI for OO7.
      wayland
    ]);
}
