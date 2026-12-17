{ config, lib, pkgs, ... }:

let
  # Keep the upstream Home Manager SSH renderer as the source of truth.
  sshConfig = config.home.file.".ssh/config".source;
  installSSHConfig = pkgs.writeShellScript "install-user-ssh-config" ''
    set -eu
    export PATH=${lib.makeBinPath [ pkgs.coreutils ]}
    umask 077

    sshDir="$1"
    source="$2"
    target="$sshDir/config"
    mkdir -p -m 0700 -- "$sshDir"

    # Never overwrite an unexpected directory, device or socket.
    if [[ -e "$target" && ! -L "$target" && ! -f "$target" ]]; then
      echo "Refusing to replace non-regular SSH config: $target" >&2
      exit 1
    fi

    # Stage in the same directory, then replace the name atomically.
    # This never follows or modifies the old Home Manager symlink target.
    tmp=$(mktemp -- "$sshDir/.config.hm-XXXXXX")
    trap 'rm -f -- "$tmp"' EXIT
    install -m 0600 -- "$source" "$tmp"
    mv -fT -- "$tmp" "$target"
  '';
in
{
  # FHS environments such as vscode.fhs map the root-owned Nix store
  # file to UID 65534. OpenSSH rejects it even when it is read-only.
  # Only disable the link; programs.ssh still renders all settings below.
  home.file.".ssh/config".enable = false;

  # Home Manager cleans up the old managed link during linkGeneration.
  # Run as the Home Manager user, not root, and respect activation dry-runs.
  home.activation.installSSHConfig = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
    run ${installSSHConfig} \
      ${lib.escapeShellArg "${config.home.homeDirectory}/.ssh"} \
      ${lib.escapeShellArg (toString sshConfig)}
  '';

  programs.ssh = {
    enable = true;
    enableDefaultConfig = false;

    # IP fallback: connect to ephemeral instances by IP with the disposable key
    extraConfig = ''
      Match host *, exec "echo %h | grep -Eq '^([0-9]{1,3}\\.){3}[0-9]{1,3}$'"
        User ubuntu
        IdentityFile ~/.ssh/id_tabby_bootstrap
        IdentitiesOnly yes
        StrictHostKeyChecking accept-new
        UserKnownHostsFile ~/.ssh/known_hosts_ephemeral
        LogLevel ERROR
    '';

    settings = {
      "ai" = {
        HostName = "ai.donner-lab.org";
        User = "ubuntu";
        IdentityFile = "~/.ssh/id_tabby_bootstrap";
        IdentitiesOnly = true;
        StrictHostKeyChecking = "accept-new";
        UserKnownHostsFile = "~/.ssh/known_hosts_ephemeral";
        LogLevel = "ERROR";
      };

      "forgejo.meisterk.de" = {
        User = "git";
        IdentityFile = "~/.ssh/bernds-desktop";
        IdentitiesOnly = true;
        StrictHostKeyChecking = "accept-new";
      };

      "ssh.the-darkroom.org" = {
        User = "forgejo";
        IdentityFile = "~/.ssh/bernds-desktop";
        IdentitiesOnly = true;

        ControlMaster = "auto";
        ControlPath = "~/.ssh/control-%C";
        ControlPersist = "5m";
      };

      "lenzi" = {
        User = "levi";
        IdentityFile = "~/.ssh/bernd_tracy";
        IdentitiesOnly = true;
      };

      "tracy tracy.fritz.box" = {
        # Use the IPv4 route through the home VPN, not public IPv6 addresses.
        AddressFamily = "inet";
      };

      "*" = {
        IdentityFile = "~/.ssh/bernds-desktop";
        IdentitiesOnly = true;
      };
    };
  };
}
