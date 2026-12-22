#!/usr/bin/env python3
"""Discover local flakes and safely synchronize their Git repositories."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


class GitError(RuntimeError):
    pass


class Skip(RuntimeError):
    pass


def git(repo, *args, check=True, live=False, network=False):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C")
    # Do not let an enclosing Git hook redirect commands into another repo.
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                "GIT_PREFIX", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        env.pop(key, None)
    result = subprocess.run(
        ["git", "-C", str(repo), *args], env=env,
        stdout=None if live else subprocess.PIPE,
        stderr=None if live or network else subprocess.PIPE,
        text=True, errors="replace",
    )
    if check and result.returncode:
        # Remote output can contain private URLs. Do not copy it into reports.
        raise GitError(f"git {args[0]} failed (exit {result.returncode})")
    return result if not check else (result.stdout or "").rstrip("\n")


def output(repo, *args):
    result = git(repo, *args, check=False)
    return result.stdout.rstrip("\n") if result.returncode == 0 else None


def inside_repo(path):
    top = output(path, "rev-parse", "--show-toplevel")
    return top is not None and Path(top).resolve() == path


def discover(root):
    repos, bare, flakes = [], [], []

    def walk_error(exc):
        raise exc

    for directory, dirs, files in os.walk(root, onerror=walk_error):
        path = Path(directory)
        if "HEAD" in files and {"objects", "refs"} <= set(dirs):
            if output(path, "rev-parse", "--is-bare-repository") == "true":
                bare.append(path)
                dirs[:] = []
                continue
        if ".git" in dirs or ".git" in files:
            if inside_repo(path):
                repos.append(path)
        # Descend into nested checkouts, but not Git internals or generated trees.
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")
                         and d not in ("node_modules", "__pycache__")
                         and not (path / d).is_symlink())
        if "flake.nix" in files:
            flake = path / "flake.nix"
            if flake.is_file() and not flake.is_symlink():
                flakes.append(flake)
    # A scan may start in a subdirectory of an existing checkout.
    top = output(root, "rev-parse", "--show-toplevel")
    if top:
        owner = Path(top).resolve()
        if owner not in repos and owner in root.parents:
            repos.append(owner)
    return sorted(repos), sorted(bare), sorted(flakes)


def dirty(repo):
    status = git(repo, "status", "--porcelain=v1", "-z",
                 "--untracked-files=normal", "--ignore-submodules=none")
    # Rename/copy entries have an additional NUL-delimited pathname.
    entries = iter(status.split("\0"))
    tracked = untracked = False
    for entry in entries:
        if not entry:
            continue
        code = entry[:2]
        if code == "??":
            untracked = True
        else:
            tracked = True
        if "R" in code or "C" in code:
            next(entries, None)
    return tracked, untracked


def divergence(repo, left, right):
    counts = git(repo, "rev-list", "--left-right", "--count", f"{left}...{right}")
    return tuple(map(int, counts.split()))


def state(repo):
    if not inside_repo(repo):
        raise GitError("not a valid checkout anymore")
    tracked, untracked = dirty(repo)
    branch = output(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    upstream = output(repo, "rev-parse", "--symbolic-full-name", "@{upstream}")
    head = output(repo, "rev-parse", "--verify", "HEAD")
    ahead, behind = divergence(repo, "HEAD", upstream) if head and upstream else (None, None)
    return dict(path=str(repo), branch=branch, head=head, upstream=upstream,
                ahead=ahead, behind=behind, tracked_changes=tracked,
                untracked_files=untracked, remotes=git(repo, "remote").splitlines(),
                submodule=bool(git(repo, "rev-parse", "--show-superproject-working-tree")))


def scan(root, repos, bare, flakes, as_json):
    states = []
    failed = False
    for repo in repos:
        try:
            states.append(state(repo))
        except (GitError, OSError) as exc:
            states.append(dict(path=str(repo), error=str(exc)))
            failed = True
    owners = set(repos)
    flake_data = []
    for flake in flakes:
        owner = next((p for p in flake.parents if p in owners), None)
        tracked = (owner is not None and
                   git(owner, "--literal-pathspecs", "ls-files", "--error-unmatch", "--",
                       str(flake.relative_to(owner)), check=False).returncode == 0)
        flake_data.append(dict(path=str(flake), repository=str(owner) if owner else None,
                               tracked=tracked, lockfile=flake.with_suffix(".lock").is_file()))
    if as_json:
        print(json.dumps(dict(root=str(root), repositories=states,
                              bare_repositories=list(map(str, bare)), flakes=flake_data),
                         indent=2, ensure_ascii=True))
    else:
        for info in states:
            name = display(Path(info["path"]), root)
            if "error" in info:
                print(f"ERROR {name}: {info['error']}")
                continue
            flags = [label for key, label in
                     (("tracked_changes", "dirty"), ("untracked_files", "untracked"),
                      ("submodule", "submodule")) if info[key]]
            branch = info["branch"] or "detached"
            if not info["head"]:
                branch += " (unborn)"
            upstream = info["upstream"] or "no upstream"
            delta = (f" +{info['ahead']}/-{info['behind']}"
                     if info["ahead"] is not None else "")
            suffix = f" [{', '.join(flags)}]" if flags else ""
            print(f"REPO  {name}: {branch} -> {upstream}{delta}{suffix}")
        for repo in bare:
            print(f"BARE  {display(repo, root)} (not synchronized)")
        for flake in flake_data:
            owner = flake["repository"]
            name = display(Path(flake["path"]), root)
            notes = ["locked" if flake["lockfile"] else "no lockfile",
                     "tracked" if flake["tracked"] else "untracked"]
            print(f"FLAKE {name}: {display(Path(owner), root) if owner else 'no Git repo'}"
                  f" ({', '.join(notes)})")
        print(f"\n{len(repos)} checkouts, {len(bare)} bare repositories, {len(flakes)} flakes.")
        print("Ahead/behind values use local tracking refs; scan does not fetch.")
    return int(failed)


def ensure_clean(repo, allow_untracked):
    # REBASE_HEAD may survive a successful conflict-resolution rebase.
    # The rebase state directories (and detached HEAD / dirty index) are
    # authoritative blockers; never delete a pseudo-ref here.
    for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
                 "rebase-merge", "rebase-apply", "sequencer", "BISECT_START"):
        path = Path(git(repo, "rev-parse", "--git-path", name))
        if (repo / path).exists():
            raise Skip(f"Git operation in progress ({name})")
    tracked, untracked = dirty(repo)
    if tracked:
        raise Skip("tracked changes (staged or unstaged)")
    if untracked and not allow_untracked:
        raise Skip("untracked files (review first; --allow-untracked to permit)")


def choose_remote(repo):
    remotes = git(repo, "remote").splitlines()
    if "origin" in remotes:
        return "origin"
    if len(remotes) == 1:
        return remotes[0]
    raise Skip("no unambiguous remote")


def remote_branch(repo, remote):
    advertised = git(repo, "ls-remote", "--symref", "--", remote,
                     "HEAD", "refs/heads/master", "refs/heads/main", network=True)
    branches = set()
    default = None
    for line in advertised.splitlines():
        value, _, ref = line.partition("\t")
        if ref == "HEAD" and value.startswith("ref: refs/heads/"):
            default = value.removeprefix("ref: refs/heads/")
        elif ref in ("refs/heads/master", "refs/heads/main"):
            branches.add(ref.removeprefix("refs/heads/"))
    if default in branches:
        return default
    if len(branches) == 1:
        return branches.pop()
    raise Skip("remote has no unambiguous master/main branch")


def sync_one(repo, allow_untracked, dry_run):
    if not inside_repo(repo):
        raise Skip("checkout no longer exists")
    if git(repo, "rev-parse", "--show-superproject-working-tree"):
        return "IGNORED", "Git submodule (managed by its parent)"
    ensure_clean(repo, allow_untracked)
    current = output(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    if not current or not output(repo, "rev-parse", "--verify", "HEAD"):
        raise Skip("detached or unborn HEAD")
    remote = choose_remote(repo)
    if dry_run:
        return "PREVIEW", f"on {current}; would inspect {remote} for master/main"
    branch = remote_branch(repo, remote)
    local_ref = f"refs/heads/{branch}"
    remote_ref = f"refs/remotes/{remote}/{branch}"
    local_exists = git(repo, "show-ref", "--verify", "--quiet", local_ref,
                       check=False).returncode == 0
    if local_exists:
        upstream = output(repo, "rev-parse", "--symbolic-full-name", f"{branch}@{{upstream}}")
        if upstream != remote_ref:
            raise Skip(f"{branch} has no matching upstream ({remote}/{branch})")

    # Fetch only the chosen branch. No tags, submodule updates or unrelated refs.
    git(repo, "fetch", "--no-tags", "--no-prune", "--no-prune-tags",
        "--no-recurse-submodules", "--refmap=",
        "--", remote, f"{local_ref}:{remote_ref}", live=True)
    if local_exists:
        ahead, behind = divergence(repo, local_ref, remote_ref)
        if ahead and behind:
            raise Skip(f"{branch} diverged (+{ahead}/-{behind}); resolve manually")
    ensure_clean(repo, allow_untracked)
    if current != branch:
        args = ["switch", "--no-overwrite-ignore", "--no-recurse-submodules"]
        if local_exists:
            args += [branch]
        else:
            args += ["--create", branch, "--track", f"{remote}/{branch}"]
        git(repo, *args, live=True)
    ensure_clean(repo, allow_untracked)
    git(repo, "-c", "submodule.recurse=false", "merge", "--ff-only",
        "--no-overwrite-ignore", remote_ref, live=True)
    ensure_clean(repo, allow_untracked)
    if output(repo, "symbolic-ref", "--quiet", "HEAD") != local_ref:
        raise Skip("current branch changed unexpectedly")
    ahead, behind = divergence(repo, "HEAD", remote_ref)
    if behind:
        raise Skip(f"{branch} changed relative to the tracking ref; fetch and review")
    if not ahead:
        return "OK", f"{branch} synchronized with {remote}/{branch} (no push needed)"
    # Explicit destination: do not push other local branches, tags or submodules.
    git(repo, "push", "--no-follow-tags", "--recurse-submodules=no",
        "--", remote, f"HEAD:{local_ref}", live=True)
    return "OK", f"{branch} synchronized with {remote}/{branch} (pushed {ahead} commit(s))"


def display(path, root):
    return str(path.relative_to(root)) if path.is_relative_to(root) else str(path)


def sync(root, repos, bare, allow_untracked, dry_run):
    results = []
    for repo in bare:
        results.append(("IGNORED", repo, "bare repository"))
    for repo in repos:
        print(f"\n=== {display(repo, root)} ===", flush=True)
        try:
            status, message = sync_one(repo, allow_untracked, dry_run)
        except Skip as exc:
            status, message = "SKIPPED", str(exc)
        except (GitError, OSError) as exc:
            status, message = "ERROR", str(exc)
        results.append((status, repo, message))
        print(f"{status}: {message}", flush=True)
    print("\nSummary")
    for status, repo, message in results:
        print(f"{status:8} {display(repo, root)}: {message}")
    if dry_run:
        print("Preview only: no remotes contacted, no branches or files changed.")
    return int(any(status in ("SKIPPED", "ERROR") for status, _, _ in results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    scan_parser = sub.add_parser("scan", help="discover repositories and flakes (read-only)")
    scan_parser.add_argument("root", nargs="?", type=Path, default=Path.cwd())
    scan_parser.add_argument("--json", action="store_true")
    sync_parser = sub.add_parser("sync", help="fast-forward and push master/main")
    sync_parser.add_argument("root", nargs="?", type=Path, default=Path.cwd())
    sync_parser.add_argument("--dry-run", action="store_true")
    sync_parser.add_argument("--allow-untracked", action="store_true")
    args = parser.parse_args()
    root = args.root.expanduser().resolve()
    if not root.is_dir():
        parser.error(f"not a directory: {root}")
    try:
        repos, bare, flakes = discover(root)
        if args.action == "scan":
            return scan(root, repos, bare, flakes, args.json)
        # Never change an enclosing checkout outside the requested scan root.
        return sync(root, [r for r in repos if r.is_relative_to(root)], bare,
                    args.allow_untracked, args.dry_run)
    except (GitError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted. Previously completed Git operations are not undone.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
