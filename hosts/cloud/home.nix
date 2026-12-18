{ pkgs, ... }:

{
  imports = [ ../../modules/home-manager/base.nix ];

  home.stateVersion = "26.05";

  home.packages = with pkgs; [
    ripgrep
    tree
    gdu
    bottom
    rclone
  ];
}
