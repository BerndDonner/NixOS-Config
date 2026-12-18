# OO7 credential storage

Both kitty and tracy use the official NixOS OO7 module from stable
nixpkgs (OO7 0.7.1 at the current pin). The Secret Service provider is
`oo7-daemon`; the login PAM stack unlocks its session keyring. The
Plasma Secret portal uses `oo7-portal`. The rest of the KDE portal
selection is unchanged.

The desktop configuration keeps the legacy KWallet API bridge (`kwalletd6`)
available on demand, while disabling the old KWallet storage backend
(`ksecretd`). KeepSecret is the graphical client for the native Secret
Service API. This supersedes the earlier third migration commit that
also disabled the bridge. Apply and verify the migration separately on
each host; test the revised configuration on kitty before activating it
on tracy.

The writable XDG data directory `~/.local/share/keyrings` is a Home
Manager out-of-store symlink to `/secrets/keyrings` on each machine's own
LUKS vault. The vault service creates it with mode 0700, and a user service
pre-start check refuses to start OO7 outside the mounted vault. Neither
the keyring files nor their contents belong in Git or the Nix store.
The two machines do not share or synchronize their keyrings.

## Phase 1: Backup and migrate, on each desktop host separately

This section describes the migration of an existing legacy wallet. After
successful verification and final cleanup (below), do not recreate or
restore the legacy storage layout.

OO7 0.7.1 includes a native KWallet importer (the default
`kwallet_migration` Cargo feature, enabled by the pinned Nixpkgs build).
It discovers `$XDG_DATA_HOME/kwalletd/*.kwl`, parses the encrypted files
using the supplied password and creates native keyrings. It writes a
`.kwl.migrated` stamp beside a successfully imported file. The source
wallet itself is retained. KDE's own third-party migrator is deliberately
disabled to avoid importing the same data twice.

