"""Integration tests with real Git repositories; no network or Nix required."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/flake-maintenance.py"


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        env = patch.dict(os.environ, GIT_CONFIG_NOSYSTEM="1",
                         GIT_CONFIG_GLOBAL=str(self.base / "empty-gitconfig"),
                         GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                         GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid")
        env.start()
        self.addCleanup(env.stop)
        self.root = self.base / "repos with spaces"
        self.root.mkdir()
        self.remotes = self.base / "remotes"
        self.remotes.mkdir()

    def git(self, path, *args):
        result = subprocess.run(
            ["git", "-C", str(path), "-c", "user.name=Test",
             "-c", "user.email=test@example.invalid", *args],
            text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def commit(self, path, name, content="test"):
        (path / name).write_text(content)
        self.git(path, "add", "--", name)
        self.git(path, "commit", "-m", name)
        return self.git(path, "rev-parse", "HEAD")

    def checkout(self, name="project", branch="master", parent=None):
        remote = self.remotes / (name + ".git")
        self.git(self.remotes, "init", "--bare", "--initial-branch", branch, str(remote))
        repo = (parent or self.root) / name
        self.git(repo.parent, "clone", str(remote), str(repo))
        self.commit(repo, "flake.nix", "{ outputs = _: {}; }")
        self.git(repo, "push", "-u", "origin", branch)
        return repo, remote

    def other(self, remote):
        repo = self.base / "other"
        self.git(self.base, "clone", str(remote), str(repo))
        return repo

    def cli(self, action, *options, code=0):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), action, str(self.root), *options],
            text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def test_global_help_lists_all_command_options(self):
        def help_for(*command):
            return subprocess.check_output(
                [sys.executable, str(SCRIPT), *command, "--help"], text=True)

        overview = help_for()
        for flag, commands in (
            ("--exclude", ("sync", "update", "test", "all")),
            ("--json", ("scan", "report")),
            ("--dry-run", ("sync",)),
            ("--allow-untracked", ("sync",)),
            ("--fresh", ("test",)),
            ("--accept-new-head", ("retry",)),
        ):
            with self.subTest(flag=flag):
                label = flag + (" PATH" if flag == "--exclude" else "")
                self.assertIn(f"{label}  ({', '.join(commands)})", overview)
                for command in commands:
                    self.assertIn(flag, help_for(command))
        self.assertIn("ssh-agent bash", overview)
        self.assertIn("ssh-add -t 1h ~/.ssh/bernds-desktop", overview)

    def test_scan_nested_checkouts_worktrees_and_bare(self):
        repo, _ = self.checkout()
        child, _ = self.checkout("child", parent=repo)
        template = repo / "template"
        template.mkdir()
        self.commit(repo, "template/flake.nix", "{ outputs = _: {}; }")
        (template / "flake.lock").write_text("{}")
        worktree = self.root / "linked"
        self.git(repo, "worktree", "add", "-b", "worktree", str(worktree))
        self.git(self.root, "init", "--bare", "bare.git")
        (self.root / "flake.nix").write_text("{}")
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules/flake.nix").write_text("{}")
        data = json.loads(self.cli("scan", "--json"))
        self.assertEqual(len(data["repositories"]), 3)
        self.assertEqual(len(data["bare_repositories"]), 1)
        self.assertEqual(len(data["flakes"]), 6)
        by_path = {f["path"]: f for f in data["flakes"]}
        self.assertEqual(by_path[str(child / "flake.nix")]["repository"], str(child))
        self.assertEqual(by_path[str(template / "flake.nix")]["repository"], str(repo))
        self.assertTrue(by_path[str(template / "flake.nix")]["tracked"])
        self.assertTrue(by_path[str(template / "flake.nix")]["lockfile"])
        self.assertIsNone(by_path[str(self.root / "flake.nix")]["repository"])

    def test_main_fast_forward(self):
        repo, remote = self.checkout(branch="main")
        other = self.other(remote)
        new = self.commit(other, "upstream")
        self.git(other, "push")
        self.cli("sync")
        self.assertEqual(self.git(repo, "rev-parse", "HEAD"), new)

    def test_up_to_date_read_only_remote_needs_no_push(self):
        repo, _ = self.checkout()
        self.git(repo, "config", "remote.origin.receivepack", "false")
        self.assertIn("no push needed", self.cli("sync"))

    def test_fast_forward_read_only_remote_needs_no_push(self):
        repo, remote = self.checkout()
        other = self.other(remote)
        new = self.commit(other, "upstream")
        self.git(other, "push")
        self.git(repo, "config", "remote.origin.receivepack", "false")
        self.assertIn("no push needed", self.cli("sync"))
        self.assertEqual(self.git(repo, "rev-parse", "HEAD"), new)

    def test_unpublished_commits_on_read_only_remote_are_error(self):
        repo, remote = self.checkout()
        old = self.git(remote, "rev-parse", "master")
        new = self.commit(repo, "local")
        self.git(repo, "config", "remote.origin.receivepack", "false")
        self.assertIn("git push failed", self.cli("sync", code=1))
        self.assertEqual(self.git(repo, "rev-parse", "HEAD"), new)
        self.assertEqual(self.git(remote, "rev-parse", "master"), old)

    def test_push_local_commit(self):
        repo, remote = self.checkout()
        new = self.commit(repo, "local")
        self.cli("sync")
        self.assertEqual(self.git(remote, "rev-parse", "master"), new)

    def test_switch_away_from_other_branch(self):
        repo, remote = self.checkout()
        self.git(repo, "switch", "-c", "unterricht")
        teaching = self.commit(repo, "lesson")
        self.cli("sync")
        self.assertEqual(self.git(repo, "branch", "--show-current"), "master")
        self.assertEqual(self.git(repo, "rev-parse", "unterricht"), teaching)
        self.assertNotIn("unterricht", self.git(remote, "branch"))

    def test_create_missing_target(self):
        repo, _ = self.checkout(branch="main")
        self.git(repo, "switch", "-c", "topic")
        self.git(repo, "branch", "-D", "main")
        self.cli("sync")
        self.assertEqual(self.git(repo, "branch", "--show-current"), "main")
        self.assertEqual(self.git(repo, "rev-parse", "--abbrev-ref", "@{upstream}"), "origin/main")

    def test_divergence_does_not_change_head_or_push(self):
        repo, remote = self.checkout()
        other = self.other(remote)
        local = self.commit(repo, "local")
        new = self.commit(other, "upstream")
        self.git(other, "push")
        report = self.cli("sync", code=1)
        self.assertIn("diverged (+1/-1)", report)
        self.assertEqual(self.git(repo, "rev-parse", "HEAD"), local)
        self.assertEqual(self.git(remote, "rev-parse", "master"), new)

    def test_dirty_and_untracked(self):
        repo, _ = self.checkout()
        (repo / "flake.nix").write_text("dirty")
        self.assertIn("tracked changes", self.cli("sync", "--allow-untracked", code=1))
        self.git(repo, "restore", "flake.nix")
        (repo / "notes").write_text("keep")
        self.assertIn("untracked files", self.cli("sync", code=1))
        self.cli("sync", "--allow-untracked")
        self.assertEqual((repo / "notes").read_text(), "keep")

    def test_dry_run_never_fetches_switches_or_pushes(self):
        repo, remote = self.checkout()
        other = self.other(remote)
        old = self.git(repo, "rev-parse", "origin/master")
        self.commit(other, "new")
        self.git(other, "push")
        self.git(repo, "switch", "-c", "unterricht")
        self.assertIn("PREVIEW", self.cli("sync", "--dry-run"))
        self.assertEqual(self.git(repo, "rev-parse", "origin/master"), old)
        self.assertEqual(self.git(repo, "branch", "--show-current"), "unterricht")

    def test_sync_multiple_exclusions_skip_nested_checkouts_without_fetch_or_push(self):
        folder = self.root / "excluded folder"
        folder.mkdir()
        first, first_remote = self.checkout("first", parent=folder)
        nested, nested_remote = self.checkout("nested", parent=first)
        second, second_remote = self.checkout("mirror")
        keep, keep_remote = self.checkout("mirror-source")
        first_ref = self.git(first, "rev-parse", "origin/master")
        self.git(first, "switch", "-c", "unterricht")
        self.commit(first, "local-lesson")
        upstream = self.other(first_remote)
        self.commit(upstream, "remote-change")
        self.git(upstream, "push")
        nested_old = self.git(nested_remote, "rev-parse", "master")
        self.commit(nested, "local")
        second_old = self.git(second_remote, "rev-parse", "master")
        self.commit(second, "local")
        keep_new = self.commit(keep, "local")
        report = self.cli("sync", "--exclude", "excluded folder", "--exclude", str(second))
        for path in ("excluded folder/first", "excluded folder/first/nested", "mirror:"):
            self.assertIn(f"EXCLUDED {path}", report)
        self.assertEqual(self.git(first, "branch", "--show-current"), "unterricht")
        self.assertEqual(self.git(first, "rev-parse", "origin/master"), first_ref)
        self.assertEqual(self.git(nested_remote, "rev-parse", "master"), nested_old)
        self.assertEqual(self.git(second_remote, "rev-parse", "master"), second_old)
        self.assertEqual(self.git(keep_remote, "rev-parse", "master"), keep_new)

    def test_sync_exclude_dry_run_skips_dirty_checkout(self):
        dirty_repo, _ = self.checkout("dirty")
        self.checkout("clean")
        (dirty_repo / "flake.nix").write_text("dirty")
        report = self.cli("sync", "--dry-run", "--exclude", "dirty")
        self.assertIn("EXCLUDED dirty", report)
        self.assertIn("PREVIEW", report)

    def test_sync_rejects_exclusions_outside_root_before_push(self):
        repo, remote = self.checkout()
        old = self.git(remote, "rev-parse", "master")
        self.commit(repo, "local")
        self.cli("sync", "--exclude", "../outside", code=1)
        self.assertEqual(self.git(remote, "rev-parse", "master"), old)

    def test_sync_exclusion_inside_checkout_does_not_skip_owner(self):
        repo, remote = self.checkout()
        new = self.commit(repo, "local")
        report = self.cli("sync", "--exclude", "project/flake.nix")
        self.assertNotIn("EXCLUDED", report)
        self.assertEqual(self.git(remote, "rev-parse", "master"), new)

    def test_no_upstream_and_detached(self):
        repo, _ = self.checkout()
        self.git(repo, "branch", "--unset-upstream")
        self.assertIn("no matching upstream", self.cli("sync", code=1))
        self.git(repo, "switch", "--detach")
        self.assertIn("detached or unborn HEAD", self.cli("sync", code=1))

    def test_stale_rebase_head_does_not_block_clean_checkout(self):
        repo, _ = self.checkout()
        self.git(repo, "update-ref", "REBASE_HEAD", "HEAD")
        self.cli("sync")

    def test_active_rebase_still_blocks_sync(self):
        for backend in ("--merge", "--apply"):
            with self.subTest(backend=backend):
                repo, _ = self.checkout(name=backend.removeprefix("--"))
                self.git(repo, "switch", "-c", "topic")
                self.commit(repo, "flake.nix", "topic")
                self.git(repo, "switch", "master")
                self.commit(repo, "flake.nix", "master")
                self.git(repo, "switch", "topic")
                result = subprocess.run(
                    ["git", "-C", str(repo), "-c", "user.name=Test",
                     "-c", "user.email=test@example.invalid", "rebase", backend, "master"],
                    text=True, capture_output=True,
                )
                self.assertNotEqual(result.returncode, 0)
                state_dir = "rebase-merge" if backend == "--merge" else "rebase-apply"
                self.assertTrue((repo / ".git" / state_dir).is_dir())
                self.assertIn(f"Git operation in progress ({state_dir})", self.cli("sync", code=1))
                self.assertTrue((repo / ".git" / state_dir).is_dir())
                self.git(repo, "rebase", "--abort")

    def test_ignored_file_not_overwritten(self):
        repo, remote = self.checkout()
        self.commit(repo, ".gitignore", "local-data\n")
        self.git(repo, "push")
        other = self.other(remote)
        (other / "local-data").write_text("remote")
        self.git(other, "add", "-f", "local-data")
        self.git(other, "commit", "-m", "remote data")
        self.git(other, "push")
        (repo / "local-data").write_text("keep")
        self.cli("sync", code=1)
        self.assertEqual((repo / "local-data").read_text(), "keep")

    def test_remote_default_when_both_branches_exist(self):
        repo, remote = self.checkout(branch="main")
        self.git(repo, "push", "origin", "main:master")
        self.cli("sync")
        self.assertEqual(self.git(repo, "branch", "--show-current"), "main")
        self.git(remote, "symbolic-ref", "HEAD", "refs/heads/other")
        self.assertIn("no unambiguous master/main", self.cli("sync", code=1))

    def test_submodule_not_synchronized_separately(self):
        repo, _ = self.checkout()
        child, remote = self.checkout("child")
        self.git(repo, "-c", "protocol.file.allow=always", "submodule", "add",
                 str(remote), "submodule")
        self.git(repo, "commit", "-m", "submodule")
        self.git(repo, "push")
        report = self.cli("sync")
        self.assertIn("Git submodule (managed by its parent)", report)

    def test_continue_after_error(self):
        repo, remote = self.checkout("a")
        (repo / "untracked").touch()
        second, second_remote = self.checkout("b")
        new = self.commit(second, "local")
        report = self.cli("sync", code=1)
        self.assertIn("SKIPPED", report)
        self.assertEqual(self.git(second_remote, "rev-parse", "master"), new)


    def fake_nix(self):
        bin_dir = self.base / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "nix"
        fake.write_text("""#!/usr/bin/env python3
