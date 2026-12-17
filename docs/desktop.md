# Desktop configuration

Shared by kitty and tracy. Cloud remains a headless system.

## Kwi terminal

Kwi is installed from our existing `nixpkgs-unstable` input, with no
additional package or source pin. The native KDE package was tested on
kitty, including Shift+Enter in OpenCode. Plasma's optional Konsole
application is excluded and the former custom Konsole keytab derivation
has been removed.

Home Manager sets `General/TerminalApplication=kwi` and
`General/TerminalService=org.kde.kwi.desktop` in the user's `kdeglobals`
on activation. It does not replace the entire file or manage Kwi's
appearance settings. Existing Konsole profiles are not deleted.

Use **Configure Kwi → Appearance** to select a dark terminal color
scheme, 100% background opacity, and, if desired, JetBrainsMono Nerd Font
Mono at approximately 11–12 pt. The font is already installed on both
hosts; the GUI allows adjusting the size without a rebuild.

After activation, log out and back in if needed and verify:

- Kwi launches from the application menu.
- System Settings → Default Applications selects Kwi for the terminal.
- Ctrl+Alt+T and Dolphin's external Open Terminal Here action launch Kwi.
  If a stale Konsole global shortcut conflicts, reassign it in System
  Settings → Keyboard → Shortcuts.
- Shift+Enter, clipboard and normal shell/editor/tmux usage work.

The embedded Konsole KPart in Dolphin or Kate is not part of this migration.
The user does not rely on it. Some packages may still reference Konsole
transitively; only the direct Plasma installation is excluded.

On rollback to a generation using Konsole, select Konsole as the default
terminal in System Settings again: the two mutable KDE settings do not
automatically roll back with the NixOS generation.

[Upstream Kwi project](https://invent.kde.org/utilities/kwi)

## Plasma Login Manager

The official NixOS `services.displayManager.plasma-login-manager` module
from stable nixpkgs replaces SDDM on both desktop hosts. We remove the
SDDM-specific PAM setting and the SDDM settings module. The existing
Plasma Wayland session and keyboard layout remain unchanged.

The Plasma Login Manager uses the common `login` PAM stack.
OO7 now replaces the previous KWallet backend and PAM integration;
see [OO7 migration and verification](oo7.md) before upgrading either host.

Build locally before restarting the graphical session; prefer installing
the next boot generation and rebooting over replacing a running display
manager:

```sh
sudo nixos-rebuild boot --flake .#kitty # or .#tracy
sudo reboot
```

Check that the graphical password login opens the Plasma session and that
the wallet, including existing stored credentials, is still accessible:

```sh
systemctl status plasmalogin.service --no-pager
busctl --user status org.freedesktop.secrets
```

After the OO7 migration, `oo7-daemon` should own the Secret Service
name. Check automatic keyring unlocking and an authenticated operation as
described in the [OO7 guide](oo7.md).

If the graphical login fails, use a local virtual console (Ctrl+Alt+F3)
or boot the previous generation using systemd-boot. Do not remove prior
generations until login and wallet access have been verified.

## SSH client configuration in FHS development environments

`programs.ssh` in `modules/home-manager/ssh.nix` remains the source of
truth for the SSH client settings on kitty and tracy. Home Manager
renders the configuration as before, but does not link `~/.ssh/config`
to it. Instead, the per-user activation installs the generated content
as a regular, user-owned file with mode 0600, staging the copy in the
same directory and renaming it atomically. It does not change any SSH
options, private-key links, known-host files or OO7 settings.

This avoids the ownership mismatch observed on kitty: the Nix-store
configuration appeared as UID 0 in Kwi and UID 65534 inside the
VS Code FHS environment. OpenSSH rejected the latter before starting
authentication. Its normal ownership and permission checks remain enabled.

After activation, run these checks both in Kwi and in the VS Code
integrated terminal:

```sh
test ! -L ~/.ssh/config && stat -c '%u:%g %a %U:%G %n' ~/.ssh/config
ssh -G github.com >/dev/null
```

Expect UID 1000 (`bernd`), mode 600 and successful SSH configuration
parsing. Test `git fetch --all` in an existing SSH-backed repository
inside VS Code. Other SSH errors (including those involving separate
included configuration files or keys) must be diagnosed independently.

The installed copy is writable: edit `programs.ssh` in the repository,
not the generated file, because subsequent Home Manager activations
replace it. To revert to an older generation which manages the symlink,
move the regular file aside from a local terminal before activation,
for example:

```sh
backup=$(mktemp "$HOME/.ssh/config.before-hm-rollback.XXXXXX") &&
  mv -fT -- "$HOME/.ssh/config" "$backup"
```

Keep the backup until the old generation has successfully recreated
the SSH configuration. If the older generation has already booted and
Home Manager failed due to a file collision, move the file aside and
restart `home-manager-bernd.service` locally. Never change the permissions
of a Nix-store file or disable OpenSSH's security checks.
