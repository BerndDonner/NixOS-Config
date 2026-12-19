{ ... }:

{
  # An independent identity generated on sisy itself. The private key
  # must remain outside the repository and Nix store, owned by root.
  sops.age = {
    keyFile = "/var/lib/sops-nix/key.txt";
    generateKey = false;
    sshKeyPaths = [ ];
  };
  sops.gnupg.sshKeyPaths = [ ];
}
