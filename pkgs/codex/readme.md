# Codex

One productive Codex package, pinned directly to the official OpenAI source
release (currently 0.172.0). The package recipe and Nix integration patches
are adapted from nixpkgs (MIT), revision 332be32d7d0c4a8958a51915e145e99171b16107,
with release hashes from https://github.com/NixOS/nixpkgs/pull/592686.
The source is fetched from OpenAI, not from nixpkgs. Build dependencies
(including Bubblewrap) still come from the pinned unstable package set.

- codex.nix: version, commit, source and Cargo hashes, packaging
- patches/nix/: imported Nix integration patches
- patches/: local source patches (including the existing deny-metadata fix)
- v8/: pinned V8 artifacts and update helper
- tests/: imported package integration tests

The flake output .#codex and pkgs.codex on kitty/tracy share this definition.
The Home Manager module adds the existing profile launcher; it does not
build a second Codex version. Credentials, profiles and CODEX_HOME are unchanged.

## Update

Run from a clean working tree:

```bash
nix shell nixpkgs#nix-update nixpkgs#curl nixpkgs#jq -c bash pkgs/codex/update.sh
nix build .#codex -L
./result/bin/codex --version
```

The script selects the latest stable GitHub release once and updates the
commit, V8 pins, source and Cargo hashes. Review the diff before committing.
If an update fails, restore the package files from Git before retrying.
Changes to the upstream Rust workspace, native dependencies, V8 or patch
contexts may need manual maintenance. The script does not update flake.lock.

Before activation, test the packaged helpers and the existing sandbox
deny-path regression, then build the host configuration and test all three
profiles (free, plus, op). The full upstream test suite remains disabled
in the package build as in nixpkgs. This change does not implement the
model-cache or refresh-worker fixes.
