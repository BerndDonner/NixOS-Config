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
when Xorg is disabled, so tracy lists them explicitly. DRM modesetting
and CUDA configuration are retained.
Font directories with the historical `X11/fonts` name are left intact
for ConTeXt and other font consumers.

For the 26.11 upgrade, the pinned NVIDIA production driver is 620.73.04.
The NVIDIA module enables DRM fbdev together with modesetting and uses
kernel suspend notifiers by default with the open kernel modules and
power management enabled. No separate fbdev argument is needed. The
obsolete PAT parameter and unused DDC/CI override are removed. The
legacy VA-API-to-VDPAU translation package and duplicate CUDA toolkit
installation are also removed.

Remove the global `GBM_BACKEND=nvidia-drm` override separately from the
26.11 upgrade and Firefox Vulkan Video migration. Verify automatic GBM
backend selection by rebooting, confirming a working Plasma Wayland
session and checking KWin in `nvidia-smi`. In a new login,
`printenv GBM_BACKEND` should have no output. Recheck Firefox hardware
video decoding and XWayland applications. If graphical login fails,
boot the previous NixOS generation from systemd-boot. The Firefox
VA-API workaround is replaced with native Vulkan Video (see below).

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

## Firefox Vulkan Video on tracy

Firefox 162.0 with NVIDIA 620.73.04 was tested in a separate profile
with the RDD sandbox override unset: the NVIDIA video decoder showed 22–47%
utilization during a 4K60 VP9 stream. The release browser still blocklists
Vulkan hardware video decoding by default, so the three tested
preferences are set via Home Manager's Firefox policy:

- `media.hardware-video-decoding-vulkan.enabled = true`
- `media.hardware-video-decoding-vulkan.direct-export.enabled = true`
- `media.hardware-video-decoding-vulkan.force-enabled = true`

The policy applies to all profiles; Home Manager neither creates a
managed profile nor replaces the existing profile files. The preferences are locked
to make the configuration reproducible. Firefox may display the
"managed by your organization" notice as a result. Kitty uses the same
Home Manager Firefox module and legacy profile location, without these
NVIDIA-specific preferences.

With `hardware.nvidia.videoAcceleration = false`, NixOS no longer adds
the NVIDIA-specific VA-API translation driver to its graphics packages.
The old local VA-API module and its global environment overrides
(`NVD_BACKEND` and `MOZ_DISABLE_RDD_SANDBOX`) are removed. Native NVDEC and
CUDA in other applications are unaffected, but clients relying on the
third-party VA-API bridge (including browser video decoding outside
Firefox) may fall back to software decoding.

Reboot after activation to clear the old session environment. In a
fresh login, verify:

```sh
printenv MOZ_DISABLE_RDD_SANDBOX || true
printenv NVD_BACKEND || true
nvidia-smi dmon -s u
```

The two environment variables should be absent. In Firefox,
`about:policies` should show the three Preferences policies and
`about:config` should report them as true and locked. In
`about:support`, Vulkan video decoding should report the user
force-enable override; the default release blocklist may still appear
in the decision log. Verify actual decoder activity in the `dec`
column while streaming video and check playback for artifacts or
dropped frames. The forced preferences are temporary workarounds until
upstream enables and stabilizes the feature in release builds. Revisit
them when Firefox and driver versions change.

## Kdenlive video editing

Both workstations install `pkgs.kdePackages.kdenlive` from the existing
stable nixpkgs pin through the shared Home Manager package list. The pinned
package uses FFmpeg and MLT with NVENC/NVDEC support and the driver runpath
already present. Do not copy the OBS-specific CUDA override to Kdenlive,
change `hardware.nvidia.videoAcceleration`, or enable CUDA globally.

On tracy, select an NVENC render profile (for example H.264 with
`h264_nvenc`), export a short clip and monitor the GPU while rendering:

```bash
nvidia-smi dmon -s u
```

The `enc` column should show activity. On kitty, an AMD VA-API render
profile (such as `h264_vaapi`) can be tested if Kdenlive offers it and the
installed graphics driver supports it. A CPU encoder remains available
on both hosts. Hardware encoding does not imply GPU acceleration of all
filters, transitions or compositing. Verify the actual encoding on each
host before relying on it; no application-specific driver workaround is
currently needed for Kdenlive.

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
