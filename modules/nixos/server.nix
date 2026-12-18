# Headless server profile. Applications, storage and users are host-specific.
{ ... }:

{
  imports = [ ./base.nix ];

  time.timeZone = "UTC";

  # Administrative access is by SSH key only.
  services.openssh.settings = {
    PasswordAuthentication = false;
    KbdInteractiveAuthentication = false;
  };
}
