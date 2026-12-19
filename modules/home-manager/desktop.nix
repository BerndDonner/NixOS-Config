# Interactive desktop Home Manager setup shared by kitty and tracy.
{ lib, osConfig, ... }:

{
  imports = [
    ./base.nix
    ./basics.nix
    ./packages.nix
    ./ssh.nix
    ./vault-links.nix
    ./git-desktop.nix
    ./oo7.nix
    ./kwi.nix
    ./zk.nix
    ./codex.nix
  ];

  # Keep both workstations on the same Firefox module and profile layout.
  # No managed profiles are declared: existing browser data stays writable.
  programs.firefox = {
    enable = true;
    configPath = ".mozilla/firefox";

    # The Ada/NVIDIA Vulkan Video path was tested on tracy (Firefox 162).
    # Release still blocklists it; do not force this experiment on AMD.
    policies.Preferences = lib.mkIf osConfig.hardware.nvidia.enabled (
      builtins.mapAttrs (_: value: {
        Value = value;
        Status = "locked";
      }) {
        "media.hardware-video-decoding-vulkan.enabled" = true;
        "media.hardware-video-decoding-vulkan.direct-export.enabled" = true;
        "media.hardware-video-decoding-vulkan.force-enabled" = true;
      }
    );
  };

  donner.mitos.developmentTools = true;
}
