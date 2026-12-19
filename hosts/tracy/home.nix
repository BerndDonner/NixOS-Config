{ pkgs, ... }:

{
  imports = [ ../../modules/home-manager/desktop.nix ];

  # Apply the tested Vulkan Video settings to existing Firefox profiles
  # without declaring or replacing profiles.ini or user.js. Firefox 162
  # release still blocklists Vulkan decoding unless force-enabled is set.
  programs.firefox = {
    enable = true;
    # Keep the existing profile location; do not migrate it during upgrades.
    configPath = ".mozilla/firefox";
    policies.Preferences = builtins.mapAttrs (_: value: {
      Value = value;
      Status = "locked";
    }) {
      "media.hardware-video-decoding-vulkan.enabled" = true;
      "media.hardware-video-decoding-vulkan.direct-export.enabled" = true;
      "media.hardware-video-decoding-vulkan.force-enabled" = true;
    };
  };

  home.packages = with pkgs; [
    (unstable.blender.override {
      cudaSupport = true;
    })
  ];
  home.stateVersion = "23.11";
}
