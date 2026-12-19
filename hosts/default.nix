{ inputs, overlays }:

let
  inherit (inputs) nixpkgs home-manager disko;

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
        [ (./. + "/${name}/configuration.nix") ]
        ++ nixpkgs.lib.optionals server [
          inputs.sops-nix.nixosModules.sops
          disko.nixosModules.disko
          (./. + "/${name}/disko.nix")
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
            home-manager.users.${user} = import (./. + "/${name}/home.nix");
          } // nixpkgs.lib.optionalAttrs server {
            donner.server.adminUser = user;
          })
        ];
    };
in
{
  kitty = mkHost { name = "kitty"; user = "bernd"; };
  tracy = mkHost { name = "tracy"; user = "bernd"; };
  cloud = mkHost { name = "cloud"; user = "bleau"; server = true; };
  sisy = mkHost { name = "sisy"; user = "bernd"; server = true; };
}
