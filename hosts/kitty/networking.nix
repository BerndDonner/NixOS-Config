# Mobile networking and the home VPN on kitty.
{ ... }:

{
  services.resolved.enable = true;

  networking.networkmanager = {
    enable = true;
    # Keep ad-hoc Wi-Fi profiles in the encrypted vault.
    settings.keyfile.path = "/secrets/nm";

    ensureProfiles = {
      environmentFiles = [ "/secrets/wireguard/sauron.env" ];
      profiles.sauron = {
        connection = {
          id = "sauron";
          uuid = "1d42bd27-3c76-4811-98b8-debee793c465";
          type = "wireguard";
          interface-name = "sauron";
          autoconnect = false;
        };
        wireguard = {
          private-key = "$SAURON_PRIVATE_KEY";
          private-key-flags = 0;
          peer-routes = true;
        };
        "wireguard-peer.m34rNawhYn7utL/yAxeDJ1IEzjZVCDTn/eFng4HADAM=" = {
          endpoint = "4gskezh7ltftgddc.myfritz.net:53489";
          preshared-key = "$SAURON_PRESHARED_KEY";
          preshared-key-flags = 0;
          allowed-ips = "192.168.178.0/24;fd09:2b0a:7c31::/64;";
          persistent-keepalive = 25;
        };
        ipv4 = {
          method = "manual";
          address1 = "192.168.178.202/24";
          never-default = true;
          # A search domain also routes matching DNS queries to this link.
          dns = "192.168.178.1;";
          dns-search = "fritz.box;";
        };
        ipv6 = {
          method = "manual";
          address1 = "fd09:2b0a:7c31::202/64";
          never-default = true;
        };
      };
    };
  };

  systemd.services.NetworkManager.unitConfig.RequiresMountsFor = [
    "/secrets/nm"
  ];

  # Only the profile generator depends on the VPN keys, not NetworkManager.
  systemd.services.NetworkManager-ensure-profiles = {
    requires = [ "vault-directories.service" "NetworkManager.service" ];
    after = [ "vault-directories.service" "NetworkManager.service" ];
    unitConfig.RequiresMountsFor = [ "/secrets/wireguard" ];
  };
}
