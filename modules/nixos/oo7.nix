# Credential storage shared by the two Plasma desktop hosts.
{ lib, pkgs, ... }:

let
  vaultCheck = pkgs.writeShellScript "oo7-vault-check" ''
    keyrings="''${XDG_DATA_HOME:-$HOME/.local/share}/keyrings"
    if ! [ -L "$keyrings" ] ||
       ! [ "$(${pkgs.coreutils}/bin/realpath -e -- "$keyrings")" = /secrets/keyrings ] ||
       ! ${pkgs.util-linux}/bin/findmnt --mountpoint /secrets --types ext4 >/dev/null; then
      echo "OO7: keyrings directory is not linked into the mounted vault" >&2
      exit 1
    fi
  '';
in
{
  # The upstream module starts oo7-daemon and enables pam_oo7 in the
  # login stack, which Plasma Login Manager includes.
  services.oo7.enable = true;

  # Do not let the previous PAM stack start ksecretd.
  security.pam.services.login.kwallet.enable = lib.mkForce false;
  security.pam.services.kde.kwallet.enable = lib.mkForce false;

  # Preserve the Plasma 6.8 portal selection, except for Secret.
  # The official oo7 module installs the oo7-portal backend.
  xdg.portal.config.kde = {
    default = [ "kde" ];
    "org.freedesktop.impl.portal.Settings" = [ "kde" "gtk" ];
    "org.freedesktop.impl.portal.Notification" = [ "plasmanotify" ];
    "org.freedesktop.impl.portal.Secret" = [ "oo7-portal" ];
  };

  # Fail closed if Home Manager did not link the keyring directory into
  # the mounted vault. Do not initialize a fresh database in the home
  # directory. Only bernd has access to this machine's private vault.
  systemd.user.services.oo7-daemon = {
    unitConfig.ConditionUser = "bernd";
    serviceConfig.ExecStartPre = "${vaultCheck}";
  };

  # QtKeychain 0.17 supports an explicit backend override. This also
  # applies to Plasma NetworkManager and KSSHAskPass on Plasma 6.8.
  environment.sessionVariables.QTKEYCHAIN_BACKEND = "libsecret";

  # Make secret-tool available for Secret Service diagnostics.
  environment.systemPackages = [ pkgs.libsecret ];

  # The target for Home Manager's out-of-store link must exist on the
  # encrypted filesystem before Home Manager activates at boot.
  systemd.services.home-manager-bernd = {
    requires = [ "vault-directories.service" ];
    after = [ "vault-directories.service" ];
  };
}
