# Common NixOS base for all managed hosts, independent of their role.
{ pkgs, ... }:

{
  imports = [
    ./bash.nix
    ./starship.nix
  ];

  nix.settings.experimental-features = [ "nix-command" "flakes" ];

  environment.systemPackages = with pkgs; [
    # Shell and core utilities
    blesh
    starship
    git
    python3
    fd
    ripgrep
    jq
    file
    bc
    tree
    gdu
    bottom
    lazygit

    # Transfers, archiving and secrets
    curl
    wget
    w3m
    rsync
    rclone
    zip
    unzip
    zstd
    age
    sops

    # Diagnostics
    lsof
    strace
    tcpdump
    dnsutils
  ];

  services.openssh = {
    enable = true;
    settings.PermitRootLogin = "no";
  };
}