import os, sys
from pathlib import Path
cwd = Path.cwd()
with open(os.environ["NIX_CALLS"], "a") as out:
    print(cwd, *sys.argv[1:], sep="|", file=out)
if sys.argv[1:] == ["flake", "update"]:
    if (cwd / ".update-fails").exists():
        sys.exit(7)
    if not (cwd / ".unchanged").exists():
        Path("flake.lock").write_text('{"updated":true}\\n')
    if (cwd / ".update-edits-code").exists():
        Path("flake.nix").write_text("oops")
elif sys.argv[1:] == ["run", "--no-update-lock-file", ".#smoke-test"]:
    if (cwd / ".test-edits-lock").exists():
        Path("flake.lock").write_text("oops")
    if (cwd / ".test-fails").exists():
        sys.exit(9)
else:
    sys.exit(42)
""")
        fake.chmod(0o755)
        self.calls = self.base / "calls"
        env = patch.dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"],
                         NIX_CALLS=str(self.calls), XDG_STATE_HOME=str(self.base / "state"))
        env.start()
        self.addCleanup(env.stop)

    def lock_checkout(self, name="project", branch="master", parent=None):
        repo, remote = self.checkout(name, branch, parent)
        self.commit(repo, ".gitignore", ".update-fails\n.unchanged\n.update-edits-code\n.test-edits-lock\n.test-fails\n")
        self.commit(repo, "flake.lock", "{}\n")
        self.git(repo, "push")
        return repo, remote

    def journal(self, code=0):
        return json.loads(self.cli("report", "--json", code=code))

    def test_update_test_commit_separate_no_push(self):
        self.fake_nix()
        repo, remote = self.lock_checkout()
        old = self.git(repo, "rev-parse", "HEAD")
        self.cli("update")
        self.assertIn("PENDING", self.cli("report", code=1))
        self.assertEqual(self.git(repo, "rev-parse", "HEAD"), old)
        self.assertEqual(self.git(repo, "status", "--porcelain"), "M flake.lock")
        self.cli("commit", code=1)
        self.cli("test")
        self.cli("commit")
        self.assertEqual(self.git(repo, "diff", "--name-only", old, "HEAD"), "flake.lock")
        self.assertEqual(self.git(remote, "rev-parse", "HEAD"), old)
        self.assertEqual(self.git(repo, "status", "--porcelain"), "")

    def test_all_sync_then_update_and_test(self):
        self.fake_nix()
        repo, remote = self.lock_checkout(branch="main")
        other = self.other(remote)
        self.commit(other, "new")
        self.git(other, "push")
        self.cli("all")
        self.assertEqual(self.git(repo, "rev-parse", "HEAD"), self.git(other, "rev-parse", "HEAD"))
        self.assertEqual(len(self.calls.read_text().splitlines()), 2)
        self.assertEqual(self.journal()["groups"][str(repo)]["flakes"][0]["test"], "PASS")
        self.assertIsNone(self.journal()["groups"][str(repo)]["commit"])

    def test_all_discovers_flake_added_by_sync(self):
        self.fake_nix()
        repo, remote = self.lock_checkout()
        other = self.other(remote)
        (other / "template").mkdir()
        self.commit(other, "template/flake.nix", "{}")
        self.commit(other, "template/flake.lock", "{}")
        self.git(other, "push")
        self.cli("all")
        self.assertEqual(len(self.journal()["groups"][str(repo)]["flakes"]), 2)

    def test_retry_failed_smoke_only(self):
        self.fake_nix()
        first, _ = self.lock_checkout("first")
        second, _ = self.lock_checkout("second")
        (first / ".test-fails").touch()
        self.cli("all", code=1)
        self.cli("commit", code=1)
        self.assertEqual(self.git(first, "status", "--porcelain"), "M flake.lock")
        self.assertEqual(self.git(second, "status", "--porcelain"), "")
        (first / ".test-fails").unlink()
        self.cli("retry")
        self.assertEqual(len(self.calls.read_text().splitlines()), 5)
        self.cli("commit")

    def test_retry_failed_update_then_test(self):
        self.fake_nix()
        repo, _ = self.lock_checkout()
        (repo / ".update-fails").touch()
        self.cli("all", code=1)
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)
        (repo / ".update-fails").unlink()
        self.cli("retry")
        self.assertEqual(len(self.calls.read_text().splitlines()), 3)
        self.cli("commit")

    def test_multiple_flakes_commit_together(self):
        self.fake_nix()
        repo, _ = self.lock_checkout()
        (repo / "template").mkdir()
        self.commit(repo, "template/flake.nix", "{}")
        old = self.commit(repo, "template/flake.lock", "{}")
        self.git(repo, "push")
        (repo / "template/.test-fails").touch()
        self.cli("all", code=1)
        self.cli("commit", code=1)
        self.assertEqual(self.git(repo, "rev-parse", "HEAD"), old)
        (repo / "template/.test-fails").unlink()
        self.cli("retry")
        self.cli("commit")
        self.assertEqual(set(self.git(repo, "diff", "--name-only", old, "HEAD").splitlines()),
                         {"flake.lock", "template/flake.lock"})

    def test_dirty_and_failed_sync_are_never_updated(self):
        self.fake_nix()
        repo, _ = self.lock_checkout("dirty")
        other, _ = self.lock_checkout("clean")
        (repo / "notes").touch()
        self.cli("all", code=1)
        self.assertNotIn(str(repo), self.calls.read_text())
        self.assertIn(str(other), self.calls.read_text())

    def test_external_lock_change_blocks_commit(self):
        self.fake_nix()
        repo, _ = self.lock_checkout()
        old = self.git(repo, "rev-parse", "HEAD")
        self.cli("all")
        (repo / "flake.lock").write_text("external")
        self.assertIn("changed outside this run", self.cli("commit", code=1))
        self.assertEqual(self.git(repo, "rev-parse", "HEAD"), old)
        self.assertEqual((repo / "flake.lock").read_text(), "external")

    def test_test_cannot_change_lockfile(self):
        self.fake_nix()
        repo, _ = self.lock_checkout()
        (repo / ".test-edits-lock").touch()
        self.cli("all", code=1)
        self.cli("commit", code=1)
        self.assertIn("changed outside this run", self.cli("report", code=1))

    def test_update_cannot_change_other_files(self):
        self.fake_nix()
        repo, _ = self.lock_checkout()
        (repo / ".update-edits-code").touch()
        self.cli("all", code=1)
        self.cli("commit", code=1)
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)

    def test_staged_changes_block_commit(self):
        self.fake_nix()
        repo, _ = self.lock_checkout()
        self.cli("all")
        self.git(repo, "add", "flake.lock")
        self.assertIn("index has changes", self.cli("commit", code=1))

    def test_unchanged_lock_still_tested_no_commit(self):
        self.fake_nix()
        repo, _ = self.lock_checkout()
        (repo / ".unchanged").touch()
        self.cli("all")
        self.assertIn("UNCHANGED", self.cli("commit"))

    def test_fresh_test_without_update(self):
        self.fake_nix()
        repo, _ = self.lock_checkout()
        self.cli("test")
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)
        self.assertIn("NOT_REQUESTED", self.cli("report"))
        self.cli("commit")
        self.cli("test", "--fresh")
        self.assertEqual(len(self.calls.read_text().splitlines()), 2)

    def test_exclusion_read_only_mirror(self):
        self.fake_nix()
        mirror, remote = self.lock_checkout("mirror")
        self.lock_checkout("source")
        old = self.git(remote, "rev-parse", "master")
        self.commit(mirror, "local")
        self.cli("all", "--exclude", "mirror")
        self.assertNotIn(str(mirror), self.calls.read_text())
        self.assertEqual(self.git(remote, "rev-parse", "master"), old)
        self.assertIn("EXCLUDED mirror", self.cli("report"))
        self.assertIn({"status": "EXCLUDED", "path": str(mirror),
                       "message": "excluded by --exclude"}, self.journal()["sync"])

    def test_preexisting_dirty_lock_not_adopted(self):
        self.fake_nix()
        repo, _ = self.lock_checkout()
        (repo / "flake.lock").write_text("preexisting")
        self.cli("update", code=1)
        self.assertFalse(self.calls.exists())

    def test_refuse_new_run_with_pending_changes(self):
        self.fake_nix()
        self.lock_checkout()
        self.cli("update")
        self.cli("all", code=1)
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)
        self.cli("test")
        self.cli("commit")

    def test_retry_can_adopt_committed_project_fix(self):
        self.fake_nix()
        repo, _ = self.lock_checkout()
        (repo / ".test-fails").touch()
        self.cli("all", code=1)
        self.commit(repo, "fix", "fixed")
        (repo / ".test-fails").unlink()
        self.cli("retry", code=1)
        self.cli("retry", "--accept-new-head")
        self.cli("commit")

    def test_retry_cannot_adopt_new_pins(self):
        self.fake_nix()
        repo, _ = self.lock_checkout()
        self.cli("all")
        self.git(repo, "add", "flake.lock")
        self.git(repo, "commit", "-m", "unverified pins")
        self.cli("retry", "--accept-new-head", code=1)


if __name__ == "__main__":
    unittest.main()
