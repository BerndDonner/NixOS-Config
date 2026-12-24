{ pkgs }:

{
  description = "Arduino Maker Workshop: VS Code Extension mit Node.js 24 entwickeln.";
  shell = import ../../lib/electron-develop.nix {
    inherit pkgs;
    # This shell belongs to the root flake, not a consumer flake.
    checkInputs = [ ];

    symbol = "⚛";
    message = "⚛ Arduino Maker Workshop extension environment ready";
    nodejsPackage = pkgs.nodejs_24;

    # The extension host is VS Code, not a standalone Electron app.
    includeElectron = false;
    includeCode = true;
    codePackage = pkgs.vscode;

    extraPackages = [ pkgs.git ];

    extraShellHook = ''
      echo
      echo "From the AMW source checkout:"
      echo "  npm ci"
      echo "  npm --prefix vue_webview ci"
      echo "  code ."
      echo "  Run Extension (F5) starts the Extension Development Host."
    '';
  };
}
