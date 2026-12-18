{ config, lib, ... }:

let
  webDomain = config.services.forgejo.settings.server.DOMAIN;
  httpAddr = config.services.forgejo.settings.server.HTTP_ADDR;
  httpPort = toString config.services.forgejo.settings.server.HTTP_PORT;
in
{
  # git.the-darkroom.org is DNS-only at Cloudflare, so Caddy talks directly to
  # the ACME CA and terminates TLS on cloud. WebSockets are handled by Caddy's
  # reverse_proxy automatically.
  services.caddy = {
    enable = true;

    virtualHosts.${webDomain}.extraConfig = ''
      encode zstd gzip
      reverse_proxy ${httpAddr}:${httpPort}
    '';
  };

  # Caddy needs its state directory for certificates, but not users' homes
  # or writable system paths. Keep the module's existing bind capabilities.
  systemd.services.caddy.serviceConfig = {
    NoNewPrivileges = true;
    PrivateTmp = true;
    PrivateDevices = true;
    ProtectSystem = lib.mkForce "strict";
    ProtectHome = lib.mkForce true;
    ProtectKernelTunables = true;
    ProtectKernelModules = true;
    ProtectControlGroups = true;
    RestrictSUIDSGID = true;
    ReadWritePaths = [ config.services.caddy.dataDir ];
  };

  networking.firewall.allowedTCPPorts = [
    80
    443
  ];
}
