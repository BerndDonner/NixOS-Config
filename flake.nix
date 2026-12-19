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

      overlays = import ./overlays { inherit inputs; };

      # Package set used by this flake's own packages and devShells.
      pkgs = import nixpkgs {
        inherit system;

        overlays = [
          overlays.unstable
          overlays.codex
          overlays.pygame-avx2
          overlays.context
          overlays.tio-fork
        ];
      };

      # One constructor for every managed host. Select the role once;
      # do not duplicate the Home Manager wiring or role overlays.
      mkHost =
        {
          name,
          user,
          server ? false,
        }:
        nixpkgs.lib.nixosSystem {
          system = "x86_64-linux";

          modules =
            [ (./hosts + "/${name}/configuration.nix") ]
            ++ nixpkgs.lib.optionals server [
              inputs.sops-nix.nixosModules.sops
              disko.nixosModules.disko
              (./hosts + "/${name}/disko.nix")
            ]
            ++ [
              home-manager.nixosModules.home-manager
              ({
                nixpkgs.overlays =
                  [ overlays.unstable ]
                  ++ nixpkgs.lib.optionals (!server) [
                    overlays.codex
                    overlays.pygame-avx2
                    overlays.context
                  ];

                home-manager.useGlobalPkgs = true;
                home-manager.useUserPackages = true;
                home-manager.extraSpecialArgs = { inherit inputs; };
                home-manager.users.${user} = import (./hosts + "/${name}/home.nix");
              } // nixpkgs.lib.optionalAttrs server {
                donner.server.adminUser = user;
              })
            ];
        };

    in
    {
      # -----------------------------------------------------------------------
      # NixOS hosts
      # -----------------------------------------------------------------------
      nixosConfigurations = {
        kitty = mkHost { name = "kitty"; user = "bernd"; };
        tracy = mkHost { name = "tracy"; user = "bernd"; };
        cloud = mkHost { name = "cloud"; user = "bleau"; server = true; };
        sisy = mkHost { name = "sisy"; user = "bernd"; server = true; };
      };

      packages.${system} = import ./pkgs { inherit inputs pkgs; };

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

      inherit overlays;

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
