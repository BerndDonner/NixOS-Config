{ ... }:

{
  # gitFull already builds the libsecret helper on Linux.
  programs.git.settings.credential.helper = "libsecret";
}
