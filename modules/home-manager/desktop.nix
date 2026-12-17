# Interactive desktop Home Manager setup shared by kitty and tracy.
{ ... }:

{
  imports = [
    ./basics.nix
    ./packages.nix
    ./ssh.nix
    ./vault-links.nix
    ./git.nix
    ./git-desktop.nix
    ./oo7.nix
    ./tmux.nix
    ./kwi.nix
    ./vim.nix
    ./mitos.nix
    ./zk.nix
    ./codex.nix
  ];

  donner.mitos.developmentTools = true;

  programs.home-manager.enable = true;
}
