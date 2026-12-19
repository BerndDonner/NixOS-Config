{ ... }:

{
  networking.useDHCP = false;

  # Match the virtual NIC by its MAC rather than the Debian interface name.
  systemd.network.enable = true;
  services.resolved.enable = true;

  systemd.network.networks."10-contabo" = {
    matchConfig.MACAddress = "00:50:56:4c:c0:61";

    networkConfig = {
      DHCP = "no";
      IPv6AcceptRA = false;
      LinkLocalAddressing = "no";
    };

    addresses = [
      {
        Address = "38.242.212.82/20";
        # Contabo disallows direct L2 communication between tenants even in
        # the same public IPv4 subnet. Do not install a connected /20 route.
        AddPrefixRoute = false;
      }
    ];

    routes = [
      {
        Destination = "38.242.208.0/20";
        Gateway = "38.242.208.1";
        GatewayOnLink = true;
      }
      {
        Destination = "0.0.0.0/0";
        Gateway = "38.242.208.1";
        GatewayOnLink = true;
      }
    ];

    dns = [ "161.97.189.52" "161.97.189.51" ];
    linkConfig.RequiredForOnline = "routable";
  };

  # Debian currently has no active IPv6 address or route. Preserve the
  # working IPv4-only setup for the initial migration; enable IPv6 separately.
}
