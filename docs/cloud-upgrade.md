# Cloud: NixOS 26.11 upgrade

Cloud is a headless production Forgejo server. The shared profiles do not
alter its hostname, SSH user or keys, DHCP, GRUB, disko layout, Caddy proxy,
Forgejo settings, database location, backup schedule or secret credentials.
Do not change its `system.stateVersion` or Home Manager `home.stateVersion`
from `26.05` as part of this release upgrade. Do not run disko on the
existing server.

## Before the upgrade

The starting live system on 2026-12-18 was NixOS 26.05, Forgejo LTS 15.0.7,
PostgreSQL 17.11, with 75 GiB free on the root filesystem. The target locked
Nixpkgs revision uses Forgejo LTS 15.0.13. PostgreSQL 17 is selected
explicitly, and the PostgreSQL dump uses that same package. No major-version
database migration is intended.

All three original backup services completed successfully on 2026-12-18;
the Backblaze B2 crypt remote could list the daily Forgejo archives and the
`postgres/` directory. This is not a tested database restore or a confirmed
provider snapshot. Verify the current PostgreSQL dumps and a recoverable
backup before activating a new server generation. The original rclone
configuration and access policy are unchanged in these commits.

1. On kitty, evaluate the selected versions and build each host closure
   from the exact checkout that will be deployed. Do not update the lock
   file as part of this operation:

   ```sh
   nix eval --raw .#nixosConfigurations.cloud.config.services.forgejo.package.version
   nix eval --raw .#nixosConfigurations.cloud.config.services.postgresql.package.version
   for host in cloud kitty tracy; do
     nix build --no-link ".#nixosConfigurations.$host.config.system.build.toplevel" || break
   done
   ```

   A successful build does not activate a system. Fix any errors before
   deploying to any host.
2. On cloud, verify the existing backup services and actual files, including
   the PostgreSQL remote directory:

   ```sh
   for service in forgejo-dump forgejo-pg-dump forgejo-offsite-backup; do
       systemctl show "$service.service" -p Result -p ExecMainStatus
   done
   rclone lsf b2-crypt:postgres/ --max-depth 1
   sudo ls -lh /var/backup/forgejo/postgres
   ```

   Make a fresh recoverable backup, ideally test a restore in an isolated
   environment, and verify an available TransIP backup or snapshot and its
   recovery procedure. A NixOS generation rollback restores software and
   configuration, not mutable Forgejo or PostgreSQL state. Keep the old boot
   generation and do not garbage-collect it during the migration.
3. Keep the TransIP console and rescue access available. Arrange downtime
   and deploy only when the backup/recovery steps have been confirmed.

## Deploy on cloud

Connect as `ssh bleau@ssh.the-darkroom.org`. From the same tested NixOS-Config
checkout on cloud:

```sh
sudo nixos-rebuild boot --flake .#cloud
sudo reboot
```

This stages the new generation before restarting the machine. If the new
system cannot boot, use the provider console to select the previous GRUB
generation. If Forgejo has modified its data and the old application cannot
use it, restore the compatible application/database backup as needed rather
than assuming the boot generation rolls back the database.

## Verification

```sh
nixos-version
forgejo --version
sudo -u postgres psql -Atc 'SHOW server_version;'
systemctl --failed --no-pager
systemctl is-active sshd forgejo postgresql caddy
systemctl list-timers --all 'forgejo*' --no-pager
ms --health nix
ms --health python
```

Verify HTTPS login, existing repositories, read and authorized test pushes
over SSH, LFS where used, identity hook behavior and subsequent local and
external backups. Do not remove the old generation until these are checked.
The separate SOPS migration for the server backup credential remains a later
change, with a dedicated cloud age identity and separate recipients.
