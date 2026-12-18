# NordVPN on NixOS 26.11

Kitty and tracy use `services.nordvpn.enable` from NixOS, configured in
`modules/nixos/workstation.nix`. The client and GUI come from stable nixpkgs
(`pkgs.nordvpn`); version 6.0.2 at the time of this migration is built from
the public GPL-licensed Linux client source instead of repackaging the
vendor's proprietary Debian binaries. Future versions follow the stable
nixpkgs input through normal flake updates. The local package, custom
service and standalone `.#nordvpn` output are no longer maintained.

The NixOS module creates the `nordvpn` system user and group, enables
systemd-resolved, installs the CLI and GUI, and runs `nordvpnd.service`
with `CAP_NET_ADMIN` rather than as root. It also provides
`nordvpnd.socket` and the per-user `norduserd.service`. Bernd is a member
of the `nordvpn` group through his declarative extraGroups setting.
Reverse-path filtering is configured in loose mode, as recommended by
the nixpkgs package, rather than disabled entirely. No inbound firewall
ports are opened by our configuration.

The packaged client does not currently support Meshnet or the closed-source
NordWhisper protocol. See the [NixOS module documentation][module] and
[package definition][package]. The cloud host remains unchanged.

## One-time migration (kitty and tracy)

Run locally rather than over a connection dependent on NordVPN. The previous
daemon ran as root and used `/var/lib/nordvpn`. The new daemon uses the same
state directory under its dedicated user. systemd manages the ownership of
that directory, but state compatibility between the two distributions is not
guaranteed. Preserve the existing settings and login state for rollback; do
not delete or reinitialize the directory preemptively.

Build and install the new boot generation (replace kitty with tracy there):

```sh
sudo nixos-rebuild boot --flake .#kitty
```

If that succeeds, disconnect NordVPN if connected and take a root-only backup
before the first start of the new daemon. Reboot rather than switching directly
to avoid carrying old daemon processes or user sessions across the migration:

```sh
nordvpn disconnect
sudo systemctl stop nordvpn.service
sudo sh -c 'umask 077; tar --acls --xattrs -cpf /root/nordvpn-state-pre-26.11-$(date +%Y%m%d-%H%M%S).tar -C /var/lib nordvpn'
```

If the backup fails, investigate before rebooting. The archive may contain
authentication data; keep it private, outside Git, preferably on encrypted
storage. Then reboot:

```sh
sudo reboot
```

## Verification after reboot

Run from the normal user session:

```sh
id -nG
nordvpn --version
systemctl status nordvpnd.socket nordvpnd.service --no-pager
systemctl --user status norduserd.service --no-pager
nordvpn status
nordvpn settings
resolvectl status
```

If needed, inspect `journalctl -u nordvpnd.service -b` and
`journalctl --user -u norduserd.service -b`. Check that bernd is in the
`nordvpn` group. If the stored authentication is rejected, log in again
using the normal client. Do not assume that a successful build or an
active daemon validates the VPN's DNS, routing, or killswitch behavior.

Test connect/disconnect and the protocols actually used with the normal
uplink. Verify Internet and DNS access both with and without NordVPN,
including behavior on VPN failure if relying on the killswitch. On kitty,
test the separate FRITZ!Box WireGuard connection (`sauron`) independently
and then test coexistence if needed, following
[remote-access.md](remote-access.md).

If the migration fails, boot the previous generation locally. That
generation restores the old daemon but not the contents of its mutable
state directory. If necessary, stop the old daemon and restore the
private pre-migration archive, including ownership and permissions, before
starting it. Keep the backup until the new setup is verified.

[module]: https://github.com/NixOS/nixpkgs/blob/nixos-26.11/nixos/modules/services/networking/nordvpn.md
[package]: https://github.com/NixOS/nixpkgs/blob/nixos-26.11/pkgs/by-name/no/nordvpn/package.nix
