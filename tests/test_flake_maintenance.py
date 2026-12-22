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
                         GIT_CONFIG_GLOBAL=str(self.base / "empty-gitconfig"))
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


if __name__ == "__main__":
    unittest.main()
