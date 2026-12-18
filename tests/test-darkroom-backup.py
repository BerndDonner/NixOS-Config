"""Local orchestration tests; no real service, credential or B2 access."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/darkroom-backup.py"
spec = importlib.util.spec_from_file_location("darkroom_backup", SCRIPT)
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)


class BackupTest(unittest.TestCase):
    def test_schedule(self):
        last = {"refs_sha256": "a", "created_unix": 100}
        self.assertTrue(b.due(None, "a", 100))
        self.assertFalse(b.due(last, "a", 101))
        self.assertTrue(b.due(last, "b", 101))
        self.assertTrue(b.due(last, "a", 100 + b.WEEK))
        self.assertTrue(b.due(last, "a", 101, force=True))
        self.assertTrue(b.due(last, "a", 99))

    def test_git_fingerprint(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            before = b.refs_digest(root)
            repo = root / "owner" / "repo.git"
            repo.parent.mkdir()
            subprocess.run(["git", "init", "--bare", "-q", str(repo)], check=True)
            empty = b.refs_digest(root)
            self.assertNotEqual(before, empty)
            subprocess.run(["git", "--git-dir", str(repo), "symbolic-ref", "HEAD", "refs/heads/changed"], check=True)
            self.assertNotEqual(empty, b.refs_digest(root))

    def test_credentials(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "upload.env").write_text("B2_ACCOUNT=test-id\nB2_KEY=abc+def/=\n")
            (root / "crypt.env").write_text("CRYPT_PASSWORD=test_1\nCRYPT_PASSWORD2=test-2\n")
            with patch.dict("os.environ", {"RCLONE_CONFIG_DARKROOM_RAW_KEY": "stale"}):
                env = b.rclone_environment(root)
                self.assertEqual(env["RCLONE_CONFIG_DARKROOM_RAW_KEY"], "abc+def/=")
                self.assertEqual(env["RCLONE_CONFIG_DARKROOM_PASSWORD"], "test_1")
                self.assertEqual(env["RCLONE_CONFIG_DARKROOM_PASSWORD2"], "test-2")
            # Refuse unexpected keys, duplicate assignments or shell syntax.
            for invalid in ("B2_ACCOUNT=x\nB2_KEY=$(bad)\n",
                            "B2_ACCOUNT=x\nB2_ACCOUNT=y\nB2_KEY=z\n",
                            "B2_ACCOUNT=x\nOTHER=z\n"):
                (root / "upload.env").write_text(invalid)
                with self.assertRaises(RuntimeError):
                    b.rclone_environment(root)

    def test_prepare_retry_and_publish(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            repos = root / "repos"
            repos.mkdir()
            stage = root / "backup"
            stage.mkdir()
            (root / "upload.env").write_text("B2_ACCOUNT=test-id\nB2_KEY=abc+def/=\n")
            (root / "crypt.env").write_text("CRYPT_PASSWORD=test_1\nCRYPT_PASSWORD2=test-2\n")
            objects = {}
            real_run = b.run

            def fake_run(*args, capture=False, **kwargs):
                cmd = args[0]
                if cmd == "git":
                    return real_run(*args, capture=capture, **kwargs)
                if cmd in ("forgejo", "pg_dump"):
                    file = args[args.index("--file") + 1]
                    Path(file).write_bytes(cmd.encode())
                elif cmd == "rclone":
                    _, _, config, operation, *more = args
                    self.assertEqual(config, "/dev/null")
                    self.assertEqual(kwargs["env"]["RCLONE_CONFIG_DARKROOM_RAW_KEY"], "abc+def/=")
                    self.assertNotIn("abc+def/=", args)
                    if operation == "copyto":
                        objects[more[-1]] = Path(more[-2]).read_bytes()
                    elif operation == "cat":
                        return objects[more[-1]]
                    elif operation == "cryptcheck":
                        for name in b.FILES:
                            self.assertEqual((Path(more[-2]) / name).read_bytes(), objects[more[-1] + "/" + name])
                elif cmd not in ("zstd", "pg_restore"):
                    self.fail(f"Unexpected command {cmd}")

            with patch.object(b, "run", fake_run), patch.dict("os.environ", {"CREDENTIALS_DIRECTORY": str(root)}):
                b.prepare(stage, repos, root, root / "app.ini", "forgejo", "forgejo", "/run/postgresql")
                manifest = b.read_manifest(stage / "pending")
                # Failed upload keeps the precise generation.
                with patch.object(b, "run", side_effect=subprocess.CalledProcessError(1, "rclone")):
                    with self.assertRaises(subprocess.CalledProcessError):
                        b.upload(stage)
                self.assertEqual(manifest, b.read_manifest(stage / "pending"))
                b.prepare(stage, repos, root, root / "app.ini", "forgejo", "forgejo", "/run/postgresql")
                self.assertEqual(manifest, b.read_manifest(stage / "pending"))
                b.upload(stage)
                self.assertFalse((stage / "pending").exists())
                self.assertEqual(manifest, b.read_manifest(stage / "last"))
                b.prepare(stage, repos, root, root / "app.ini", "forgejo", "forgejo", "/run/postgresql")
                self.assertFalse((stage / "pending").exists())
                # An explicit force marker creates a new generation.
                (stage / "force").touch()
                b.prepare(stage, repos, root, root / "app.ini", "forgejo", "forgejo", "/run/postgresql")
                self.assertTrue((stage / "pending").exists())
                self.assertNotEqual(manifest["generation"], b.read_manifest(stage / "pending")["generation"])
                self.assertFalse((stage / "force").exists())
                b.upload(stage)
                self.assertEqual(len(objects), 6)

if __name__ == "__main__":
    unittest.main()
