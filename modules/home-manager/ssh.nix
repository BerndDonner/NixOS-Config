{ ... }:

{
  # This is the server's PUBLIC SSH host key, not an admin/private key.
  home.file.".ssh/known_hosts_sisy".text =
    "sisy " + builtins.readFile ../../hosts/sisy/ssh_host_ed25519_key.pub;

  programs.ssh = {
    enable = true;
    enableDefaultConfig = false;

    # IP fallback: connect to ephemeral instances by IP with the disposable key.
    # Sisy is a persistent host with a dedicated pinned host key.
    extraConfig = ''
      Match originalhost *,!sisy,!38.242.212.82 exec "echo %h | grep -Eq '^([0-9]{1,3}\\.){3}[0-9]{1,3}$'"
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

      "sisy 38.242.212.82" = {
        HostName = "38.242.212.82";
        User = "bernd";
        IdentityFile = "~/.ssh/bernds-desktop";
        IdentitiesOnly = true;

        # Dedicated known-hosts file, separate from ephemeral VPS identities.
        HostKeyAlias = "sisy";
        UserKnownHostsFile = "~/.ssh/known_hosts_sisy";
        StrictHostKeyChecking = "yes";

        ControlMaster = "auto";
        ControlPath = "~/.ssh/control-%C";
        ControlPersist = "5m";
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
