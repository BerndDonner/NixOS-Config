# Common interactive command-line environment for all managed users.
{ ... }:

{
  imports = [
    ./git.nix
    ./tmux.nix
    ./vim.nix
    ./mitos.nix
  ];

  programs = {
    home-manager.enable = true;
    fzf.enable = true;
    bat.enable = true;
  };
}
