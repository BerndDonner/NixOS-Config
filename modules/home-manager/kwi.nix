{ config, lib, pkgs, ... }:

let
  kwriteconfig = lib.getExe' pkgs.kdePackages.kconfig "kwriteconfig6";
  kdeglobals = lib.escapeShellArg "${config.xdg.configHome}/kdeglobals";
in
{
  # Plasma reads both keys when launching the preferred terminal. Update only
  # these entries; keep kdeglobals and Kwi's own GUI settings user-writable.
  home.activation.setDefaultTerminal = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
    run ${kwriteconfig} --file ${kdeglobals} --group General --key TerminalApplication kwi
    run ${kwriteconfig} --file ${kdeglobals} --group General --key TerminalService org.kde.kwi.desktop
  '';
}
