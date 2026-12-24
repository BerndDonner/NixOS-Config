#!/usr/bin/env python3
"""Synchronize, update and smoke-test local Git-backed flakes."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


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
        command = args[1] if args[0] == "--literal-pathspecs" else args[0]
        raise GitError(f"git {command} failed (exit {result.returncode})")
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


def ensure_idle(repo):
    # REBASE_HEAD may survive a successful conflict-resolution rebase.
    # The rebase state directories (and detached HEAD / dirty index) are
    # authoritative blockers; never delete a pseudo-ref here.
    for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
                 "rebase-merge", "rebase-apply", "sequencer", "BISECT_START"):
        path = Path(git(repo, "rev-parse", "--git-path", name))
        if (repo / path).exists():
            raise Skip(f"Git operation in progress ({name})")


def ensure_clean(repo, allow_untracked):
    ensure_idle(repo)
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


def sync(root, repos, bare, allow_untracked, dry_run, results=None, *, exclusions=()):
    if results is None:
        results = []
    for repo in bare:
        if excluded(repo, exclusions):
            results.append(("EXCLUDED", repo, "excluded by --exclude"))
        else:
            results.append(("IGNORED", repo, "bare repository"))
    for repo in repos:
        if excluded(repo, exclusions):
            results.append(("EXCLUDED", repo, "excluded by --exclude"))
            continue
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


# The journal records only metadata and hashes, never environment variables.
# A root has exactly one active journal; all commands lock it while operating.
class Journal:
    def __init__(self, root):
        base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
        key = hashlib.sha256(os.fsencode(root)).hexdigest()[:20]
        self.path = base / "flake-maintenance" / key
        self.path.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.root = root
        self.file = self.path / "state.json"

    def __enter__(self):
        self.lock = (self.path / "lock").open("a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.lock.close()
            raise Skip("another maintenance command is running for this root")
        return self

    def __exit__(self, *exc):
        self.lock.close()

    def load(self):
        if not self.file.exists():
            return None
        data = json.loads(self.file.read_text())
        if data.get("schema") != 1 or data.get("root") != str(self.root):
            raise Skip("unrecognized journal; review it before proceeding")
        return data

    def save(self, data):
        fd, path = tempfile.mkstemp(dir=self.path, prefix=".state-")
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump(data, stream, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(path, self.file)
        finally:
            Path(path).unlink(missing_ok=True)

    def run(self, args, cwd, run, phase, item):
        # Log each attempt separately, mode 0600. The project's smoke test
        # must not print secrets. Logs are local and never exported by report.
        logs = self.path / "logs" / run
        logs.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=logs, prefix=f"{phase}-", suffix=".log")
        item["log"] = str(Path(name).relative_to(self.path))
        with os.fdopen(fd, "wb") as stream:
            started = time.monotonic()
            try:
                # The Nix executable is deliberately the host's Nix, just as
                # when the maintainer runs the project manually.
                with subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT) as proc:
                    try:
                        for line in iter(proc.stdout.readline, b""):
                            stream.write(line)
                            stream.flush()
                            print(line.decode(errors="replace"), end="", flush=True)
                        return proc.wait()
                    except KeyboardInterrupt:
                        proc.terminate()
                        raise
            finally:
                item["seconds"] = round(time.monotonic() - started, 1)


def excluded(path, exclusions):
    return any(path.is_relative_to(entry) for entry in exclusions)


def get_exclusions(root, values):
    paths = [(root / value).resolve() for value in values]
    if any(not p.is_relative_to(root) for p in paths):
        raise Skip("exclusion must be inside the selected root")
    return paths


def hash_file(path):
    if path.is_symlink() or not path.is_file():
        raise Skip(f"not a regular file: {path.name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tracked_file(repo, path):
    return git(repo, "--literal-pathspecs", "ls-files", "--error-unmatch", "--",
               str(path.relative_to(repo)), check=False).returncode == 0


def repo_identity(repo):
    if not inside_repo(repo):
        raise Skip("checkout no longer exists")
    if git(repo, "rev-parse", "--show-superproject-working-tree"):
        raise Skip("Git submodule (managed by its parent)")
    ensure_idle(repo)
    branch = output(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    head = output(repo, "rev-parse", "--verify", "HEAD")
    if branch not in ("master", "main") or not head:
        raise Skip("check out a committed master/main with sync first")
    return branch, head


def validate_snapshot(repo, group):
    branch, head = repo_identity(repo)
    if (branch, head) != (group["branch"], group["head"]):
        raise Skip("branch or HEAD changed since the recorded run")
    allowed = set()
    for entry in group["flakes"]:
        lock = repo / entry["lock"]
        if not tracked_file(repo, lock):
            raise Skip(f"lockfile is no longer tracked: {entry['lock']}")
        if hash_file(lock) != entry["current"]:
            raise Skip(f"lockfile changed outside this run: {entry['lock']}")
        if entry["current"] != entry["before"]:
            allowed.add(entry["lock"])
    # Only unstaged modifications to exactly the journaled lockfiles are
    # allowed. Never silently stage unrelated files or a pre-existing index.
    status = git(repo, "status", "--porcelain=v1", "-z",
                 "--untracked-files=all", "--ignore-submodules=none")
    for record in status.split("\0"):
        if record and (record[:3] != " M " or record[3:] not in allowed):
            raise Skip("working tree or index has changes outside this run")


def new_run(root, repos, flakes, exclusions, do_update, sync_results=None):
    data = dict(schema=1, root=str(root), run=str(time.time_ns()),
                mode="update" if do_update else "test", groups={}, skipped=[], excluded=[],
                sync=[] if sync_results is None else [
                    dict(status=s, path=str(p), message=m) for s, p, m in sync_results
                ])
    owners = set(repos)
    grouped = {}
    successful_sync = {p for s, p, _ in (sync_results or []) if s == "OK"}
    for flake in flakes:
        owner = next((p for p in flake.parents if p in owners), None)
        if excluded(flake, exclusions):
            data["excluded"].append(str(flake))
            continue
        if not owner or not owner.is_relative_to(root):
            data["skipped"].append(dict(path=str(flake), message="no Git checkout inside root"))
            continue
        grouped.setdefault(owner, []).append(flake)
    for repo, files in sorted(grouped.items()):
        group = dict(branch=None, head=None, flakes=[], error=None, commit=None, eligible=False)
        data["groups"][str(repo)] = group
        try:
            if sync_results is not None and repo not in successful_sync:
                raise Skip("Git synchronization did not succeed")
            branch, head = repo_identity(repo)
            ensure_clean(repo, False)
            if do_update:
                remote = choose_remote(repo)
                upstream = output(repo, "rev-parse", "--symbolic-full-name", "@{upstream}")
                if upstream != f"refs/remotes/{remote}/{branch}" or divergence(repo, "HEAD", upstream) != (0, 0):
                    raise Skip("not synchronized with local remote-tracking ref; run sync first")
            group.update(branch=branch, head=head)
            for flake in files:
                lock = flake.with_suffix(".lock")
                if not tracked_file(repo, flake) or not tracked_file(repo, lock):
                    raise Skip(f"flake and lockfile must already be tracked: {display(flake, root)}")
                digest = hash_file(lock)
                group["flakes"].append(dict(
                    path=str(flake.relative_to(repo)), lock=str(lock.relative_to(repo)),
                    before=digest, current=digest, update="PENDING" if do_update else "NOT_REQUESTED",
                    test="PENDING", message="", log=None, seconds=None,
                ))
            group["eligible"] = True
        except (Skip, GitError, OSError) as exc:
            group["error"] = str(exc)
    return data


def pending_changes(data):
    # Refuse to replace an active journal while it still owns changed pins.
    # After an explicit manual commit/restore, a fresh update can start.
    for name, group in data["groups"].items():
        repo = Path(name)
        if group["commit"] or not repo.is_dir():
            continue
        for item in group["flakes"]:
            diff = git(repo, "--literal-pathspecs", "diff", "--quiet", "HEAD",
                       "--", item["lock"], check=False)
            if diff.returncode != 0:
                return True
    return False


def recheck_blockers(journal, data):
    for name, group in data["groups"].items():
        if group["eligible"] and group["error"] and not group["commit"]:
            try:
                validate_snapshot(Path(name), group)
                group["error"] = None
                journal.save(data)
            except (Skip, GitError, OSError):
                pass


def execute_phase(journal, data, phase, retry=False):
    for name, group in data["groups"].items():
        repo = Path(name)
        if group["error"] or group["commit"]:
            continue
        if phase == "test" and any(i["update"] not in ("OK", "NOT_REQUESTED") for i in group["flakes"]):
            continue
        for item in group["flakes"]:
            if phase == "update" and item["update"] not in ("PENDING", "FAIL", "RUNNING"):
                continue
            if phase == "test" and retry and item["test"] == "PASS":
                continue
            try:
                validate_snapshot(repo, group)
            except (Skip, GitError, OSError) as exc:
                group["error"] = str(exc)
                journal.save(data)
                break
            if phase == "update":
                # Changing one flake in a repository can affect the others.
                for entry in group["flakes"]:
                    entry["test"] = "PENDING"
            item[phase] = "RUNNING"
            item["message"] = ""
            journal.save(data)
            cwd = (repo / item["path"]).parent
            print(f"\n=== {phase}: {display(cwd, journal.root)} ===", flush=True)
            command = (["nix", "flake", "update"] if phase == "update" else
                       ["nix", "run", "--no-update-lock-file", ".#smoke-test"])
            try:
                code = journal.run(command, cwd, data["run"], phase, item)
                if phase == "update":
                    # Accept only this lockfile's new hash, even on failure,
                    # so retry can resume an ordinary failed Nix update.
                    item["current"] = hash_file(repo / item["lock"])
                validate_snapshot(repo, group)
                item[phase] = ("OK" if phase == "update" else "PASS") if code == 0 else "FAIL"
                if code:
                    item["message"] = f"Nix exit {code}"
            except (Skip, GitError, OSError) as exc:
                item[phase] = "FAIL"
                item["message"] = str(exc)
                # If files or HEAD unexpectedly changed, block the whole repo.
                try:
                    validate_snapshot(repo, group)
                except (Skip, GitError, OSError) as changed:
                    group["error"] = str(changed)
            journal.save(data)
            if group["error"]:
                break



def refresh_heads(journal, data):
    """Explicitly adopt a committed project fix without adopting changed pins."""
    for name, group in data["groups"].items():
        repo = Path(name)
        if not group["eligible"] or not group["head"] or group["commit"]:
            continue
        try:
            branch, head = repo_identity(repo)
            if branch != group["branch"]:
                raise Skip("cannot adopt a different branch")
            if head == group["head"]:
                continue
            if git(repo, "merge-base", "--is-ancestor", group["head"], head,
                   check=False).returncode:
                raise Skip("new HEAD is not descended from the recorded HEAD")
            for item in group["flakes"]:
                # Require the committed lockfile to retain its old bytes.
                # A fix can change code but cannot silently replace the pins.
                if git(repo, "--literal-pathspecs", "diff", "--quiet",
                       group["head"], head, "--", item["lock"], check=False).returncode:
                    raise Skip(f"new HEAD changed {item['lock']}")
            candidate = {**group, "head": head}
            validate_snapshot(repo, candidate)
            group["head"] = head
            group["error"] = None
            for item in group["flakes"]:
                item["test"] = "PENDING"
                item["message"] = ""
            print(f"Adopted committed fix: {display(repo, journal.root)}; retesting all its flakes")
        except (Skip, GitError, OSError) as exc:
            group["error"] = str(exc)
        journal.save(data)


def commit_run(journal, data):
    failed = False
    for name, group in data["groups"].items():
        repo = Path(name)
        if group["commit"]:
            continue
        changed = [i for i in group["flakes"] if i["current"] != i["before"]]
        if group["error"]:
            failed = True
            continue
        if any(i["update"] not in ("OK", "NOT_REQUESTED") or i["test"] != "PASS"
               for i in group["flakes"]):
            failed = True
            print(f"SKIPPED {display(repo, journal.root)}: not all smoke tests passed")
            continue
        try:
            validate_snapshot(repo, group)
            if not changed:
                group["commit"] = "UNCHANGED"
            else:
                git(repo, "--literal-pathspecs", "commit", "--only", "-m",
                    "Update tested flake inputs", "--", *(i["lock"] for i in changed), live=True)
                new_head = git(repo, "rev-parse", "HEAD")
                ensure_clean(repo, False)
                for item in group["flakes"]:
                    if (hash_file(repo / item["lock"]) != item["current"] or
                            git(repo, "hash-object", "--no-filters", "--", item["lock"]) !=
                            git(repo, "rev-parse", f"HEAD:{item['lock']}")):
                        raise Skip("commit did not preserve the exact tested lockfile bytes")
                # Verify the committed tree too, in case a hook modified the
                # index or committed a different set of files.
                paths = git(repo, "diff", "--name-only", "-z", group["head"], new_head)
                if set(paths.rstrip("\0").split("\0")) != {i["lock"] for i in changed}:
                    raise Skip("commit changed files outside the tested lockfiles")
                group["commit"] = new_head
            print(f"COMMIT {display(repo, journal.root)}: {group['commit']}")
        except (Skip, GitError, OSError) as exc:
            group["error"] = str(exc)
            failed = True
        journal.save(data)
    return failed


def report_run(journal, data, as_json=False, require_test=True):
    failed = bool(data["skipped"]) or any(
        item["status"] in ("SKIPPED", "ERROR") for item in data["sync"])
    for group in data["groups"].values():
        failed |= bool(group["error"]) or any(
            i["update"] not in ("OK", "NOT_REQUESTED") or
            (require_test and i["test"] != "PASS") for i in group["flakes"])
    if as_json:
        print(json.dumps(data, indent=2))
    else:
        print("\nSummary (update / smoke test)")
        for path in data["excluded"]:
            print(f"EXCLUDED {display(Path(path).parent, journal.root)}")
        for item in data["skipped"]:
            print(f"SKIPPED {display(Path(item['path']), journal.root)}: {item['message']}")
        for name, group in data["groups"].items():
            repo = Path(name)
            if group["error"]:
                print(f"SKIPPED {display(repo, journal.root)}: {group['error']}")
            for item in group["flakes"]:
                delta = "changed" if item["before"] != item["current"] else "unchanged"
                message = f" — {item['message']}" if item["message"] else ""
                duration = f", last step {item['seconds']}s" if item["seconds"] is not None else ""
                print(f"{item['update']:13} {item['test']:8} "
                      f"{display((repo / item['path']).parent, journal.root)} ({delta}{duration}){message}")
                if item["log"] and (item["update"] == "FAIL" or item["test"] == "FAIL"):
                    print(f"  Log: {journal.path / item['log']}")
            if group["commit"]:
                print(f"  Commit: {group['commit']}")
        for item in data["sync"]:
            if item["status"] in ("SKIPPED", "ERROR", "EXCLUDED"):
                print(f"SYNC {item['status']} {display(Path(item['path']), journal.root)}: {item['message']}")
        print(f"Journal: {journal.file}")
    return int(failed)


def maintenance(args, root, repos, bare, flakes):
    action = args.action
    with Journal(root) as journal:
        data = journal.load()
        if action in ("update", "all") or (action == "test" and (data is None or args.fresh)):
            if data and pending_changes(data):
                raise Skip("previous run still has uncommitted lockfiles; test/retry/commit or resolve them first")
            exclusions = get_exclusions(root, args.exclude)
            synced = None
            if action == "all":
                synced = []
                sync(root, [r for r in repos if r.is_relative_to(root)], bare,
                     False, False, synced, exclusions=exclusions)
                # A fast-forward may have added or removed flakes.
                repos, bare, flakes = discover(root)
            data = new_run(root, repos, flakes, exclusions, action != "test", synced)
            journal.save(data)
        elif data is None:
            raise Skip("no journal for this root; run update or test first")
        elif action == "test" and args.exclude:
            raise Skip("exclusions are recorded at run creation; use the same root")
        if action == "retry" and args.accept_new_head:
            refresh_heads(journal, data)
        if action in ("retry", "test", "commit"):
            recheck_blockers(journal, data)
        if action in ("update", "all", "retry"):
            execute_phase(journal, data, "update")
        if action in ("test", "all", "retry"):
            execute_phase(journal, data, "test", retry=action == "retry")
        if action == "commit":
            failed = commit_run(journal, data)
            return int(bool(report_run(journal, data) or failed))
        return report_run(journal, data, getattr(args, "json", False),
                          require_test=action != "update")


def make_parser():
    # One source of truth for both the global option overview and command help.
    options = {
        "--exclude": dict(action="append", default=[], metavar="PATH",
                          help="exclude a path under ROOT (repeatable)"),
        "--json": dict(action="store_true", help="emit machine-readable JSON"),
        "--dry-run": dict(action="store_true",
                          help="local preflight only; no fetch, switch or push"),
        "--allow-untracked": dict(action="store_true",
                                  help="allow untracked files; still reject tracked edits"),
        "--fresh": dict(action="store_true",
                        help="start a new test-only run on clean checkouts"),
        "--accept-new-head": dict(action="store_true",
                                 help="adopt a committed descendant with unchanged pins"),
    }
    commands = (
        ("scan", "discover repositories and flakes (read-only)", ("--json",)),
        ("sync", "fast-forward and push master/main",
         ("--exclude", "--dry-run", "--allow-untracked")),
        ("update", "update tracked lockfiles without testing or committing", ("--exclude",)),
        ("test", "run project smoke tests without updating pins", ("--exclude", "--fresh")),
        ("report", "show the last run", ("--json",)),
        ("retry", "retry pending/failed updates and tests", ("--accept-new-head",)),
        ("commit", "commit only tested lockfiles; never push", ()),
        ("all", "sync, update, smoke-test, report; never commit new pins", ("--exclude",)),
    )
    overview = ["Command options (use after the command):"]
    for flag, kwargs in options.items():
        label = f"{flag} {kwargs['metavar']}" if "metavar" in kwargs else flag
        actions = ", ".join(action for action, _, flags in commands if flag in flags)
        overview.extend([f"  {label}  ({actions})", f"    {kwargs['help']}"])
    overview.extend([
        "",
        "ROOT defaults to the current working directory. Use the same ROOT",
        "for every step of a run. Exclusions are relative to ROOT; absolute",
        "paths inside ROOT also work. Excluding a checkout excludes nested",
        "checkouts/flakes, but not its enclosing checkout. For test, --exclude",
        "only applies when creating a run (no existing journal or --fresh).",
        "Use COMMAND --help for the detailed syntax.",
        "",
        "Examples:",
        "  flake-maintenance sync ~/GitHub --dry-run",
        "  flake-maintenance all ~/GitHub --exclude NixOS-Bunny --exclude NixOS-Config",
        "  flake-maintenance retry ~/GitHub --accept-new-head",
        "  flake-maintenance commit ~/GitHub",
        "  flake-maintenance sync ~/GitHub --exclude NixOS-Bunny --exclude NixOS-Config",
        "",
        "SSH authentication (avoids repeated passphrase prompts):",
        "  ssh-agent bash",
        "  ssh-add -t 1h ~/.ssh/bernds-desktop",
        "  # Run flake-maintenance commands in this shell, then exit.",
        "The agent caches the unlocked key for one hour and exits with the shell.",
    ])
    parser = argparse.ArgumentParser(prog="flake-maintenance", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog="\n".join(overview))
    sub = parser.add_subparsers(dest="action", required=True)
    for action, help_text, flags in commands:
        details = ""
        if action in ("sync", "all"):
            details = ("Excluding a checkout also excludes nested checkouts; an exclusion "
                       "inside a checkout does not prevent that checkout from being synchronized.")
        if action == "test":
            details = "--exclude applies only to a new run (no existing journal or --fresh)."
        command = sub.add_parser(action, help=help_text, description=help_text, epilog=details)
        command.add_argument("root", nargs="?", type=Path, default=Path.cwd(), metavar="ROOT",
                             help="directory to operate on (default: current working directory)")
        for flag in flags:
            command.add_argument(flag, **options[flag])
    return parser


def main():
    parser = make_parser()
    args = parser.parse_args()
    root = args.root.expanduser().resolve()
    if not root.is_dir():
        parser.error(f"not a directory: {root}")
    try:
        repos, bare, flakes = (discover(root) if args.action in
                               ("scan", "sync", "update", "all", "test") else ([], [], []))
        if args.action == "scan":
            return scan(root, repos, bare, flakes, args.json)
        if args.action == "sync":
            # Never change an enclosing checkout outside the requested scan root.
            exclusions = get_exclusions(root, args.exclude)
            return sync(root, [r for r in repos if r.is_relative_to(root)], bare,
                        args.allow_untracked, args.dry_run, exclusions=exclusions)
        return maintenance(args, root, repos, bare, flakes)
    except (GitError, Skip, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted. Previously completed Git operations are not undone.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
