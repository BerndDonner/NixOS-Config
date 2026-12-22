# Shared host profiles

All four hosts use the same locked stable Nixpkgs and Home Manager inputs
(NixOS 26.11), and the same unstable input for selected packages. Their
original `system.stateVersion` and `home.stateVersion` are compatibility
baselines, NOT operating system versions; do not synchronize them.

`hosts/default.nix`, imported by the root flake, uses one host constructor for Home Manager wiring and the
role-specific overlays. The role also selects the SOPS and Disko modules
for servers; it does not run Disko or modify storage.

## NixOS

- `modules/nixos/base.nix`: shared Nix settings, interactive Bash/ble.sh,
  Starship, shared CLI tools and the OpenSSH server with root login disabled.
- `modules/nixos/workstation.nix`: base plus Plasma/Wayland, OO7,
  systemd-boot, Europe/Berlin local time, console and firmware tools,
  virtualization, printer support, NordVPN, exFAT support, the local
  `bernd` user and shared initrd SSH unlock and encrypted vault modules.
  `/secrets` is mounted from each workstation's local LUKS device labeled
  `NIXOS_VAULT`, using the same mount options (no idle timeout).
  If NetworkManager is enabled, its group membership and encrypted
  keyfile location are managed centrally. The WireGuard profile remains
  specific to kitty.
- `modules/nixos/server.nix`: base plus UTC, legacy BIOS/GRUB, SSH
  public-key-only access, the existing administrator (selected by the
  host constructor), passwordless admin sudo, trusted Nix user and common
  SOPS identity configuration. The admin public key is maintained in
  `keys/bernds-desktop.pub`, also used on both workstations. The extra
  workstation SSH key for lenzi remains scoped to the workstations.
  Both VPSes have independent age identities at the same local path
  `/var/lib/sops-nix/key.txt`; the public SOPS recipients remain separate.
  No desktop, local VPN, or workstation vault setup is imported by either
  server.

## Home Manager

- `modules/home-manager/base.nix`: shared Git, Mitos, tmux, Vim, fzf and bat.
- `modules/home-manager/desktop.nix`: base plus graphical packages,
  workstation language tools, SSH client settings, vault links, Secret
  Service credentials and the personal Codex configuration.
- Both workstations use a common Firefox module and existing profile path.
  The NVIDIA-specific Vulkan Video preferences are set only if the
  NVIDIA driver is enabled. Both use unstable Blender; only the NVIDIA
  workstation uses its CUDA variant. OBS likewise enables its CUDA support
  only when the NVIDIA driver is enabled, so its NVENC probe can find the
  driver libraries (nixpkgs issue #593181). These choices do not depend on
  hostname.
- Both VPSes import the base without desktop credentials or personal SSH
  keys. Cloud's existing administration endpoint is
  `ssh bleau@ssh.the-darkroom.org`. The workstation SSH alias `sisy`
  is defined once in the shared SSH module, with a pinned host key and
  an admin identity through the local vault symlink.

## Intentional remaining differences

| Area | kitty | tracy | cloud | sisy |
| --- | --- | --- | --- | --- |
| Role | Mobile workstation | Workstation | Forgejo service | Agent/build host (base) |
| Administrator | bernd | bernd | bleau | bernd |
| Kernel | 7.3 series (MT7925e workaround) | Stable default | Stable default | Stable default |
| Hardware | AMD, Bluetooth, Framework | Intel, NVIDIA CUDA, WOL | QEMU/virtio | QEMU/virtio |
| Network | NetworkManager, Wi-Fi, WireGuard | Wired DHCP with stage-1 client ID matching | Provider DHCP | Contabo static IPv4 and gateway routing |
| Storage | Btrfs, local encrypted vault | Btrfs, local encrypted vault | Existing ext4 | Btrfs, separate agent workspace |
| Compatibility baseline | 25.11 | 23.11 | 26.05 | 26.11 |

Hardware detection, device IDs, partition/subvolume layouts, existing user
names, network endpoints, service states and compatibility baselines remain
host-specific. Never copy a private identity or a keyring database merely
to make two directory trees identical. Core SSH, Git, OO7, and SOPS
configuration is already common where appropriate.

Remaining non-hardware differences to review separately:
- NetworkManager/systemd-resolved on kitty versus the working wired DHCP
  on tracy: convergence must preserve the early-boot and normal DHCP
  identity and the remote LUKS unlock path. Test locally, not over the
  network being changed.
- Btrfs mount options and subvolume layouts on the workstations originate
  in two separate installations. Evaluate compression/trim independently;
  no repartition, subvolume rename, or filesystem conversion is part of
  this refactor.
- Explicit hibernation resume device on kitty, versus the existing swap
  on tracy: verify suspend/hibernate on tracy before changing resume
  settings.
- Both workstations have the same credential-management software and
  vault directory policy; their actual keys, passwords, Wi-Fi profiles,
  WireGuard credentials and OO7 data remain local. Verify SOPS decryption
  and SSH access without exposing or copying private key material.

## CLI and editor tools

The common system packages include Python, Git, fd, ripgrep, jq, tree,
file, bc, gdu, bottom, lazygit, curl, wget, w3m, rsync, rclone, compression
tools, age, SOPS and network/system diagnostics. Home Manager manages bat
and fzf. GUI/editor-specific clipboard utilities and local filesystem,
firmware and hardware tools remain in the workstation profile. Mitos
has a common Nix/Python/Bash/Markdown language-tool environment on all
four machines; the expanded development toolchain is workstation-only.

## Deploying a shared change

Commit and push the shared configuration, then check on every deployer
that its checkout contains that commit. Rebuild each affected host
explicitly: same configuration source does NOT imply the same activated
generation. Build both workstation configurations before activation,
then locally reboot and verify the vault mount, OO7, SSH aliases,
Firefox and graphics; verify the two VPS builds before any remote
deployment. Retain the previous boot generation and live console or
SSH access, and deploy to sisy before cloud. Never run Disko for this
refactor. For cloud follow `AGENTS.md` and check Forgejo and the backup
timer after activation.
