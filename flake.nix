{
  description = "Bernd's NixOS configuration";

  inputs = {
    # -------------------------------------------------------------------------
    # Current NixOS release
    #
    # This is also the public nixpkgs input used by external development flakes:
    #
    #   nixpkgs.follows = "nixos-config/nixpkgs";
    # -------------------------------------------------------------------------
    nixpkgs.url = "github:nixos/nixpkgs/nixos-26.11";

    home-manager.url =
      "github:nix-community/home-manager/release-26.11";

    home-manager.inputs.nixpkgs.follows = "nixpkgs";

    sops-nix.url = "github:Mic92/sops-nix";
    sops-nix.inputs.nixpkgs.follows = "nixpkgs";

    # Packages deliberately taken from unstable.
    nixpkgs-unstable.url =
      "github:nixos/nixpkgs/nixpkgs-unstable";

    # -------------------------------------------------------------------------
    # One ConTeXt source for both the productive and unpatched builds.
    # The revision is locked only in flake.lock, so nix flake update can
    # upgrade it. Review the engine patch and run the external regression
    # suite before accepting an updated source and local version marker.
    # The Git tree omits the independently pinned bootstrap/font texmf.zip.
    context-src = {
      url = "github:contextgarden/context";
      flake = false;
    };

    # Both the filter and Vim modules come from this repository. Its upstream
    # revision contains the writable-directory fix for LMTX (t-filter.mkxl).
    filter-src = {
      url = "github:adityam/filter/ca120d80cb455826ef97e97b32c2abf5ecc82ce2";
      flake = false;
    };

    # -------------------------------------------------------------------------
    # Pinned serial terminal fork, independently updateable:
    #   nix flake update tio-src
    tio-src = {
      url = "github:yabu76/tio/master_this_fork";
      flake = false;
    };

    # -------------------------------------------------------------------------
    # External modules / applications
    # -------------------------------------------------------------------------
    disko.url =
      "github:nix-community/disko";

    disko.inputs.nixpkgs.follows =
      "nixpkgs";

    # Mitos provides persistent cursor positions and sessions natively.
    # Build with the same unstable package set as the workstation LSPs.
    mitos.url = "github:mitos-editor/mitos";
    mitos.inputs.nixpkgs.follows = "nixpkgs-unstable";
  };

  outputs =
    inputs@{
      nixpkgs,
      nixpkgs-unstable,
      home-manager,
      disko,
      ...
    }:
    let
      # Used for packages and development shells.
      #
      # NixOS hosts specify their architecture explicitly in their host
      # definition below.
      system = "x86_64-linux";

      # -----------------------------------------------------------------------
      # Overlays
      # -----------------------------------------------------------------------
      overlayUnstable = final: prev: {
        unstable = import nixpkgs-unstable {
          system = final.stdenv.hostPlatform.system;
          config = final.config;
        };
      };

      # Independent Codex source pin; build dependencies from unstable.
      overlayCodex = final: prev: {
        codex = final.unstable.callPackage ./pkgs/codex/codex.nix { };
      };

      overlayPygameAvx2 =
        import ./overlays/pygame-avx2.nix;

      # One source and package builder for both variants. They differ
      # only in their local patch stack and version marker.
      # The external filter/Vim modules are fixed by a separate flake input.
      mkContextPackage = packageSet: args:
        packageSet.callPackage ./pkgs/context/luametatex.nix (
          args // {
            contextSource = inputs.context-src;
            contextRevision = inputs.context-src.rev or "unknown";
            moduleFilter = inputs.filter-src;
          }
        );

      # The productive default, including all consumers of the exported
      # overlay, is the patched engine (not the unpatched comparison build).
      overlayContext = final: prev: {
        contextLmtx = mkContextPackage final {
          enginePatches = [
            ./pkgs/context/patches/luametatex-math-glue-noautobreak.patch
          ];
          localVersion = "2026.12.16-p1";
          patchLabel = "math-glue-noautobreak";
        };
      };

      overlayTioFork = final: prev: {
        tio-fork = prev.tio.overrideAttrs (_old: {
          pname = "tio-fork";
          version = "3.9-unstable-${builtins.substring 0 8 (inputs.tio-src.rev or "unknown")}";
          src = inputs.tio-src;
        });
      };

      # Package set used by this flake's own packages and devShells.
      pkgs = import nixpkgs {
        inherit system;

        overlays = [
          overlayUnstable
          overlayCodex
          overlayPygameAvx2
          overlayContext
          overlayTioFork
        ];
      };

      # Unpatched reference of exactly the same locked source. This output
      # is for regression tests and is not included in the productive shell.
      contextUpstream = mkContextPackage pkgs {
        enginePatches = [ ];
      };

    in
    {
      # -----------------------------------------------------------------------
      # NixOS hosts
      # -----------------------------------------------------------------------
      nixosConfigurations = {
        # ---------------------------------------------------------------------
        # kitty
        # ---------------------------------------------------------------------
        kitty = nixpkgs.lib.nixosSystem {
          system = "x86_64-linux";

          modules = [
            ./hosts/kitty/configuration.nix

            home-manager.nixosModules.home-manager

            {
              nixpkgs.overlays = [
                overlayUnstable
                overlayCodex
                overlayPygameAvx2
                overlayContext
              ];

              home-manager.useGlobalPkgs = true;
              home-manager.useUserPackages = true;

              home-manager.extraSpecialArgs = {
                inherit inputs;
              };

              home-manager.users.bernd =
                import ./hosts/kitty/home.nix;
            }
          ];
        };

        # ---------------------------------------------------------------------
        # tracy
        # ---------------------------------------------------------------------
        tracy = nixpkgs.lib.nixosSystem {
          system = "x86_64-linux";

          modules = [
            ./hosts/tracy/configuration.nix
            home-manager.nixosModules.home-manager

            {
              nixpkgs.overlays = [
                overlayUnstable
                overlayCodex
                overlayPygameAvx2
                overlayContext
              ];

              home-manager.useGlobalPkgs = true;
              home-manager.useUserPackages = true;

              home-manager.extraSpecialArgs = {
                inherit inputs;
              };

              home-manager.users.bernd =
                import ./hosts/tracy/home.nix;
            }
          ];
        };

        # ---------------------------------------------------------------------
        # cloud
        #
        # NixOS 26.11, CLI/server system.
        # ---------------------------------------------------------------------
        cloud = nixpkgs.lib.nixosSystem {
          system = "x86_64-linux";

          modules = [
            ./hosts/cloud/configuration.nix
            inputs.sops-nix.nixosModules.sops

            disko.nixosModules.disko
            ./hosts/cloud/disko.nix

            home-manager.nixosModules.home-manager

            {
              nixpkgs.overlays = [
                overlayUnstable
              ];

              home-manager.useGlobalPkgs = true;
              home-manager.useUserPackages = true;

              home-manager.extraSpecialArgs = {
                inherit inputs;
              };

              home-manager.users.bleau =
                import ./hosts/cloud/home.nix;
            }
          ];
        };

        # ---------------------------------------------------------------------
        # sisy
        # NixOS 26.11, Contabo agent and build server (initial base only).
        # ---------------------------------------------------------------------
        sisy = nixpkgs.lib.nixosSystem {
          system = "x86_64-linux";

          modules = [
            ./hosts/sisy/configuration.nix
            inputs.sops-nix.nixosModules.sops

            disko.nixosModules.disko
            ./hosts/sisy/disko.nix

            home-manager.nixosModules.home-manager
            {
              nixpkgs.overlays = [
                overlayUnstable
              ];

              home-manager.useGlobalPkgs = true;
              home-manager.useUserPackages = true;

              home-manager.extraSpecialArgs = {
                inherit inputs;
              };
              home-manager.users.bernd =
                import ./hosts/sisy/home.nix;
            }
          ];
        };
      };

      # -----------------------------------------------------------------------
      # Packages
      #
      # Public flake API (one ConTeXt source, two build variants):
      #   .#context                 patched productive default, 2026.12.16-p1
      #   .#context-upstream        unpatched build of the same source
      #   .#context-sandbox-patched portable archive of the default
      #   .#context-docs            documentation archive of the default
      # -----------------------------------------------------------------------
      packages.${system} = {
        bootdev-cli =
          pkgs.callPackage ./pkgs/bootdev-cli/bootdev-cli.nix { };

        # This is *also* pkgs.contextLmtx from overlays.context.
        context = pkgs.contextLmtx;
        context-upstream = contextUpstream;

        # Exactly one portable engine: the productive, patched default.
        context-sandbox-patched = pkgs.callPackage ./pkgs/context/sandbox.nix {
          contextPackage = pkgs.contextLmtx;
        };

        context-docs = pkgs.callPackage ./pkgs/context/docs.nix {
          contextPackage = pkgs.contextLmtx;
          contextRevision = inputs.context-src.rev or "unknown";
        };

        codex = pkgs.codex;

        tio-fork = pkgs.tio-fork;
        devflake-update = import ./lib/devflake-update.nix { inherit pkgs; };
      };

      devShells.${system} = {
        darkroom-backup = import ./lib/darkroom-backup-shell.nix {
          inherit pkgs;
        };

        # Python is only needed for the bundle integrity verifier, not as a
        # system runtime dependency of ConTeXt.
        context = pkgs.mkShellNoCC {
          packages = [ pkgs.python3 ];
        };
      };

      # -----------------------------------------------------------------------
      # Reusable overlays
      #
      # Public API used by external development flakes, e.g.:
      #
      #   nixos-config.overlays.unstable
      #   nixos-config.overlays.pygame-avx2
      # -----------------------------------------------------------------------
      overlays = {
        unstable = overlayUnstable;
        codex = overlayCodex;
        pygame-avx2 = overlayPygameAvx2;
        context = overlayContext;
        tio-fork = overlayTioFork;
      };

      # -----------------------------------------------------------------------
      # Reusable development helpers
      #
      # Public API for external development flakes.
      #
      # Instead of:
      #
      #   import (nixos-config + "/lib/python-develop.nix")
      #
      # external flakes can use:
      #
      #   nixos-config.lib.mkPythonDevShell
      #   nixos-config.lib.mkArduinoDevShell
      #   nixos-config.lib.mkCDevShell
      #   nixos-config.lib.mkElectronDevShell
      # -----------------------------------------------------------------------
      lib = {
        mkSecretShellHook =
          import ./lib/secret-shell-hook.nix;

        mkArduinoDevShell = args:
          import ./lib/arduino-develop.nix (
            { tioPackage = pkgs.tio-fork; } // args
          );

        mkCDevShell =
          import ./lib/c-develop.nix;

        mkContextDevShell =
          import ./lib/context-dev.nix;

        mkElectronDevShell =
          import ./lib/electron-develop.nix;

        mkPythonDevShell =
          import ./lib/python-develop.nix;

        mkPythonVenvDevShell =
          import ./lib/python-venv-develop.nix;
      };
    };
}
