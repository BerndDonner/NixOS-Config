{ config, inputs, pkgs, lib, ... }:

let
  cfg = config.donner.mitos;
  system = pkgs.stdenv.hostPlatform.system;
  mitos = inputs.mitos.packages.${system}.default;
  toml = pkgs.formats.toml { };

  # Server administration and day-to-day text editing on every host.
  commonLanguagePackages = with pkgs.unstable; [
    bash-language-server
    shfmt
    python312Packages.python-lsp-server
    black
    markdown-oxide
    marksman
    prettier
    nixfmt
    nixd
  ];

  # Additional workstation development tools, keeping the previous LSPs.
  developmentPackages = with pkgs.unstable; [
    clang-tools
    rust-analyzer
    gopls
    dockerfile-language-server
    vscode-langservers-extracted
    texlab
    typescript-language-server
    cmake-language-server
    taplo
    lua-language-server
  ];

  languagePackages =
    commonLanguagePackages ++ lib.optionals cfg.developmentTools developmentPackages;

  # Make tools available inside Mitos without polluting general shell PATH.
  # Project devShell tools take precedence; the explicit Nix/TS overrides
  # below preserve the existing formatter choices.
  editorPackage = pkgs.symlinkJoin {
    name = "mitos-wrapped-${lib.getVersion mitos}";
    paths = [ mitos ];
    preferLocalBuild = true;
    nativeBuildInputs = [ pkgs.makeWrapper ];
    postBuild = ''
      wrapProgram "$out/bin/ms" \
        --suffix PATH : ${lib.makeBinPath languagePackages}
    '';
  };
in
{
  options.donner.mitos.developmentTools = lib.mkEnableOption
    "additional workstation Mitos language servers and formatters";

  config = {
    home.packages = [ editorPackage ];

    xdg.configFile."mitos/config.toml".source = toml.generate "mitos-config.toml" {
      theme = "gruvbox_dark_hard";

      editor = {
        format.on-save = true;
        files = {
          auto-save.focus-lost = true;
          # Built-in per-file cursor history, without any plugins.
          history = true;
        };

        bufferline.show = "multiple";
        cursor.highlight-line = true;
        cursor.shape = {
          normal = "block";
          insert = "block";
          select = "block";
        };
        line-number = "relative";
        mouse.enable = true;
        rulers.columns = [ 80 ];
        scroll.padding = 10;
        whitespace.render = "all";
        rainbow-brackets.enable = true;
        indent-guides = {
          render = true;
          character = "|";
        };

        lsp = {
          enable = true;
          messages.enable = true;
          inlay-hints.enable = true;
        };

        # Mitos has left/right sections rather than Helix's center section.
        statusline = {
          left = [ "mode" "spinner" "branch" "file-name" "file-modification-indicator" ];
          right = [
            "diagnostics"
            "selections"
            "position"
            "file-encoding"
            "file-line-ending"
            "file-type"
          ];
          separator = "│";
          mode = {
            color = true;
            normal = "NORMAL";
            insert = "INSERT";
            select = "SELECT";
          };
        };
      };
    };

    xdg.configFile."mitos/languages.toml" = {
      source = toml.generate "mitos-languages.toml" {
        language-server.nixd.command = lib.getExe pkgs.unstable.nixd;

        language = [
          {
            name = "nix";
            language-servers = [ "nixd" ];
            formatter.command = lib.getExe pkgs.unstable.nixfmt;
          }
        ] ++ lib.optionals cfg.developmentTools [
          {
            name = "typescript";
            language-servers = [ "typescript-language-server" ];
            formatter = {
              command = lib.getExe pkgs.unstable.prettier;
              args = [ "--parser" "typescript" ];
            };
          }
        ];
      };
    };
  };
}
