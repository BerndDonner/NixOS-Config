# Remote access to tracy from kitty

The FRITZ!Box (Sauron) terminates WireGuard independently of either host's
boot state. Kitty uses a manually activated, declaratively defined NetworkManager
profile. Only the home IPv4 subnet and IPv6 ULA subnet traverse the tunnel.
`systemd-resolved` routes `fritz.box` DNS requests to Sauron and uses the
search domain for short names. Ordinary Internet traffic and DNS remain on the
uplink. Test these assumptions after deployment.

## Secrets and profile ownership

`hosts/kitty/networking.nix` is the source of truth for the VPN profile.
NixOS' NetworkManager-ensure-profiles service substitutes two variables at
runtime from `/secrets/wireguard/sauron.env` and writes the root-only keyfile
under `/run/NetworkManager/system-connections/`. Do not edit the managed profile
in KDE or with nmcli modify: this can create a persistent override. Ordinary
Wi-Fi profiles remain writable under `/secrets/nm` as before.

The vault file must be root:root, mode 0600, with these two entries:

```ini
SAURON_PRIVATE_KEY=<client private key>
SAURON_PRESHARED_KEY=<peer preshared key>
```

Never put the real values in Git, a Nix expression, the Nix store, command-line
arguments, or chat. Back up the vault securely. On reinstall, restore this file
before activating the configuration. The normal Wi-Fi connection does not
require the VPN key file (the profile generator alone will fail if it is missing).

## One-time migration on kitty

Run locally, not through an SSH session depending on the tunnel. Keep the
hotspot or another ordinary uplink connected. Build the new configuration
before disconnecting the working VPN:

```sh
git add hosts/kitty/networking.nix docs/remote-access.md
sudo nixos-rebuild build --flake .#kitty
```

If the imported `/secrets/nm/sauron.nmconnection` still exists, extract both
keys directly inside the vault. This does not print the keys or put them in
shell history. The script refuses to overwrite an existing env file or accept
unexpected key contents.

```sh
sudo bash -s <<'SH'
set -euo pipefail
umask 077
findmnt --mountpoint /secrets --types ext4 >/dev/null
install -d -o root -g root -m 0700 /secrets/wireguard
src=/secrets/nm/sauron.nmconnection
dst=/secrets/wireguard/sauron.env
private=$(sed -n 's/^private-key=//p' "$src")
psk=$(sed -n 's/^preshared-key=//p' "$src")
[[ $private =~ ^[A-Za-z0-9+/]{43}=$ && $psk =~ ^[A-Za-z0-9+/]{43}=$ ]] || {
  echo 'Unexpected or missing WireGuard keys; migration aborted.' >&2
  exit 1
}
set -o noclobber
printf 'SAURON_PRIVATE_KEY=%s\nSAURON_PRESHARED_KEY=%s\n' "$private" "$psk" > "$dst"
SH
```

If provisioning a new client instead, obtain its two keys from the FRITZ!Box
export and update the public profile parameters in Nix. Create the env file
locally under the mounted vault, without exposing keys in terminal history.

Disconnect the test VPN and move its old profile out of the NetworkManager
keyfile directory (keep it encrypted as a temporary rollback copy):

```sh
nmcli connection down sauron
sudo test ! -e /secrets/wireguard/sauron.imported.nmconnection &&
  sudo mv /secrets/nm/sauron.nmconnection /secrets/wireguard/sauron.imported.nmconnection &&
  sudo nmcli connection reload &&
  sudo nixos-rebuild switch --flake .#kitty
```

If the move fails, stop and investigate before switching. Reboot locally to
verify the resolver and runtime profile from a clean start. If necessary,
inspect `systemctl status NetworkManager-ensure-profiles` and restart that
service to regenerate the profile; do not print the generated keyfile.

## Verification over the phone hotspot

```sh
nmcli -f NAME,UUID,TYPE,DEVICE,FILENAME connection show
systemctl is-active systemd-resolved
nmcli connection up sauron
resolvectl status sauron
resolvectl status wlp192s0
resolvectl query tracy.fritz.box
resolvectl query github.com
getent ahostsv4 tracy
ip route get 192.168.178.1
ip route get 1.1.1.1
ip -6 route get 2606:4700:4700::1111
ping -c 3 192.168.178.1
ssh bernd@tracy
```

Expect the managed profile in `/run`, `fritz.box` on `sauron` and DNS
DefaultRoute=no for that interface, ordinary Internet routes on the hotspot,
and successful LAN access. Test normal Internet DNS with the VPN both on and
off, and test local DNS with the VPN off at home. If NordVPN is active, test
separately with it off before investigating any coexistence issues. See
[NordVPN migration and verification](nordvpn.md) for the NixOS 26.11 module.

The router currently returns two IPv4 addresses for `tracy.fritz.box`.
Split DNS does not fix stale or duplicate DHCP/DNS records. Once the router
has a unique valid record, test wake-up via its LAN web UI and remote unlock:

```sh
ssh -tt -p 2222 root@tracy
ssh bernd@tracy
```

Verify the separate initrd and normal SSH host keys independently; see
[initrd-ssh-unlock.md](initrd-ssh-unlock.md). Numeric IPs match the ephemeral
cloud SSH settings in this repository; do not rely on that policy to enroll
or verify the initrd key. Do not expose either SSH port to the Internet.

After a successful reboot and full remote-access test, remove the temporary
rollback copy from the vault. Remove any remaining downloaded plaintext
WireGuard export from the home directory. Deleting the export is not a
secure erase of old SSD blocks; rotate keys if there was actual exposure.

## Rollback

On kitty locally, deactivate the VPN, switch to the previous NixOS generation
and reboot. The generated runtime profile will disappear. Restore the saved
imported keyfile to `/secrets/nm/sauron.nmconnection` and reload NetworkManager.
The env file may remain in the encrypted vault for a later retry.
