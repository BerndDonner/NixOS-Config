# Flake maintenance

The maintenance tool operates on local checkouts. Discovery and Git synchronization
are separate from pin updates, smoke tests and explicit commits.

On kitty and tracy, the Home Manager desktop configuration installs the
same package as the flake output. After activating that configuration,
run the CLI directly:

```bash
flake-maintenance --help
flake-maintenance scan ~/GitHub
flake-maintenance sync ~/GitHub --dry-run
flake-maintenance sync ~/GitHub --exclude NixOS-Bunny --dry-run
```

Before activation, or on other machines, use the flake output from any
working directory:

```bash
nix run --no-update-lock-file ~/GitHub/NixOS-Config#flake-maintenance -- scan ~/GitHub
nix run --no-update-lock-file ~/GitHub/NixOS-Config#flake-maintenance -- sync ~/GitHub --dry-run
nix run --no-update-lock-file ~/GitHub/NixOS-Config#flake-maintenance -- sync ~/GitHub
```

Alternatively run `python3 ~/GitHub/NixOS-Config/scripts/flake-maintenance.py`
with the same arguments. No system rebuild or third-party Python packages
are needed. The default root is the current working directory. The global
`--help` lists all command-specific options, including the commands that
accept them. Use `flake-maintenance COMMAND --help` for individual syntax.

## SSH agent for a maintenance session

To avoid repeated passphrase prompts during Git operations, start a Bash
with a temporary SSH agent and load the desktop key for one hour:

```bash
ssh-agent bash
ssh-add -t 1h ~/.ssh/bernds-desktop
```

Run the maintenance commands in this shell. The unencrypted key is held by
the agent, not written to disk; after one hour it is removed from the agent.
Run `ssh-add -t 1h ~/.ssh/bernds-desktop` again if the session lasts longer.
Use `exit` to leave Bash and terminate its agent earlier. No change to the
SSH configuration or persistent agent is required.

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

Processes all non-excluded checkouts under the selected root (not just those
containing flakes), once each. Bare repositories and submodules are not
synchronized separately. A containing checkout outside the root is never
modified. `--exclude PATH` skips matching checkouts (including nested
checkouts) before any Git synchronization or dry-run preflight. Exclusions
are reported as `EXCLUDED`, not as errors.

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

## Update, test, report, retry, commit

Use the same canonical root for every command in a run. In the following
examples the tool is invoked without a system rebuild:

```bash
fm() { nix run --no-update-lock-file ~/GitHub/NixOS-Config#flake-maintenance -- "$@"; }

fm sync ~/GitHub --exclude NixOS-Bunny
fm update ~/GitHub --exclude NixOS-Bunny
fm test ~/GitHub
fm report ~/GitHub
fm retry ~/GitHub
fm commit ~/GitHub
fm sync ~/GitHub --exclude NixOS-Bunny
```

- `update` runs `nix flake update` in each selected flake directory. It
  requires a clean master/main checkout whose HEAD agrees with its local
  remote-tracking ref. Run sync first to refresh that ref. Both flake.nix
  and flake.lock must be tracked; the tool never creates a new lockfile
  for a previously unlocked flake. Updates include all flake inputs but
  do not rewrite explicit tags, versions, or source hashes in flake.nix.
- `test` calls only `nix run --no-update-lock-file .#smoke-test`. Missing or
  failing smoke-test apps are failures, not silently replaced by generic
  checks. The real user environment and shell hooks are used. Build-only
  checks, deploy restrictions and actual test commands belong in the flake.
  Unchanged pins are tested too. Without a journal, test starts a clean
  test-only run; use `test ROOT --fresh` to explicitly start another one.
- `report` displays the recorded results, changed/unchanged lockfiles, last
  step duration and failure log paths; `report ROOT --json` emits the journal.
  Report describes the recorded run, not a new verification of the tree.
- `retry` repeats pending/failed updates, then pending/failed smoke tests.
  A successful update is not repeated merely because its smoke test failed.
  If one flake in a repository is updated again, all selected flakes in
  that repository are retested. A normal failure does not block other
  repositories. For a committed project fix on the same branch, use
  `retry ROOT --accept-new-head` to adopt a descendant commit only if its
  committed lockfiles and the journaled working lockfiles still match;
  all selected tests in that checkout are invalidated and repeated.
  Uncommitted fixes, changed pins and preflight blockers require manual
  review. To retry a preflight blocker, finish/resolve outstanding pins
  and start a new run (or use a separate root for that checkout).
- `commit` is explicit and local. All selected flakes in a Git checkout
  must have passed before any of its changed lockfiles are committed.
  Only those lockfiles are committed; pre-existing index changes, new
  untracked or tracked changes, changed lockfile bytes and changed HEAD
  block the commit. Unchanged locks do not generate empty commits. Git
  hooks and branch protection are not bypassed. Use sync separately to
  publish commits. Commit can succeed for some repositories while others
  remain failed; its exit status is nonzero if any blocker remains.
- `all` runs sync, rediscovers flakes, updates, tests and reports, but
  does not commit or push the **new** lockfile changes. Its initial sync
  may push existing local commits exactly as a standalone sync would.
  Checkouts that failed sync are not updated.

`--exclude PATH` is repeatable and applies to `sync`, `update` and `all`.
For `test` it is accepted when creating a run (no journal yet or `--fresh`).
The path is
relative to the selected root (absolute paths within root also work).
Exclusion of a checkout or directory also excludes nested checkouts and
flakes in the relevant phases. Exclusion of only a flake or a subdirectory
within a checkout does not prevent synchronization of the enclosing
checkout. `all` uses the same exclusions for its initial sync and its flake
selection. Subsequent `test`, `report`, `retry` and `commit` commands reuse
the recorded flake selection. Standalone `sync` does not use a journal:
repeat its `--exclude` options when synchronizing after a commit.
A mirror/read-only checkout is not automatically detectable from Git
URLs; exclude it from updates and optionally test its already-published
pins with a separate root. No project names are encoded in the tool.

### Shared configuration and published pins

Local updates to an input repository's own lockfile are not automatically
visible to dependent GitHub flakes. Update, test, commit and publish a
shared config first if you intend to move all dependents to that revision.
If the shared config is already current, exclude it from the bulk run.
There is no automatic project-specific ordering or publication.

### Safety and state

The latest run for a root is recorded under
`$XDG_STATE_HOME/flake-maintenance/` (default
`~/.local/state/flake-maintenance/`). Each run has private log files and
a JSON journal; these are not placed in a repository. The journal stores
the branch, HEAD, before/current lockfile SHA-256 digests, statuses,
durations and log paths. Tests run trusted repository code in the normal
user context, so logs must be treated as potentially sensitive; smoke
tests must not print secrets. The tool does not log the environment.
Logs are not automatically uploaded or pruned.

No implicit rollback or stash is performed. New runs are refused when
the prior run still has uncommitted recorded lockfiles. Inspect diffs and
either use the recorded results to test/commit, or explicitly resolve
the modifications yourself. Interruption can leave a step RUNNING; retry
only proceeds if the actual checkout still matches the recorded snapshot.
Do not run concurrent maintenance with overlapping roots or edit the
checkouts during execution. Per-root journal locking prevents concurrent
journal writers, not other Git/Nix processes.

Exit status 0 means the requested steps succeeded without blockers;
1 means at least one failure, unfinished test (for report) or manual
blocker; 130 means interrupted. Exclusions are not failures.

Run the offline Git integration tests with:

```bash
python3 -m unittest discover -s tests -p test_flake_maintenance.py -v
```
