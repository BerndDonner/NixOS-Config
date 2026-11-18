# Boot.dev CLI

Built from Boot.dev CLI version `1.33.1`. The source revision and hashes are
pinned in `bootdev-cli.nix`. The only flake entry point is the NixOS-Config
repository root; there is no separate package flake or lock file.

```bash
# From NixOS-Config:
nix build .#bootdev-cli -o result-bootdev -L
./result-bootdev/bin/bootdev --version
nix run .#bootdev-cli -- --help

# Make the CLI available while working on lessons:
nix shell .#bootdev-cli
bootdev login
```

The wrapper supplies Go as a fallback on PATH because upstream runs `go list`
to check the latest CLI version. A Go toolchain already on PATH keeps priority.
Compilers/interpreters and tools required by individual lessons still belong
in the lesson's development shell. Browser login also needs a working desktop
browser opener (such as xdg-open on Linux).

Upstream embeds its version from `version.txt`; the build verifies it matches
the package version, runs `go test ./...`, then checks the installed CLI's
`--version` and `--help`. Only generated shell test fixtures are adjusted for
Nix store paths; the application logic is unchanged.

## Updates

Use `nix-update` to update the package version, source revision/hash and Go
`vendorHash` automatically. From the NixOS-Config repository root:

```bash
# Update to the latest stable release and build/test the result:
nix shell nixpkgs#nix-update -c \
  nix-update bootdev-cli --flake --build

# Or explicitly select a release (example):
nix shell nixpkgs#nix-update -c \
  nix-update bootdev-cli --flake --version 1.33.1 --build
```

Review the changes before committing them:

```bash
git diff -- pkgs/bootdev-cli/bootdev-cli.nix
nix build .#bootdev-cli -o result-bootdev -L
./result-bootdev/bin/bootdev --version
```

Also update the documented version at the top of this README. Do not commit
until the package builds and its checks pass. `nix flake update` alone does not
update this package's version because Boot.dev is a derivation, not a flake
input.

If `nix-update` cannot handle a release, update `version`, the source `rev`
(or `tag`), source `hash` and `vendorHash` in `bootdev-cli.nix` manually. Use
`lib.fakeHash` for one hash at a time, build, and replace it with the hash Nix
reports. Do not commit placeholder hashes.

Do not use `bootdev upgrade` / `bootdev update` for this package. Upstream
runs `go install ...@latest`, which can install a second CLI into GOBIN or
`~/go/bin`; it does not update the Nix package. Update the derivation instead.
Boot.dev can require a newer major/minor CLI version before login/submission.
