{ config, lib, pkgs, ... }:

let
  kwriteconfig = lib.getExe' pkgs.kdePackages.kconfig "kwriteconfig6";
  kwalletrc = lib.escapeShellArg "${config.xdg.configHome}/kwalletrc";
in
{
  # OO7 writes to XDG_DATA_HOME/keyrings (including v1/).
  # Keep the entire directory writable inside the LUKS vault.
  home.file."${config.xdg.dataHome}/keyrings".source =
    config.lib.file.mkOutOfStoreSymlink "/secrets/keyrings";

  # OO7 0.7.1 already discovers and imports legacy .kwl files itself.
  # Disable KDE's own migrator to avoid importing the same wallet twice.
  # Keep kwalletrc writable and preserve the rest of the user's settings.
  home.activation.configureOO7 = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
    run ${kwriteconfig} --file ${kwalletrc} --group KSecretD --key Enabled false
    run ${kwriteconfig} --file ${kwalletrc} --group Migration --key MigrateTo3rdParty false
    # Allow legacy KWallet clients to use the Secret Service API via kwalletd6.
    # KSecretD remains disabled; OO7 is still the only storage backend.
    run ${kwriteconfig} --file ${kwalletrc} --group Wallet --key Enabled true
  '';
}
