# Shared host profiles

All four hosts use the same locked stable Nixpkgs and Home Manager inputs
(NixOS 26.11), and the same unstable input for selected packages. Their
`system.stateVersion` and `home.stateVersion` remain host-specific.

## NixOS

- `modules/nixos/base.nix`: shared Nix settings, interactive Bash/ble.sh,
  Starship, shared CLI tools and the OpenSSH server with root login disabled.
- `modules/nixos/workstation.nix`: base plus Plasma/Wayland, OO7,
  systemd-boot, Europe/Berlin local time, console and firmware tools,
  virtualization, printer support, NordVPN and the local `bernd` user.
  Kitty and tracy continue to import their own hardware, networking and
  encrypted vault settings.
- `modules/nixos/server.nix`: base plus UTC and SSH public-key-only access.
  Cloud imports its own Forgejo stack, GRUB, DHCP, storage, `bleau` user
  and administrative access policy. Sisy imports its own static Contabo
  networking, GRUB/Btrfs storage and administrative `bernd` user. It starts
  without Forgejo, Docker or agent services. No desktop, local VPN, or
  workstation vault setup is imported by either server. Both servers
  import sops-nix with independent local age identities and service-specific
  recipient rules.

## Home Manager

- `modules/home-manager/base.nix`: shared Git, Mitos, tmux, Vim, fzf and bat.
- `modules/home-manager/desktop.nix`: base plus graphical packages,
  workstation language tools, SSH client settings, vault links, Secret
  Service credentials and the personal Codex configuration.
- Cloud imports the base without desktop credentials or personal SSH keys.
  Its existing administration endpoint is `ssh bleau@ssh.the-darkroom.org`.
- Sisy also imports the base without desktop credentials. The workstations
  provide a persistent SSH alias `sisy` with its pinned public host key and
  reuse the existing admin identity through the local vault symlink. See
  [Sisy installation](sisy-installation.md).

Role imports preserve the distinct user names, authorized keys, hostnames,
bootloaders, data storage, service settings and secrets. Changes in a shared
module reach each host on its next rebuild; they do not remotely change a
running system automatically.

## CLI and editor tools

The common system packages include Python, Git, fd, ripgrep, jq, tree,
file, bc, gdu, bottom, lazygit, curl, wget, w3m, rsync, rclone, compression
tools, age, SOPS and network/system diagnostics. Home Manager manages bat
and fzf for the interactive users. GUI/editor-specific clipboard utilities,
local filesystem/firmware and hardware tools remain in the workstation
profile. Installing the age and SOPS binaries on cloud or sisy does not create an
age identity or grant access to any workstation secret.

Mitos has a common Nix/Python/Bash/Markdown language-tool environment on
all four machines. The expanded workstation toolchain remains opt-in via
`donner.mitos.developmentTools`. No package input or pin is changed.
