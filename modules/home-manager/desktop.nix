# Interactive desktop Home Manager setup shared by kitty and tracy.
{ ... }:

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

  donner.mitos.developmentTools = true;
}
