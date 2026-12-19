{ pkgs, ... }:

{
  imports = [ ../../modules/home-manager/desktop.nix ];

  home.packages = with pkgs; [
    (unstable.blender.override {
      cudaSupport = true;
    })
  ];
  home.stateVersion = "23.11";
}
