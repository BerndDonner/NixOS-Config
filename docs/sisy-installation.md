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

## SSH alias and SOPS provisioning

The workstation Home Manager profile provides `ssh sisy` and also matches
the persistent IPv4 address, deliberately excluding both from the Tabby
bootstrap fallback. Its dedicated known-hosts file is generated from
`hosts/sisy/ssh_host_ed25519_key.pub`, the server's public host key.
Compare the fingerprint to the independently verified server key on any
reinstallation before accepting a replacement.

The private admin key remains under /secrets on kitty/tracy; the server
has only its public authorized key. Generate sisy's own SOPS age identity
once, as root on sisy (never overwrite an existing identity):

    sudo install -d -m 0700 /var/lib/sops-nix
    sudo sh -c 'umask 077; test -e /var/lib/sops-nix/key.txt || age-keygen -o /var/lib/sops-nix/key.txt'
    sudo age-keygen -y /var/lib/sops-nix/key.txt

Only the public recipient is committed to .sops.yaml. The corresponding
rule covers secrets/sisy-*.sops.env and no other secrets. Do not run
updatekeys on existing desktop or cloud files for sisy. No private age
key is copied to or stored in the repository or Nix store.

After applying the SSH/SOPS integration commit on kitty or tracy, rebuild
the local workstation configuration to activate the alias:

    sudo nixos-rebuild switch --flake ".#$(hostname -s)"
    ssh -G sisy | grep -E '^(user |hostname |identityfile |hostkeyalias |stricthostkeychecking |userknownhostsfile )'
    ssh sisy 'hostname; sudo -n true'

Expect the desktop admin identity, hostkeyalias sisy, the dedicated
known_hosts_sisy file and strict host-key checking. The other workstation
will receive the alias on its next rebuild.

Before any actual service credential is created, prove that the local
SOPS rule and the remote private key work with a harmless dummy document:
run in the repository root on either workstation:

    (
      set -o pipefail
      printf '%s\n' SISY_SOPS_TEST=ok |
        sops encrypt --filename-override secrets/sisy-bootstrap-test.sops.env \
          --input-type dotenv --output-type dotenv |
        ssh -T sisy 'sudo -n env SOPS_AGE_KEY_FILE=/var/lib/sops-nix/key.txt sops decrypt --input-type dotenv --output-type dotenv | grep -qx SISY_SOPS_TEST=ok'
    ) && echo "Sisy SOPS recipient verified"

This test writes no private credentials and does not add a dummy secret to
the repository. It validates recipient selection and decryption, not the
sops-nix activation path for a particular service. The latter is verified
when the first real service-specific secret is declared.

## Routine deployment

From the configuration checkout (never rerun Disko):

    nix build --no-link .#nixosConfigurations.sisy.config.system.build.toplevel
    nixos-rebuild switch --flake .#sisy --target-host bernd@sisy --sudo
    ssh sisy 'hostname; nixos-version; readlink -f /run/current-system; systemctl --failed; sudo -n true'

A kernel change is followed by a deliberate reboot. Keep the previous
boot generation available. The new user and service state is independent
of cloud; later agent/runner users must not be trusted Nix users or
members of wheel, and CI credentials must be provisioned separately.
