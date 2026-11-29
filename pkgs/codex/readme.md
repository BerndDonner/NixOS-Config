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
in the package build as in nixpkgs. See the local patch notes and regression procedure below.

## Local cache patches (0.172.0)

- `identity-based-model-cache.patch`: the upstream single cache file is
  shared by different provider/auth identities. Alternating free, plus and
  op evicts the previous catalog even while it is fresh. The patch selects
  an identity-specific file under `$CODEX_HOME/models_cache/<identity>.json`.
  Additional originators use subdirectories named after the originator.
  The existing identity, version and TTL checks remain in place.
  Injected cache implementations can opt into partitioning via
  `ModelsCache::for_identity`; otherwise their previous behavior is retained.
  The old models_cache.json is not migrated or deleted.
- `respect-cache-on-worker-start.patch`: the first background refresh uses
  OnlineIfUncached instead of Online. Subsequent refreshes use Online at
  the unchanged 270-second interval. Other originator catalogs are not
  forcibly refreshed on startup; they can be refreshed on the periodic pass.

The patches are independent: the first prevents cross-provider eviction,
the second prevents unnecessary startup downloads even for a single provider.
The cache TTL remains 300 seconds. Concurrent cold/stale refreshes can
still issue duplicate requests; no new cross-process locking or atomic
write mechanism is introduced.

Remove each patch independently when upstream provides equivalent behavior
and the corresponding regression checks pass without it. Review upstream
models-manager, model-provider and app-server refresh-worker changes at
each update. A patch applying cleanly is not proof of semantic compatibility.

## Regression procedure

After building and activating the candidate package, run from a directory
outside a Git repository (for example the home directory):

```bash
cd ~
for run in 1 2; do
  for p in free free plus plus op op free; do
    echo "=== run=$run profile=$p ==="
    RUST_LOG='error,codex_models_manager=info,codex_otel.trace_safe=info' \
      codex -p "$p" exec --skip-git-repo-check "Reply with OK only." 2>&1 |
      grep -E 'models cache:|endpoint="/models"|failed to refresh'
  done
done
```

These calls use real providers, including paid API calls for op.
Check that the commands themselves succeed, not merely grep's exit status.
For an immediate second pass with fresh caches (less than 300 seconds
old), expect no /models downloads or identity mismatches. Inspect metadata
without printing credentials or full model catalogs:

```bash
for f in ~/.codex/models_cache/*.json; do
  echo "$f"
  jq '{fetched_at, etag, identity}' "$f"
done
```

For TTL testing, back up one cache file and set its fetched_at to an old
timestamp while Codex is not running. Only that identity should need a
catalog download on its next invocation. A fresh subsequent invocation
should reuse it. Other identities must remain usable; their timestamps can
change through normal TTL renewal.

For periodic refresh, open the free TUI without sending a prompt and keep
it open beyond 270 seconds. Inspect fetched_at and the read-only SQLite
log (`~/.codex/logs_2.sqlite`, schema may change with version). The catalog
should refresh even without a new prompt; the other profiles must not be
evicted. Count completed GET /models requests, not both HTTP completion
and feedback-tag events.

### Sandbox

Use the host-native CLI syntax in this release:

```bash
codex -p free sandbox --permission-profile donner-workspace -- echo "Sandbox OK"
```

Test ordinary reads, writes inside a temporary workspace, denied writes
outside it, and denied reads of protected paths (especially /secrets,
~/.ssh and ~/.codex including models_cache). Use harmless fixtures and
do not print credentials. A successful ls on a regular masked file is
not evidence of readability: inspect permissions and attempt a read
with output redirected. Missing paths alone do not prove active denial.

Check that a TCP connection available on the host is denied inside the
sandbox. Test environment filtering with synthetic KEY, TOKEN, SECRET,
PASSWORD, AUTH and COOKIE variables and a normal positive-control variable.
Only the normal variable should survive. These are regression checks,
not a complete security audit.

### Validation recorded 2026-11-29 (kitty)

- Production build and NixOS activation successful.
- Baseline seven exec invocations: eight completed /models requests.
- Patched first cold pass: five requests across three identities;
  immediate warm pass: zero requests, no identity mismatches.
- Forced stale free cache: two requests; subsequent free, plus and op
  calls reused their caches.
- TUI: two initial requests and one periodic request at approximately
  270 seconds, confirmed via SQLite.
- Filesystem, TCP isolation and synthetic environment filtering passed.
- A separate Nix test build compiled the test targets but inadvertently
  selected the broader workspace suite. It stopped before the cache tests
  at remote_board_preserves_the_host_contract because SSL_CERT_FILE pointed
  at /no-cert-file.crt. The automated cache test execution is still pending.
  Do not enable doCheck globally merely to repeat this expensive run.
  Prefer a persistent development build directory and targeted cargo test
  invocations for codex-models-manager, codex-model-provider, codex-core
  and codex-app-server. The development environment must retain the
  package's native dependencies, vendored sources and build variables.
- The update script's real new-release path has not yet been validated.
