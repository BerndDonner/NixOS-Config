#!/usr/bin/env python3
"""Prepare paired local Forgejo backups and publish complete generations to B2.

The prepare worker runs as forgejo, the upload worker as darkroom-backup.
Only the latter receives the rclone credential. A failed transfer leaves the
same pending generation for retry; last is updated only after verification.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from datetime import datetime, timezone

FILES = ("forgejo.tar.zst", "forgejo.pg.dump")
WEEK = 7 * 24 * 60 * 60
MANIFEST = "manifest.json"


def run(*args, capture=False, **kwargs):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE if capture else None,
                          **kwargs).stdout


def refs_digest(root):
    """Include names, HEAD and all refs (including tags/deletions/empty repos)."""
    if not root.is_dir():
        raise RuntimeError("Forgejo repository root does not exist")
    digest = hashlib.sha256()

    def add(data):
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)

    def onerror(error):
        raise error

    for directory, dirs, _ in os.walk(root, onerror=onerror):
        dirs.sort()
        for name in list(dirs):
            if not name.endswith(".git"):
                continue
            repo = Path(directory) / name
            dirs.remove(name)  # Do not walk Git object databases.
            if repo.is_symlink():
                raise RuntimeError("Unexpected repository symlink")
            add(os.fsencode(repo.relative_to(root)))
            add((repo / "HEAD").read_bytes())
            add(run("git", "--git-dir", str(repo), "for-each-ref",
                    "--sort=refname", "--format=%(refname)%00%(objectname)", capture=True))
    return digest.hexdigest()


def sha256(path):
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("Invalid backup payload")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_manifest(directory):
    path = directory / MANIFEST
    if directory.is_symlink() or path.is_symlink() or not path.is_file():
        raise RuntimeError("Invalid backup manifest")
    data = json.loads(path.read_text())
    if not re.fullmatch(r"backup-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}", data["generation"]):
        raise RuntimeError("Invalid backup generation name")
    if not re.fullmatch(r"[0-9a-f]{64}", data["refs_sha256"]):
        raise RuntimeError("Invalid refs digest")
    if type(data["created_unix"]) is not int or set(data["sha256"]) != set(FILES):
        raise RuntimeError("Invalid backup manifest fields")
    return data


def due(last, digest, now, force=False):
    return (force or last is None or last["refs_sha256"] != digest
            or now < last["created_unix"] or now - last["created_unix"] >= WEEK)


def prepare(root, repos, state, config_file, db_name, db_user, socket):
    pending, last, force = (root / name for name in ("pending", "last", "force"))
    if pending.exists() or pending.is_symlink():
        read_manifest(pending)
        print("Pending generation: retry upload before creating another one.")
        return
    # A power loss can leave a private, uncommitted prepare directory.
    for abandoned in root.glob("prepare-*"):
        if abandoned.is_dir() and not abandoned.is_symlink():
            shutil.rmtree(abandoned)
    digest = refs_digest(repos)
    now = int(time.time())
    previous = read_manifest(last) if last.exists() or last.is_symlink() else None
    if not due(previous, digest, now, force.exists()):
        print("No changed Git refs; weekly backup not due.")
        return
    stamp = datetime.fromtimestamp(now, timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    generation = f"backup-{stamp}-{uuid.uuid4().hex[:12]}"
    # Private build directory on the same filesystem; no partial generation
    # can become visible to the upload worker before preparation succeeds.
    with tempfile.TemporaryDirectory(prefix="prepare-", dir=root) as temporary:
        stage = Path(temporary)
        scratch = stage / "tmp"
        scratch.mkdir(mode=0o700)
        run("forgejo", "--work-path", str(state), "--config", str(config_file),
            "dump", "--type", "tar.zst", "--file", str(stage / FILES[0]),
            "--tempdir", str(scratch), cwd=state)
        run("pg_dump", "--host", socket, "--username", db_user, "--dbname", db_name,
            "--format=custom", "--no-password", "--file", str(stage / FILES[1]))
        run("zstd", "-tq", str(stage / FILES[0]))
        run("pg_restore", "--file=/dev/null", str(stage / FILES[1]))
        if refs_digest(repos) != digest:
            raise RuntimeError("Git refs changed during backup; retry later")
        shutil.rmtree(scratch)
        # The parent directory is setgid; new files inherit the backup group.
        for name in FILES:
            (stage / name).chmod(0o640)
        manifest = {"generation": generation, "created_unix": now,
                    "refs_sha256": digest, "sha256": {name: sha256(stage / name) for name in FILES}}
        (stage / MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        (stage / MANIFEST).chmod(0o640)
        stage.chmod(0o2770)
        stage.rename(pending)
        force.unlink(missing_ok=True)
    print(f"Prepared and validated {generation}")


def read_secret_set(path, expected):
    """Read the generated, unquoted KEY=value format without executing it."""
    values = {}
    for line in path.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if (not sep or key not in expected or key in values
                or not re.fullmatch(r"[A-Za-z0-9_+/=-]+", value)):
            raise RuntimeError(f"Invalid credential format in {path.name}")
        values[key] = value
    if values.keys() != set(expected):
        raise RuntimeError(f"Missing credentials in {path.name}")
    return values


def rclone_environment(directory):
    upload = read_secret_set(directory / "upload.env", ("B2_ACCOUNT", "B2_KEY"))
    crypt = read_secret_set(directory / "crypt.env", ("CRYPT_PASSWORD", "CRYPT_PASSWORD2"))
    # Same env-only rclone configuration as the workstation dev shell, with
    # the upload key instead of the read-only one. No shell eval, no config
    # file, and no secret values in command arguments or log output.
    env = {key: value for key, value in os.environ.items()
           if not key.startswith("RCLONE_")}
    env.update({
        "RCLONE_CONFIG_DARKROOM_RAW_TYPE": "b2",
        "RCLONE_CONFIG_DARKROOM_RAW_ACCOUNT": upload["B2_ACCOUNT"],
        "RCLONE_CONFIG_DARKROOM_RAW_KEY": upload["B2_KEY"],
        "RCLONE_CONFIG_DARKROOM_TYPE": "crypt",
        "RCLONE_CONFIG_DARKROOM_REMOTE": "darkroom_raw:bleau-backup-v2",
        "RCLONE_CONFIG_DARKROOM_FILENAME_ENCRYPTION": "standard",
        "RCLONE_CONFIG_DARKROOM_DIRECTORY_NAME_ENCRYPTION": "true",
        "RCLONE_CONFIG_DARKROOM_PASSWORD": crypt["CRYPT_PASSWORD"],
        "RCLONE_CONFIG_DARKROOM_PASSWORD2": crypt["CRYPT_PASSWORD2"],
    })
    return env


def upload(root):
    pending, last = root / "pending", root / "last"
    if not pending.exists() and not pending.is_symlink():
        print("No new generation to upload.")
        return
    manifest = read_manifest(pending)
    for name in FILES:
        if sha256(pending / name) != manifest["sha256"][name]:
            raise RuntimeError("Pending backup checksum mismatch")
    env = rclone_environment(Path(os.environ["CREDENTIALS_DIRECTORY"]))
    remote = "darkroom:" + manifest["generation"]
    def rclone(*args, **kwargs):
        return run("rclone", "--config", "/dev/null", *args, env=env, **kwargs)

    # Immutable names; the upload credential cannot delete B2 versions.
    # cryptcheck validates the encrypted checksums before publishing the
    # completion manifest. A retry never overwrites an existing object.
    for name in FILES:
        rclone("copyto", "--immutable", str(pending / name), remote + "/" + name)
    rclone("cryptcheck", "--exclude", MANIFEST, str(pending), remote)
    rclone("copyto", "--immutable", str(pending / MANIFEST), remote + "/" + MANIFEST)
    if rclone("cat", remote + "/" + MANIFEST, capture=True) != (pending / MANIFEST).read_bytes():
        raise RuntimeError("Remote completion manifest differs")
    if last.exists() or last.is_symlink():
        read_manifest(last)
        shutil.rmtree(last)
    pending.rename(last)
    print(f"Published and verified {manifest['generation']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("root", type=Path)
    p.add_argument("repos", type=Path)
    p.add_argument("state", type=Path)
    p.add_argument("config_file", type=Path)
    p.add_argument("db_name")
    p.add_argument("db_user")
    p.add_argument("socket")
    u = sub.add_parser("upload")
    u.add_argument("root", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.root, args.repos, args.state, args.config_file, args.db_name, args.db_user, args.socket)
    else:
        upload(args.root)


if __name__ == "__main__":
    main()
