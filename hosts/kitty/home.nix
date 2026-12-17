{ config, pkgs, ... }:

{
  imports = [ ../../modules/home-manager/desktop.nix ];

  # Retain the legacy KWallet link during migration and rollback.
  home.file.".local/share/kwalletd".source =
    config.lib.file.mkOutOfStoreSymlink "/secrets/kwallet";

  home.packages = with pkgs; [ unstable.blender ];
  home.stateVersion = "25.11";
}
