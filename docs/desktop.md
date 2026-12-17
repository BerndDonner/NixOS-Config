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

The Plasma Login Manager's PAM service uses the common `login` stack.
The Plasma module already enables KWallet in that stack, so the existing
KWallet backend and its password-based automatic unlocking are retained
for now. OO7 is a separate, future migration; the KWallet storage links,
Git credential helper, LUKS vault and other secrets are unchanged.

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

KWallet's `ksecretd` should still own the Secret Service name. Check
automatic wallet unlocking and a normal authenticated operation; a
running service alone does not establish that the collection is unlocked.
On kitty, verify that `readlink -f ~/.local/share/kwalletd` still reports
`/secrets/kwallet`.

If the graphical login fails, use a local virtual console (Ctrl+Alt+F3)
or boot the previous generation using systemd-boot. Do not remove prior
generations until login and wallet access have been verified.
