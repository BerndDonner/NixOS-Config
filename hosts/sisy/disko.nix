{
  # DESTRUCTIVE when run in Disko's format mode: sisy's 50 GiB disk only.
  disko.devices.disk.main = {
    type = "disk";
    device = "/dev/disk/by-id/scsi-0QEMU_QEMU_HARDDISK_drive-scsi0";

    content = {
      type = "gpt";
      partitions = {
        bios = {
          size = "1M";
          type = "EF02";
          priority = 1;
        };

        boot = {
          size = "1G";
          priority = 2;
          content = {
            type = "filesystem";
            format = "ext4";
            mountpoint = "/boot";
          };
        };

        swap = {
          size = "4G";
          priority = 3;
          content = {
            type = "swap";
          };
        };

        root = {
          size = "100%";
          priority = 4;
          content = {
            type = "btrfs";
            extraArgs = [ "-f" ];

            subvolumes = {
              "/@root" = {
                mountpoint = "/";
                mountOptions = [ "compress=zstd" "noatime" ];
              };
              "/@nix" = {
                mountpoint = "/nix";
                mountOptions = [ "compress=zstd" "noatime" ];
              };
              "/@home" = {
                mountpoint = "/home";
                mountOptions = [ "compress=zstd" "noatime" ];
              };
              "/@agents" = {
                mountpoint = "/srv/agents";
                mountOptions = [ "compress=zstd" "noatime" ];
              };
            };
          };
        };
      };
    };
  };
}
