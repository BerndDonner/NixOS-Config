{ ... }:

{
  # The identity was generated directly on cloud; never copy it to the store.
  # Other services can declare their own secrets without changing this module.
  sops.age = {
    keyFile = "/var/lib/sops-nix/key.txt";
    generateKey = false;
    sshKeyPaths = [ ];
  };
  sops.gnupg.sshKeyPaths = [ ];
}
