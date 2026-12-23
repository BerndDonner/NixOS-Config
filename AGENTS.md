# NixOS-Config maintenance

- The root `flake.nix` is the sole flake and owns the shared `flake.lock`.
  It assembles `overlays/default.nix`, `pkgs/default.nix`,
  `hosts/default.nix`, `lib/default.nix` and `devshells/default.nix`.
  Preserve the public output names and the stable/unstable input and overlay
  selection when reorganizing these files. Do not introduce nested flakes
  or additional lockfiles for the ready-to-use dev shells.
- Ready-to-use shells live in `devshells/<name>/default.nix`. Each takes
  `{ pkgs }` and returns `{ description = "..."; shell = ...; }`.
  The directory name is the named flake output. The catalog discovers
  directories automatically; put reusable helpers in `lib/` instead.
  `nix develop` without a name prints the generated overview without loading
  credentials and returns immediately to the calling shell; it is not an
  interactive environment. Use `nix develop .#<name>` (also with `-c`)
  for a real working environment. Do not add a directory named `default`.
- This is a shared declarative configuration for kitty, tracy, the headless
  Forgejo server cloud and the Contabo agent/build server sisy. Preserve the
  workstation/server split. Do not change
  `system.stateVersion`, database major version or SSH access as part of routine
  modernization. Put shared workstation and server settings in the
  respective role modules, not in duplicated host files. Select GPU-specific
  application variants from the hardware driver configuration (not a hostname).
  Keep each host's existing state versions, network/boot identity, private
  secrets and service data. Before cross-host deployments, verify the local
  checkout includes the relevant pushed commits; rebuilding one machine never
  updates another machine by itself.
  Never run disko on cloud. For a deliberate initial
  provisioning of sisy, follow docs/sisy-installation.md; do not run disko on
  an installed host during routine updates.
- SOPS-encrypted dotenv files in `secrets/` may be committed. Never print their
  decrypted values, copy an age identity into the repository or Nix store, or
  request credentials in chat. `.sops.yaml` defines public recipients: cloud
  receives only `cloud-*` service secrets except the explicitly workstation-only
  restore key. Client identities stay under `/secrets/sops/age/keys.txt`; cloud
  and sisy each have an independent identity in `/var/lib/sops-nix/key.txt`.
  Sisy receives only `sisy-*` service secrets. Existing workstation and cloud
  secrets must not be re-encrypted for sisy. Do not regenerate keys without
  checking existing encrypted data. Verify new recipients using a dummy
  document before changing keys. sops-nix is imported only on the servers.
- On cloud, `forgejo-offsite-backup.timer` runs daily at 03:50 UTC. The root
  coordinator starts the prepare worker (Forgejo account, local Unix-socket
  PostgreSQL dump) and then upload worker (dedicated account, systemd credential
  from two root-owned SOPS dotenv files). The worker parses complete dotenv
  credentials without shell eval and passes values only to rclone in its
  subprocess environment. Do not select keys from SOPS dotenv files with
  sops-nix: individual key selection is supported for YAML/JSON, not dotenv.
  Git refs, symbolic HEAD and repo names
  drive daily selection; a full backup is forced after seven days regardless of
  refs. Non-Git changes may wait up to a week. Online dumps are not an atomic
  snapshot across repositories and PostgreSQL; refs are checked before/after.
- Backup generations live in `bleau-backup-v2`, encrypted by rclone crypt. B2
  default retention is governance/180 days; lifecycle keeps all versions.
  The upload key has no delete, retention, lifecycle or bypass-governance
  permissions (B2 writeFiles can still hide a version). Never give cloud the
  master/admin key. `rclone copyto --immutable` and cryptcheck publish paired
  dumps before the completion manifest. A failed transfer keeps `pending` for
  retry; `last` contains the last verified generation. No automatic offsite
  pruning or full restore operation is implemented. Do not delete the old
  bucket or the old local config before the first new verified backup.
- `nix develop .#darkroom-backup` on kitty/tracy is the read-only backup shell;
  it loads only the restore and crypt sets. Its displayed instructions cover
  listing, manifest and download, not full disaster recovery. Do not use the
  upload or master key in this shell. Encrypted secrets are available in the
  flake closure; plaintext values stay in the shell's environment.
- When diagnosing problems, ask for versions, `systemctl --failed`, and
  `systemctl status forgejo-offsite-backup forgejo-backup-prepare
  forgejo-backup-upload` or their journal output. Do not ask for raw rclone
  config, `backblaze-b2 account authorize` output, environment dumps, or
  contents of `/run/secrets`. For a deliberate fresh backup: `sudo touch
  /var/backup/darkroom-v2/force` then `sudo systemctl start
  forgejo-offsite-backup.service`. Check `pending` first after a failed upload.
- Test offline with `python3 tests/test-darkroom-backup.py` and evaluate/build
  the cloud system before deployment. Ensure `nix flake lock` records the new
  sops-nix input without updating unrelated inputs. Retain the previous boot
  generation and VPS console access during activation. Verify Forgejo HTTP/SSH,
  LFS and successful upload plus workstation readback before removing old state.
- Deploy cloud from the NixOS-Config checkout on kitty or tracy (not on cloud;
  the VPS has no checkout). From the repository root run:
  `nixos-rebuild switch --flake .#cloud --target-host bleau@ssh.the-darkroom.org --sudo`.
  This builds locally, transfers the system closure and activates it remotely.
  For a kernel update, reboot separately. Do not update the flake lock as part
  of routine deployment. Previous boot generations roll back declarative
  software/configuration, not mutable database or repository state.
- On 2026-12-18 the new production backup passed prepare, retry after a failed
  upload, cryptcheck, read-only download with both SHA256 digests verified on
  kitty, and a repeated run with no changed refs. This does not constitute a
  full restore test. Verify actual B2 file-version retention and the Forgejo
  custom secrets in the archive when validating a new backup setup.
- AIDE, Falco, comprehensive detection/alerting and a standalone restore repo
  are deliberately deferred. Avoid unnecessary abstractions and new services.

- Sisy's initial configuration intentionally excludes CI, Docker, RustDesk,
  HTTP serving, Codex credentials and other application services. Preserve
  its static Contabo IPv4 route through the gateway, separate admin and
  future agent/runner users, and host-specific disk identity. Do not copy
  old runner authentication tokens or cloud/workstation secrets to sisy.
  Never repartition sisy without explicit confirmation of the target and
  backup/recovery readiness; use normal remote rebuilds after installation.
  The workstation SSH alias `sisy` (and its static IPv4 address) uses a
  dedicated pinned public host key and the existing desktop admin identity,
  not the ephemeral Tabby key. Verify any host-key change independently.
  Deploy from kitty/tracy via
  `nixos-rebuild switch --flake .#sisy --target-host bernd@sisy --sudo`.
  See docs/sisy-installation.md for the SOPS and deployment smoke tests.

- Native Arduino VS Code shells add `mct-patch-serial-monitor` only when
  `extraPackages` selects `pkgs.vscode`. Patch only matching glibc Serial
  Monitor Node bindings with the pinned GCC runtime RPATH; do not set global
  LD_LIBRARY_PATH or manage user-installed extensions in the Nix store. After
  installing/updating the extension, close VS Code, rerun the patcher and
  reopen it. The AArch64 code path is based on upstream Linux ARM64 binaries
  but has not been tested with a real ARM64 VS Code/Arduino session.
