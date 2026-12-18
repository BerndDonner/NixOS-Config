{ pkgs, ... }:

{
  imports = [ ../../modules/home-manager/desktop.nix ];

  home.packages = with pkgs; [ unstable.blender ];
  home.stateVersion = "25.11";
}
