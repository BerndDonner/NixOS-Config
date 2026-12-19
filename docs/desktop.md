# Desktop configuration

Shared by kitty and tracy. Cloud remains a headless system.

## Wayland desktop without the standalone Xorg server

Both desktop hosts use Plasma Wayland and Plasma Login Manager. The
standalone Xorg server and its default utilities are disabled via
`services.xserver.enable = false`. Plasma continues to enable XWayland
for applications which still need the X11 protocol (for example, some
Java development tools). This does not attempt to remove every X11
library or to change the editor and development-shell packages.

The legacy Xorg XP-Pen input class and `xinput_calibrator` are removed:
tracy's tablet already works under KWin Wayland, which does not use
that Xorg transformation matrix. Configure tablet mapping in Plasma
System Settings if needed. The X11-specific Firefox EGL and GLX vendor
overrides and the unrelated wlroots cursor workaround are also removed.

`services.xserver.xkb.layout = "eu"` remains the shared keyboard layout
for Plasma and the console. On tracy, `services.xserver.videoDrivers =
[ "nvidia" ]` must also remain: the NixOS NVIDIA module uses it to enable
the driver even under Wayland. The pinned module would otherwise stop
adding `nvidia`, `nvidia_modeset` and `nvidia_drm` to `boot.kernelModules`
when Xorg is disabled, so tracy now lists them explicitly. The existing
GBM, DRM modesetting, CUDA and Firefox VA-API configuration is retained.
Font directories with the historical `X11/fonts` name are left intact
for ConTeXt and other font consumers.

For the 26.11 upgrade, the pinned NVIDIA production driver is 620.73.04.
The NVIDIA module enables DRM fbdev together with modesetting, installs
its VA-API driver through `hardware.graphics.extraPackages`, and uses
kernel suspend notifiers by default with the open kernel modules and
power management enabled. No separate fbdev argument is needed. The
obsolete PAT parameter and unused DDC/CI override are removed. The
legacy VA-API-to-VDPAU translation package and duplicate CUDA toolkit
installation are also removed.

Keep the existing GBM override and Firefox VA-API module for the first
boot into 26.11; test auto-selection of GBM and Vulkan Video separately.
In particular, the existing Firefox module still disables the RDD
sandbox; replacing that workaround is a separate security improvement.

Test kitty first, then tracy. Before activating tracy, verify the
resolved configuration (the module list should include all three
NVIDIA modules):

```sh
nix eval --json .#nixosConfigurations.tracy.config.hardware.nvidia.enabled
nix eval --raw .#nixosConfigurations.tracy.config.hardware.nvidia.package.version
nix eval --json .#nixosConfigurations.tracy.config.hardware.nvidia.powerManagement.kernelSuspendNotifier
nix eval --json .#nixosConfigurations.tracy.config.boot.kernelModules
nix eval --json .#nixosConfigurations.tracy.config.programs.xwayland.enable
```

Build the boot generation locally (`sudo nixos-rebuild boot --flake
.#kitty` or `.#tracy`) and reboot only after a successful build. After
login, verify:

```sh
loginctl show-session "$XDG_SESSION_ID" -p Type
pgrep -a -x Xorg || true
pgrep -a -x Xwayland || true
```

Expect `Type=wayland` and no standalone Xorg process. XWayland may run
for compatibility. Test the keyboard layout, ordinary applications,
OO7 unlock and any XWayland-dependent development tools. On tracy,
also check `nvidia-smi`, `lsmod | grep '^nvidia'`, CUDA, accelerated video
playback and the XP-Pen's mapping and pressure in Xournal++ or Krita.
Keep the previous boot generation until these checks succeed; if
the graphical session fails, boot it from systemd-boot.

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
OO7 replaces the previous KWallet storage backend and PAM integration.
KeepSecret provides the graphical Secret Service client, while kwalletd6
remains available as an API bridge for legacy applications. See
[OO7 migration and verification](oo7.md) before upgrading either host.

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
