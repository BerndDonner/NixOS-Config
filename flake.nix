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

        # The named AMW extension development shell uses native VS Code.
        # Do not enable all unfree packages for the root flake.
        config.allowUnfreePredicate = pkg: nixpkgs.lib.getName pkg == "vscode";

        overlays = [
          overlays.unstable
          overlays.codex
          overlays.context
          overlays.tio-fork
        ];
      };
      nixosConfs = import ./hosts { inherit inputs overlays; };
    in
    {
      nixosConfigurations = nixosConfs;

      apps.${system}.smoke-test = import ./lib/config-smoke-test.nix {
        inherit pkgs;
        hosts = builtins.attrNames nixosConfs;
      };

      packages.${system} = import ./pkgs { inherit inputs pkgs; };

      devShells.${system} = import ./devshells { inherit pkgs; };

      inherit overlays;

      lib = import ./lib { inherit pkgs; };
    };
}
