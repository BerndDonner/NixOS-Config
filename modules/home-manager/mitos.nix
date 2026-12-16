{ config, inputs, pkgs, lib, ... }:

let
  cfg = config.donner.mitos;
  system = pkgs.stdenv.hostPlatform.system;
  mitos = inputs.mitos.packages.${system}.default;
  toml = pkgs.formats.toml { };

  # Preserve the workstation language servers and formatters. These follow
  # unstable, including the default clang-tools LLVM version.
  developmentPackages = with pkgs.unstable; [
    clang-tools
    rust-analyzer
    gopls
    bash-language-server
    dockerfile-language-server
    vscode-langservers-extracted
    texlab
    markdown-oxide
    marksman
    typescript-language-server
    prettier
    nixfmt
    nixd
    cmake-language-server
    taplo
    python312Packages.python-lsp-server
    lua-language-server
  ];

  # Match Home Manager's former Helix extraPackages behavior: expose these
  # tools only to the editor and prefer tools supplied by a project devShell.
  # The headless cloud host uses the original package without this wrapper.
  editorPackage =
    if cfg.developmentTools then
      pkgs.symlinkJoin {
        name = "mitos-wrapped-${lib.getVersion mitos}";
        paths = [ mitos ];
        preferLocalBuild = true;
        nativeBuildInputs = [ pkgs.makeWrapper ];
        postBuild = ''
          wrapProgram "$out/bin/ms" \
            --suffix PATH : ${lib.makeBinPath developmentPackages}
        '';
      }
    else
      mitos;
in
{
  options.donner.mitos.developmentTools = lib.mkEnableOption
    "the workstation Mitos language servers and formatters";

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

    xdg.configFile."mitos/languages.toml" = lib.mkIf cfg.developmentTools {
      source = toml.generate "mitos-languages.toml" {
        language-server.nixd.command = lib.getExe pkgs.unstable.nixd;

        language = [
          {
            name = "typescript";
            language-servers = [ "typescript-language-server" ];
            formatter = {
              command = lib.getExe pkgs.unstable.prettier;
              args = [ "--parser" "typescript" ];
            };
          }
          {
            name = "nix";
            language-servers = [ "nixd" ];
            formatter.command = lib.getExe pkgs.unstable.nixfmt;
          }
        ];
      };
    };
  };
}
