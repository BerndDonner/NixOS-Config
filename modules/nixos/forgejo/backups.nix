{ config, lib, pkgs, ... }:

let
  cfg = config.services.forgejo;
  backupRoot = "/var/backup/darkroom-v2";
  backupUser = "darkroom-backup";
  worker = "${pkgs.python3}/bin/python3 ${../../../scripts/darkroom-backup.py}";
  uploadFile = ../../../secrets/cloud-backup-upload.sops.env;
  cryptFile = ../../../secrets/cloud-backup-crypt.sops.env;
  secret = sopsFile: key: { inherit sopsFile key; format = "dotenv"; };
  placeholder = config.sops.placeholder;
in
{
  # The worker owns no Forgejo or PostgreSQL state. Only backup staging is shared.
  users.groups.${backupUser} = { };
  users.users.${backupUser} = {
    isSystemUser = true;
    group = backupUser;
  };
  systemd.tmpfiles.rules = [
    "d ${backupRoot} 2770 root ${backupUser} -"
  ];

  sops.secrets = {
    "darkroom/upload/account" = secret uploadFile "B2_ACCOUNT";
    "darkroom/upload/key" = secret uploadFile "B2_KEY";
    "darkroom/crypt/password" = secret cryptFile "CRYPT_PASSWORD";
    "darkroom/crypt/password2" = secret cryptFile "CRYPT_PASSWORD2";
  };
  # The read-only key is intentionally not declared on cloud. Root owns the
  # rendered config; systemd makes it available only to the upload worker.
  sops.templates."darkroom-rclone.conf" = {
    owner = "root";
    group = "root";
    mode = "0600";
    content = ''
      [darkroom_raw]
      type = b2
      account = ${placeholder."darkroom/upload/account"}
      key = ${placeholder."darkroom/upload/key"}

      [darkroom]
      type = crypt
      remote = darkroom_raw:bleau-backup-v2
      filename_encryption = standard
      directory_name_encryption = true
      password = ${placeholder."darkroom/crypt/password"}
      password2 = ${placeholder."darkroom/crypt/password2"}
    '';
  };

  systemd.services.forgejo-backup-prepare = {
    description = "Prepare paired Forgejo and PostgreSQL backup when due";
    after = [ "forgejo.service" "postgresql.service" ];
    requires = [ "forgejo.service" "postgresql.service" ];
    path = [ cfg.package config.services.postgresql.package pkgs.git pkgs.zstd ];
    serviceConfig = {
      Type = "oneshot";
      User = cfg.user;
      Group = cfg.group;
      SupplementaryGroups = [ backupUser ];
      UMask = "0007";
      TimeoutStartSec = "2h";
      WorkingDirectory = cfg.stateDir;
    };
    script = ''
      exec ${worker} prepare ${lib.escapeShellArg backupRoot} \
        ${lib.escapeShellArg cfg.repositoryRoot} ${lib.escapeShellArg cfg.stateDir} \
        ${lib.escapeShellArg "${cfg.customDir}/conf/app.ini"} \
        ${lib.escapeShellArg cfg.database.name} ${lib.escapeShellArg cfg.database.user} \
        ${lib.escapeShellArg (if cfg.database.socket == null then "/run/postgresql" else cfg.database.socket)}
    '';
  };

  systemd.services.forgejo-backup-upload = {
    description = "Publish and verify immutable encrypted Forgejo backup";
    wants = [ "network-online.target" ];
    after = [ "network-online.target" ];
    path = [ pkgs.rclone ];
    serviceConfig = {
      Type = "oneshot";
      User = backupUser;
      Group = backupUser;
      UMask = "0007";
      TimeoutStartSec = "2h";
      LoadCredential = [ "rclone.conf:${config.sops.templates."darkroom-rclone.conf".path}" ];
      NoNewPrivileges = true;
      PrivateTmp = true;
      PrivateDevices = true;
      ProtectSystem = "strict";
      ProtectHome = true;
      ProtectKernelTunables = true;
      ProtectKernelModules = true;
      ProtectControlGroups = true;
      RestrictSUIDSGID = true;
      CapabilityBoundingSet = "";
      RestrictAddressFamilies = [ "AF_UNIX" "AF_INET" "AF_INET6" "AF_NETLINK" ];
      ReadWritePaths = [ backupRoot ];
    };
    script = ''
      exec ${worker} upload ${lib.escapeShellArg backupRoot}
    '';
  };

  # Only coordination needs root. Never process repository data or upload as root.
  # Start workers sequentially, so a failed preparation cannot publish a dump.
  systemd.services.forgejo-offsite-backup = {
    description = "Daily Forgejo backup check and offsite transfer";
    serviceConfig = {
      Type = "oneshot";
      TimeoutStartSec = "5h";
    };
    script = ''
      set -euo pipefail
      ${pkgs.systemd}/bin/systemctl start forgejo-backup-prepare.service
      ${pkgs.systemd}/bin/systemctl start forgejo-backup-upload.service
    '';
  };

  systemd.timers.forgejo-offsite-backup = {
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnCalendar = "*-*-* 03:50:00";
      Persistent = true;
      Unit = "forgejo-offsite-backup.service";
    };
  };
}
