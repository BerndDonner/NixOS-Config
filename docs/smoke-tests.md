# Smoke tests for consumer flakes

The project defines `apps.${system}.smoke-test`. A maintenance tool only
runs that app from the local flake directory and checks its exit status.
Use the already locked inputs, not an update as part of the test:

```bash
nix run --no-update-lock-file .#smoke-test
```

## DevShells

Reuse the regular DevShell, including its shell hooks, environment, and
configured credentials. Do not define a separate test environment or a second
list of dependencies. Use the project's existing test or build command:

```nix
apps.${system}.smoke-test = nixos-config.lib.mkSmokeTest {
  inherit pkgs;
  command = [ "python" "-m" "pytest" "-q" ];
};
```

`command` is an executable followed by arguments, not a shell command string.
The default shell is `default`; set `shell = "cli";` (or another named
shell) if that is the actual working environment. Set `shell = null;` for a
command that should run outside a DevShell. For multiple steps, use the
project's existing script or supply a small script as the executable. The app
runs against the local checkout, not a read-only Nix store copy of the project.
It uses the host `nix` CLI, does not update pins, and requires a `flake.lock`.
The exit status is checked, including detection of a shell hook that exits
successfully before the test command runs. This is a noninteractive shell
start, so it does not test the user's Bash prompt or startup configuration.

Normal secret decryption is intentional; don't enable shell tracing or dump
the environment. The test command itself must not print credentials, deploy
systems, upload data, modify tracked files, or leave background jobs running.
Ordinary local caches and ignored files produced by the real workflow are OK.
Existing pure Nix `checks` and project test suites can be reused rather than
duplicated. For the maintenance run, `DEVFLAKE_UPDATE_CHECK=off` may be set
explicitly to skip redundant informational remote revision checks; the app
itself does not disable any shell hook.

## Arduino Uno

```nix
apps.${system}.smoke-test = nixos-config.lib.mkArduinoSmokeTest {
  inherit pkgs;
};
```

This enters the actual Arduino DevShell, prints the Arduino CLI version and
compiles a minimal Uno sketch in a temporary directory. A missing AVR platform
or a broken compiler is a failure, not a reason to provision a new platform.
No hardware is required; no upload or core installation is performed.

In projects with the native VS Code AVR patch, additionally set:

```nix
  checkPatchedToolchain = true;
```

The existing `mct-patch-avr` executable is then run again after the normal
shell hook to propagate its real exit status. It is idempotent and exercises
AVR-GCC/cc1plus as launched by IntelliSense. It intentionally operates on the
same installed toolchain as the interactive shell. Projects without that
executable leave the option disabled. The subsequent Uno build also prevents
an empty toolchain search from being mistaken for a successful compiler test.

## Project-specific tests

Apps with other requirements can implement `apps.${system}.smoke-test`
directly. For example, a GUI project should launch its actual application,
verify startup and close it; a VM flake should evaluate its real deployment
variants rather than all generated hostnames. No knowledge of these workflows
belongs in the maintenance tool. Missing smoke-test apps are not a pass.
