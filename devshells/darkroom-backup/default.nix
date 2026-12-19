{ pkgs }:

{
  description = "Verschlüsselte Forgejo-Backups anzeigen, prüfen und herunterladen (nur Lesezugriff).";
  shell = pkgs.mkShellNoCC {
    packages = with pkgs; [ sops age rclone zstd postgresql_17 jq ];
    shellHook = (import ../../lib/secret-shell-hook.nix {
      inherit pkgs;
      secretSets = [ "cloud-backup-restore" "cloud-backup-crypt" ];
    }) + ''
      # This shell only loads the read-only credential. Do not mix with the old
      # persistent rclone config or leave a plaintext configuration on disk.
      export RCLONE_CONFIG=/dev/null
      export RCLONE_CONFIG_DARKROOM_RAW_TYPE=b2
      export RCLONE_CONFIG_DARKROOM_RAW_ACCOUNT="$B2_ACCOUNT"
      export RCLONE_CONFIG_DARKROOM_RAW_KEY="$B2_KEY"
      export RCLONE_CONFIG_DARKROOM_TYPE=crypt
      export RCLONE_CONFIG_DARKROOM_REMOTE=darkroom_raw:bleau-backup-v2
      export RCLONE_CONFIG_DARKROOM_FILENAME_ENCRYPTION=standard
      export RCLONE_CONFIG_DARKROOM_DIRECTORY_NAME_ENCRYPTION=true
      export RCLONE_CONFIG_DARKROOM_PASSWORD="$CRYPT_PASSWORD"
      export RCLONE_CONFIG_DARKROOM_PASSWORD2="$CRYPT_PASSWORD2"
      unset B2_ACCOUNT B2_KEY CRYPT_PASSWORD CRYPT_PASSWORD2

      cat <<'HELP'

      The Darkroom — verschlüsselte Backups (nur Lesezugriff)

      Sicherungsstände anzeigen:
        rclone lsf darkroom: --dirs-only

      Manifest einer Sicherung lesen (Ordnername einsetzen):
        rclone cat darkroom:backup-ORDNER/manifest.json | jq

      Sicherung herunterladen (Ordnername einsetzen):
        rclone copy darkroom:backup-ORDNER ./backup-ORDNER

      Nur ein veröffentlichter Stand mit manifest.json gilt als vollständig.
      Secrets gelten nur in dieser Shell; mit exit beenden.

      HELP
    '';
  };
}