See [OO7 migration code](https://github.com/linux-credentials/oo7/blob/0.7.1/server/src/migration.rs).
A migration stamp is not proof that every item was imported successfully:
the importer can skip unsupported entries. Reauthentication may be
necessary, especially for clients that use a different Secret Service
schema or a different collection. The 0.7.1 native parser converts the
entries from the .kwl file; it does not import KWallet's separate
`*_attributes.json` metadata as such. Therefore keep all those files
in the backup as well.

Before activating the first migration generation:

1. Finish any work in Chrome, Discord and other applications that store
   credentials. Disable session restoration/autostart of those
   applications for the first login to OO7. Log out of Plasma.
2. Log in using a local virtual console (Ctrl+Alt+F3), as bernd. Run:

   ```sh
   cd ~/GitHub/NixOS-Config
   ./scripts/backup-wallet-for-oo7
   ```

   The script checks the vault, refuses an existing OO7 keyring directory
   or running KWallet daemon, and copies the original wallet directory and
   kwalletrc to a private, timestamp-independent backup directory inside
   `/secrets`. Keep the printed path until verification and final cleanup.
   During kitty's migration the original wallet was in `/secrets/kwallet`;
   on tracy it remains under the user's XDG data directory. If a keyring
   directory already exists, stop and inspect it instead of deleting it
   or allowing an automatic overwrite.
3. Build the first migration generation, without switching the running
   session:

   ```sh
   sudo nixos-rebuild boot --flake .#kitty # or .#tracy
   sudo reboot
   ```

4. Log in with your password (not autologin, fingerprint or another
   passwordless authentication method). Use the existing wallet password
   if prompted by OO7. If it differs from your account password, automatic
   unlock of the imported wallet may require another prompt.

### Verify first migration

Run in a graphical terminal:

```sh
readlink -f ~/.local/share/keyrings
systemctl --user status oo7-daemon.service --no-pager
busctl --user status org.freedesktop.secrets
busctl --user get-property org.freedesktop.secrets /org/freedesktop/secrets org.freedesktop.Secret.Service Collections
busctl --user call org.freedesktop.secrets /org/freedesktop/secrets org.freedesktop.Secret.Service ReadAlias s default
journalctl --user -b -u oo7-daemon.service --no-pager
```

The link must resolve to `/secrets/keyrings` and OO7 must own
`org.freedesktop.secrets`. Look for successful imports in the journal and
check for warnings about skipped items. Do not share the full journal
without reviewing it for identifying wallet entry labels.

The native importer may expose a separate collection named `Kdewallet`
alongside the new default `Login` collection. Both are in OO7; this is not
a second provider. Use the actual paths from the Collections/ReadAlias
commands above to check each persistent collection's `Locked` property:

```sh
busctl --user get-property org.freedesktop.secrets COLLECTION_PATH org.freedesktop.Secret.Collection Locked
```

An unlocked collection reports `b false`. Verify that the imported
collection contains the expected entries (the `Items` property returns
object paths, not secret values). If the imported collection remains
locked or the migration is incomplete, stop here; do not proceed blindly.
Use KeepSecret once installed (or another native Secret Service GUI such
as Seahorse) to inspect the collections. The old KWalletManager can use the bridge,
but only displays entries compatible with the legacy KWallet schema.
Do not export plaintext passwords; treat KeepSecret's exchange files as
sensitive data, even when secret values are Base64-encoded.

Repeat on tracy before switching all clients to the next phase. During
the transition, KWallet's API bridge is available but its old storage
daemon is disabled. Clients using the bridge may search in the default
collection instead of the imported one; no guarantee is made that their
old logins will be found automatically.

## Rollback

A NixOS generation rollback does not roll back either wallet data or
mutable KDE configuration. The following legacy-storage rollback is
only possible before final cleanup, while the original encrypted wallet
and private backup still exist. In the event of problems:

- Stop credential-using applications and log out of the graphical
  session. Work from a local TTY.
- Boot the last pre-OO7 generation. Before logging back into Plasma,
  restore the saved `kwalletrc` from the vault backup, or restore the
  old KSecretD setting with `kwriteconfig6 --file kwalletrc --group KSecretD --key Enabled true`.
  Restore `Wallet/Enabled` to its original value (normally `true`).
  If no config existed before the migration,
  remove only the settings introduced by the migration, not unrelated
  wallet settings.
- Keep both encrypted databases and the original wallet files. If
  restoring old data is actually necessary, restore the backed-up copy
  while wallet services are stopped; do not blindly overwrite newer data.
- The pre-OO7 generation no longer manages the OO7 keyring link, but the
  actual keyring files remain in `/secrets/keyrings`. New credentials
  saved in OO7 after migration will not appear in the old wallet.

Do not remove the legacy wallet, migration stamps or backups until the
new keyring and all important applications have been tested.

## Phase 2: Direct Secret Service clients

Only apply and activate the second commit after the first phase has been
verified on the host. If kitty is upgraded first, keep tracy on the first
migration commit until its own data migration has completed.

- Git uses `libsecret` instead of `kwallet`. The already selected
  `gitFull` includes the helper; no new Git package or flake input.
- QtKeychain selects Libsecret via `QTKEYCHAIN_BACKEND=libsecret`.
  Qt applications that use a bundled older QtKeychain implementation
  may still need individual testing.
- Chrome and Discord select `--password-store=gnome-libsecret`.
  This selects the standard Secret Service API, not GNOME Keyring.

Before activating, close Chrome and Discord completely. Back up
irreplaceable browser profile data privately (do not export plaintext
passwords), and be prepared to reauthenticate. Existing Chromium or Electron
encrypted data may not decrypt if the new provider cannot locate the old
encryption key. If existing credentials or browser data become inaccessible,
stop and roll back just this client-switch commit; do not clear saved data
or choose the insecure `basic` backend.

Use `sudo nixos-rebuild boot --flake .#kitty` (or `.#tracy`) followed by
a reboot after a successful build. Verify the backend again, then test:

- `git config --get-all credential.helper` should show `libsecret`.
  Test a known private HTTPS repository, e.g. with `git ls-remote`; SSH
  remotes do not exercise the credential helper. Existing KWallet helper
  entries have a different schema and may require a new login. Never
  print the result of `git credential fill`.
- `printenv QTKEYCHAIN_BACKEND` should show `libsecret`. Test known Wi-Fi
  networks, SSH passphrases if applicable, and GUI applications.
- Test Chrome's existing sessions and credentials and Discord's login,
  including after a further reboot.
- Test mounting/unmounting local volumes and ordinary Dolphin usage.
- Test OO7 automatic login unlock again after a reboot, including the
  imported wallet if applications use it.

We remove the duplicate explicit Home Manager installations of KWallet
and KWalletManager; the pinned upstream NixOS Plasma module still installs
these as required system packages. Do not remove the KF6 wallet library or
build a custom Plasma package set just to reduce the closure. GitHub
Desktop is removed from Home Manager in the first commit; its existing
user data is not deleted.

### Check the remaining compatibility daemon

After using the normal applications and after a subsequent clean login:

```sh
busctl --user --acquired list | grep -E '^org\.kde\.(kwalletd[56]|ksecretd)([[:space:]]|$)' || true
```

Only acquired names are listed: activatable service files alone do not
prove that an application uses the legacy API. `ksecretd` should not
own the old storage service. If `kwalletd6` is acquired, a legacy client
may still need it. In particular, KDE Frameworks 6.32 KIO uses the old
API for saved remote credentials even though Dolphin's normal local file
operations do not need them. Local mounting authorization uses
UDisks/Polkit, not KWallet.

## Phase 3: Keep the KWallet API bridge and use KeepSecret

The revised final configuration writes the following settings to kwalletrc
on each Home Manager activation:

```ini
[Wallet]
Enabled=true
[KSecretD]
Enabled=false
[Migration]
MigrateTo3rdParty=false
```

The first setting enables the legacy client API and allows D-Bus activation
of kwalletd6, which translates legacy calls to Secret Service. The second
prevents it from starting the old KWallet storage provider. The third
keeps KDE's separate migrator disabled so it does not duplicate OO7's native
migration. See the [KWallet framework README](https://github.com/KDE/kwallet/blob/v6.32.0/README.md).
`oo7-daemon` remains the only Secret Service provider. The PAM and Secret
portal configuration and direct-client settings are unchanged. No
migration or export is required to re-enable the bridge after phase 3's
earlier disabled-bridge configuration.

Home Manager installs `kdePackages.keepsecret` from the existing stable
Nixpkgs pin. Launch `keepsecret` to manage the collections exposed by OO7;
there is no need to enable the old storage backend or run KWalletManager.
KeepSecret is a standalone application, not a replacement for the KWallet
System Settings module. Do not enable the old backend in System Settings.
The Plasma package set still supplies the KF6 wallet API and its bridge.

On kitty, a Discord started directly from an unmodified Nixpkgs checkout
initially used the compatibility API. Passing
`--password-store=gnome-libsecret` to Discord eliminated those calls and
produced direct Secret Service calls. When temporarily using `nix run`
instead of the configured package, remember to pass the same argument:

```sh
env NIXPKGS_ALLOW_UNFREE=1 nix run --impure \
  github:NixOS/nixpkgs/release-26.11#discord \
  -- --password-store=gnome-libsecret
```

This temporary command follows a moving release branch, not the locked
flake input. The system-installed Discord and Chrome already receive
the flag from phase 2. Never substitute the insecure `basic` backend.

On kitty, launching Dolphin also caused `kded6` to open the compatibility
wallet, check for a folder, and close it. No credential read or write
was observed during this test. Keeping the bridge allows applications and
KIO workers that still use the legacy API to store and retrieve credentials
through OO7. They may still need reauthentication if the old entry is in a
different collection or schema. Ordinary local file operations and
UDisks/Polkit authorization remain independent of the wallet backend.

### Activate and verify

On kitty (after verifying its OO7 migration), build the boot generation,
reboot and log in with a password. Apply the same procedure to tracy only
after validating kitty's workflows and tracy's migration. Prefer a reboot
to restarting the credential daemon during a running graphical session:

```sh
sudo nixos-rebuild boot --flake .#kitty # or .#tracy
sudo reboot
```

Then verify from a graphical terminal:

```sh
kreadconfig6 --file kwalletrc --group Wallet --key Enabled
kreadconfig6 --file kwalletrc --group KSecretD --key Enabled
kreadconfig6 --file kwalletrc --group Migration --key MigrateTo3rdParty
busctl --user status org.freedesktop.secrets
busctl --user --acquired list | grep -E '^org\.kde\.(kwalletd[56]|ksecretd)([[:space:]]|$)' || true
pgrep -u "$(id -u)" -x ksecretd || true
```

The three configuration values must be `true`, `false`, `false`, respectively.
The Secret Service owner must be `oo7-daemon`. `kwalletd6` may appear once a
legacy application uses the bridge; this is expected, not a second storage
provider. No `ksecretd` process or acquired `ksecretd` name is expected.
Repeat the checks after using normal applications. If ksecretd starts or
another provider owns the Secret Service name, stop testing and investigate.

Retest login unlock, Wi-Fi, SSH passphrases, Git HTTPS, Chrome, Discord,
VS Code/Continue secret storage if used, and local and remote Dolphin
workflows. In KeepSecret verify the expected collections and create a
clearly identified dummy entry (not a real credential). After another reboot,
confirm that it persists and delete just that test entry. Confirm the
`/secrets/keyrings` symlink and the unlocked collections as in phase 1.

### Roll back the bridge reactivation alone

If the reactivated bridge introduces a regression, boot the previous
OO7 generation with the disabled bridge (or revert this change and build
a boot generation). This retains OO7 and its existing data. Since Home
Manager writes a mutable kwalletrc, verify the expected settings before
logging back into Plasma. If necessary, in a local TTY explicitly disable
the bridge again:

```sh
kwriteconfig6 --file kwalletrc --group Wallet --key Enabled false
```

Keep `KSecretD/Enabled=false`, `Migration/MigrateTo3rdParty=false` and
OO7 enabled. Do not remove any keyring data. Do not roll back to the
old storage backend just to disable the compatibility API.

## Final cleanup after successful migration (per host)

OO7 is the only persistent credential storage backend for the desktop
secret APIs. The `Kdewallet` collection in KeepSecret is an OO7 keyring,
not the old KWallet file format. Keep the native `/secrets/keyrings`
directory and its contents, including both `kdewallet.keyring` and
`login.keyring`. The legacy API bridge and its configuration remain enabled.

Before removing any legacy files, decrypt and compare the actual values
of **every entry** in both the original `.kwl` and its migration backup
with the corresponding OO7 entries. Differing encrypted file bytes do not
necessarily mean differing decoded values. Verify that important clients
can use the imported secrets: in particular, Plasma-NM 6.8 uses QtKeychain
and the libsecret backend looks for `type=plaintext` (or `base64`), whereas
an old NetworkManager map is imported with `type=map`. For agent-owned Wi-Fi
profiles, copy the validated JSON map into a new plaintext item with the
same `server` and `user` attributes, without overwriting an existing new
credential. Verify the copied value and test the connection when available.
The original OO7 map may remain available to legacy clients.

On kitty, the original and backup wallets were independently decrypted
and all eight entries in each matched their OO7 counterparts. The three
Wi-Fi entries requiring conversion were also copied and fully compared.
Do not treat this host-specific result as verification on tracy.

The vault service no longer creates `/secrets/kwallet` or the unused
`/secrets/git` directory, and kitty's Home Manager configuration no longer
links `~/.local/share/kwalletd` to the old vault directory. Apply the new
configuration before removing the old paths. It deliberately performs
**no automatic deletion** of credential files, especially on tracy.

After a successful login and verification of the mounted vault, Secret
Service provider, native keyrings and removal of the old Home Manager
link, manually delete the verified legacy `.kwl`, `.salt`, migration stamp,
attributes file, and the corresponding `kwallet-migration-*` backup on
that host only. Inspect the paths before deleting them; never use a glob
that could select an unverified backup. Remove the empty `/secrets/git`
directory with `rmdir` only. Do not retain an archive of the legacy format
once verification is complete. A rollback to a pre-OO7 generation can no
longer recover those deleted wallet files.

On tracy, retain any existing original wallet and migration backup until
its own migration and content verification are complete. The one-time
backup utility remains available for that transition. The final cleanup
must not delete or relocate any native keyrings, NetworkManager profiles,
WireGuard data, SSH keys, age keys, or rclone configuration.
