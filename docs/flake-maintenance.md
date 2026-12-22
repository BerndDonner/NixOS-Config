# Flake maintenance

The maintenance tool operates on local checkouts. Phase 1 provides discovery
and Git synchronization, without changing any flake pins or running apps.

From any working directory:

```bash
nix run --no-update-lock-file ~/GitHub/NixOS-Config#flake-maintenance -- scan ~/GitHub
nix run --no-update-lock-file ~/GitHub/NixOS-Config#flake-maintenance -- sync ~/GitHub --dry-run
nix run --no-update-lock-file ~/GitHub/NixOS-Config#flake-maintenance -- sync ~/GitHub
```

Alternatively run `python3 ~/GitHub/NixOS-Config/scripts/flake-maintenance.py`
with the same arguments. No system rebuild or third-party Python packages
are needed. The default root is the current working directory.

## Scan

- Finds Git checkouts (including linked worktrees and nested independent
  repositories), bare repositories, and local `flake.nix` files.
- Associates each flake with its nearest enclosing checkout, even when
  several flakes belong to one repo. Reports whether the flake is tracked
  and a lockfile is present. Use `scan --json` for machine-readable output.
- Skips hidden directories, `node_modules`, `__pycache__` and symlinked
  directories/files. Does not follow bare repository internals.
- Does not contact remotes. Ahead/behind counts use existing local tracking
  refs and may be stale.

## Sync

Processes all discovered checkouts under the selected root (not just those
containing flakes), once each. Bare repositories and submodules are not
synchronized separately. A containing checkout outside the root is never
modified.

1. Check for local edits, in-progress Git operations and a normal HEAD.
   A stale `REBASE_HEAD` alone does not block a clean checkout: Git may leave
   it after a successful rebase. Active rebase state directories still block
   synchronization; no pseudo-refs are explicitly removed by the tool.
2. Select `origin`, or the sole configured remote. Ask that remote which
   of `master`/`main` exists; prefer its HEAD if it names one of them.
   Ambiguity or a mismatched/missing upstream on an existing target branch
   needs manual attention.
3. Fetch only that branch and compare local and remote history. Stop for
   this repo if they have diverged. Otherwise switch to the chosen branch
   (creating a tracking branch if needed) and integrate by fast-forward
   only. A clean checkout on another branch is deliberately left on the
   maintenance branch after synchronization; its other branch is untouched.
4. Push only if the chosen branch is ahead of the fetched tracking ref.
   If both are already at the same commit, no push is needed, including
   after a fast-forward from a read-only mirror. Push only the chosen branch,
   without force. Git hooks and normal SSH authentication still apply.
   This synchronizes against the selected fetch remote, not a separate
   repository configured as a replication destination via pushurl.

Tracked changes are always a blocker. Untracked files are also a blocker
unless `--allow-untracked` is explicitly given after review. Git refuses
to overwrite ignored files during switch/merge. Ignored build output is
otherwise left alone. There is no auto-stash, reset, rebase or merge commit.
A fast-forward may replace tracked files as intended. A failed operation
does not undo earlier successful operations (e.g. fetched refs or a branch
switch). Review each result before proceeding with maintenance.

`sync --dry-run` performs only the local preflight; it does not fetch,
switch or push, and cannot determine the current remote branch or detect
new divergence. The real sync may prompt for SSH keys several times per repo;
using an unlocked SSH agent is convenient. Do not run while other processes
are editing or synchronizing the same repositories.

Exit code 0 means no errors or manual blockers; 1 means at least one error
or skipped checkout requiring attention (other repositories are still
processed); 130 means interrupted. Bare repos and submodules are expected
exclusions and do not by themselves cause a failure.

## Next phases

Pin updates and tests are intentionally not part of this first implementation.
A project-owned `nix run .#smoke-test` will be the common interface for testing
each flake, including its real development shell and application workflows.
The maintenance CLI will not contain project-specific test commands.

Run the offline Git integration tests with:

```bash
python3 -m unittest discover -s tests -p test_flake_maintenance.py -v
```
