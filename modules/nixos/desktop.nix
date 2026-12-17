# Shared KDE Plasma / Wayland desktop configuration for kitty and tracy.
{ pkgs, ... }:

{
  imports = [ ./oo7.nix ];

  hardware.graphics.enable = true;
  services.xserver = {
    # Plasma uses native Wayland. Its module still enables XWayland for
    # legacy applications; the standalone Xorg server is not needed.
    enable = false;
    # Shared XKB configuration is still used by Plasma and the console.
    xkb.layout = "eu";
  };

  services.displayManager.plasma-login-manager.enable = true;
  services.desktopManager.plasma6.enable = true;

  # Use the terminal from our existing unstable pin instead of Plasma's
  # default Konsole installation.
  environment.plasma6.excludePackages = [ pkgs.kdePackages.konsole ];
  environment.systemPackages = [ pkgs.unstable.kwi ];

  services.pulseaudio.enable = false;
  security.rtkit.enable = true;
  services.pipewire = {
    enable = true;
    alsa.enable = true;
    alsa.support32Bit = true;
    pulse.enable = true;
  };

  environment.sessionVariables = {
    XDG_SESSION_TYPE = "wayland";
    QT_QPA_PLATFORM = "wayland";
    GDK_BACKEND = "wayland";
    MOZ_ENABLE_WAYLAND = "1";
    OZONE_PLATFORM_HINT = "wayland";
  };

  fonts.packages = with pkgs; [
    nerd-fonts.jetbrains-mono
    nerd-fonts.symbols-only
    carlito
  ];
  fonts.enableDefaultPackages = true;
  fonts.fontDir.enable = true;
}
