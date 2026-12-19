# Initial installation of sisy

Sisy is the existing Contabo VPS S NVMe (Debian 12, 4 vCPU, 8 GiB
RAM, 50 GiB disk, QEMU/KVM, legacy BIOS). It starts as a headless
NixOS 26.11 host with the shared server and Home Manager base profiles.
No application services or credentials are migrated. In particular,
RustDesk, Go HTTP Server, Docker and Forgejo Actions are not installed.
Reintroduce CI and agents separately when needed.

## Network and storage

Contabo isolates public-network clients at layer 2, including clients in
the same IPv4 prefix:
https://contabo.com/blog/creating-static-routes/

Use networkd with a MAC match, an explicit /20 via the gateway and a
default route via the gateway. Suppress the automatically added connected
prefix route. The first deployment deliberately uses the currently working
IPv4 setup; the provider-assigned IPv6 subnet is not activated yet.

Disko defines GPT with a 1 MiB BIOS boot partition, 1 GiB ext4 /boot,
4 GiB swap, and remaining Btrfs storage. The separate subvolumes mount
at /, /nix, /home and /srv/agents. Snapshots are not configured and
are not a security boundary or an offsite backup. Do not separately
restore a Nix store without its corresponding database.

## Preflight (from kitty or tracy)

The installation is destructive; it replaces the entire Debian disk.
Keep a working Contabo remote console and rescue option available.
Take a provider snapshot if possible, or explicitly decide that losing
all Debian data is acceptable. Stop any running CI jobs before installation.
Review old runner registrations on their respective Forgejo/GitHub hosts;
do not copy registration credentials to the new host or this repository.

The admin account is bernd. Its authorized public key is initially a copy
of the existing cloud admin public key; verify possession of the matching
private key on the intended administration machine before installation,
or replace the host-specific public key file with the correct public key.
Do not place private keys in the repository or Nix store.

From the repository root, confirm the flake still uses the existing lock:

    nix build --no-link .#nixosConfigurations.sisy.config.system.build.toplevel
    nix eval --raw .#nixosConfigurations.sisy.config.networking.hostName

Check that the result is sisy. Check the target over the existing SSH
connection (verify its host key as usual):

    ssh root@38.242.212.82 'hostname; lsblk; readlink -f /dev/disk/by-id/scsi-0QEMU_QEMU_HARDDISK_drive-scsi0; ip link show eth0; ip route'

Compare the reported disk and MAC address to hosts/sisy/disko.nix and
hosts/sisy/networking.nix. Stop if anything differs. Check that the SSH
authentication and provider console work. A console displaying the boot
screen is not the same as a recovery login: the new system has no password
login provisioned, so verify how to boot the provider rescue environment.

## Install (only after the preflight and explicit approval)

Run from kitty or tracy, not from cloud or the target Debian shell.
This command formats sisy's disk. Never substitute any other host address.

    nix run github:nix-community/nixos-anywhere -- \
        --flake .#sisy \
        --generate-hardware-config nixos-generate-config hosts/sisy/hardware-configuration.nix \
        --build-on local \
        --target-host root@38.242.212.82

The initial hardware profile is provisional; the installer generates a
target-specific one without filesystem definitions. Review the generated
diff and retain it in Git as appropriate. Do not update unrelated inputs.
If kexec or SSH into the installer fails, stop and use the provider's
rescue/console procedure instead of guessing at disk or gateway changes.

## After installation

The SSH host key will normally change during reinstall. Verify its new
fingerprint independently (for example via the provider rescue shell
reading the installed SSH host public key) before replacing the old
known_hosts entry. Do not disable SSH host-key checking.

    ssh bernd@38.242.212.82
    hostname
    ip -4 addr
    ip -4 route
    getent hosts cache.nixos.org
    sudo -n true
    lsblk -f
    for p in / /boot /nix /home /srv/agents; do findmnt --mountpoint "$p"; done
    swapon --show
    systemctl --failed

Expect hostname sisy, the IPv4 gateway and subnet route both via
38.242.208.1, the Btrfs subvolumes, a 4 GiB swap partition, and working
passwordless admin sudo. Verify another SSH login in a second session
before closing the first. Reboot once and repeat the checks.

Routine deployment from the configuration checkout (never rerun Disko):

    nixos-rebuild switch --flake .#sisy --target-host bernd@38.242.212.82 --sudo

A kernel change is followed by a deliberate reboot. Keep the previous
boot generation available. The new user and service state is independent
of cloud; later agent/runner users must not be trusted Nix users or
members of wheel, and CI credentials must be provisioned separately.
