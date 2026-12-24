# My NixOS Configuration

Welcome to my NixOS configuration repository.  
It contains my system configuration as well as custom Nix packages and development environments.

---

All hosts share the NixOS and Home Manager base profiles; workstation and
server roles remain separate. See [host profiles](docs/host-profiles.md) and
[AGENTS.md](AGENTS.md) for cloud deployment and maintenance context.

Run `nix develop` from this repository for an automatically generated overview
of ready-to-use development shells. It prints the available commands and returns
to the calling shell. Use the displayed named command to enter a shell.
All definitions in `devshells/` share the central lockfile.

The Arduino Maker Workshop extension can be developed in a clean upstream
checkout without maintaining a separate Nix flake in that checkout:

```bash
cd ~/GitHub-Upstream/arduino-maker-workshop
nix develop ~/GitHub/NixOS-Config#arduino-maker-workshop
npm ci
npm --prefix vue_webview ci
code .
```

This shell uses Node.js 24 (matching the AMW VSIX build workflow) and native
VS Code. The existing `Run Extension` launch configuration builds the extension
and webview before opening an Extension Development Host. The central
smoke test checks the local toolchain; it does not install npm dependencies,
download test versions of VS Code, or run the upstream extension tests.
Those tests may require additional NixOS-specific handling.

NordVPN on kitty and tracy uses the NixOS module supplied by nixpkgs.
See [NordVPN migration and verification](docs/nordvpn.md).

The terminal editor on kitty, tracy and cloud is Mitos (`ms`). See
[editor configuration and verification](docs/mitos.md).

See [desktop configuration and verification](docs/desktop.md) for the
terminal emulator and Plasma Login Manager on kitty and tracy.
See [OO7 migration and verification](docs/oo7.md) for credential storage.

## 🧩 LuaMetaTeX (ConTeXt LMTX) Package

One of the highlights of this repository is the **LuaMetaTeX** package located in the  
[`pkgs/context`](./pkgs/context) subdirectory.

This Nix package is based on the excellent work of [Marco Feltmann](https://github.com/marcofeltmann/luametatex.nix/blob/master/context.nix)  
and has been adapted for a modern flake-based setup.

### ✨ Key Features

- **Separately pinned sources** – uses a locked revision from [contextgarden/context](https://github.com/contextgarden/context)
- **Essential fonts** – downloads the `texmf.zip` archive from [Pragma ADE](http://lmtx.pragma-ade.nl/install-lmtx/texmf.zip)  
- **Ready-to-use commands** – builds `luametatex`, `mtxrun`, and `context` binaries that mirror upstream behavior  

### 💡 Why LuaMetaTeX?

The ConTeXt typesetting system, primarily developed by Hans Hagen, offers a leaner and more structured codebase than LaTeX.  
In practice, ConTeXt provides a cleaner macro language, integrated fonts and layouts, and very high-quality PDF output.

### 🛠 Building the package

From the repository root:

```bash
nix build .#context
```

The resulting binaries will appear in `./result/bin/`.

To show more detailed build information:

```bash
nix build .#context --show-trace
```

ConTeXt is built **exclusively through the root flake** from a single
`context-src` input. The productive `.#context` package (and
`overlays.context` / `pkgs.contextLmtx`) contains our Math/Glue patch.
Its Nix package version is `2026.12.16-p1`; `context --version` displays
that local marker without modifying ConTeXt's internal format version.

Two build variants use exactly the same locked source:

| Output | Source | Engine patch |
| --- | --- | --- |
| `.#context` | `context-src` (`131b4999`, 16 Dec 2026) | Forced Math-Penalty priority; **default** |
| `.#context-upstream` | same | none; on-demand comparison build |

The only portable output is `.#context-sandbox-patched`, derived from precisely
the same package as `.#context`. The separate `.#context-docs` output provides
reference documentation from that package. There are no separate historical
engine outputs or additional ConTeXt source inputs.

### 🔄 Updating ConTeXt

The `context-src` Git revision is locked in `flake.lock`, not fixed in its
URL. Both variants therefore move together when running `nix flake update`
as part of a general upgrade, or `nix flake update context-src` for a targeted
update. The fixed `filter-src` input at `ca120d8` supplies filter and Vim,
including the upstream writability fix. No local filter patch is needed.
The original `texmf.zip` fixed-output hash stays unchanged.

```bash
# Optional: update only ConTeXt instead of all flake inputs.
nix flake update context-src
git diff -- flake.lock

nix build .#context -o result-context -L
nix build .#context-upstream -o result-context-upstream -L
./result-context/bin/context --version

nix build .#context-sandbox-patched -o result-sandbox-patched -L
nix develop .#context -c python3 \
  pkgs/context/verify-bundle.py result-context result-sandbox-patched

# Manual host integration test (kitty/tracy only):
pkgs/context/tests/check-system-carlito.sh ./result-context/bin/context
```

A successful package build is **not** proof of typographic correctness.
Review the local patch and update its local version marker after validating
a new source. Use the independent `context-testsuite` for Math/Glue/Penalty
regressions and representative teaching PDFs. Both engine outputs are
separate build targets, so a host rebuild does not replace these checks.

The 16 December local patch restores forced Math-Penalty priority against
protected and ordinary Glue. Compared with the patched 25 October build,
all 88 Math cases passed with identical observed line layouts and extracted
text; the units smoke document compiled successfully.

ConTeXt is used through consumer development shells rather than being
installed globally. A consumer such as `unterrichts-texte` should choose
`nixos-config.packages.${system}.context`. After validating and publishing
the changed configuration, update that consumer's own locked
`nixos-config` input.

For technical details and further tests, see
[`pkgs/context/readme.md`](./pkgs/context/readme.md).

---

## 🏠 Personal NixOS Configuration

This repository also serves as a backup for my personal NixOS and Home-Manager configuration.  
It may not be optimal in every respect, but it reflects my current setup and customization efforts.

### 🔁 Rebuilding the System

To apply changes, rebuild the intended host via the root flake:

```bash
sudo nixos-rebuild switch --flake .#kitty
# or on tracy:
sudo nixos-rebuild switch --flake .#tracy
```

If fonts are missing or new ones were installed:

```bash
fc-cache -r
```

---

Feel free to explore, adapt, and reuse any part of this configuration for your own NixOS setup.
---

## Arduino Uno USB passthrough with QEMU/KVM on `kitty`

`kitty` is the KVM-enabled host in this repository. For the MCT Bunny VMs,
the Arduino Uno R3 is passed through as the **real USB device** with QEMU, for
example:

```bash
-device usb-host,vendorid=0x2341,productid=0x0043
```

QEMU opens the raw host USB node under `/dev/bus/usb/...`. By default that
node is typically `root:root` with mode `0664`, so an unprivileged QEMU process
can read it but cannot write to or claim the device. A one-off `setfacl` works,
but the ACL disappears when the Arduino is unplugged because udev creates a
new device node on the next plug-in.

The KVM module therefore creates the host-only group `kvm-arduino`, adds
`bernd` to it, and installs a narrowly scoped udev rule for the official Uno R3
USB ID `2341:0043`:

```nix
users.groups."kvm-arduino" = { };
users.users.bernd.extraGroups = [ "libvirtd" "kvm" "kvm-arduino" ];

services.udev.extraRules = ''
  SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", \
    ATTR{idVendor}=="2341", ATTR{idProduct}=="0043", \
    GROUP="kvm-arduino", MODE="0660"
'';
```

This is intentionally **host-side only**. The Bunny guest does not contain or
need the `kvm-arduino` group. After passthrough, the guest sees the real Arduino
as usual (normally `/dev/ttyACM0`), and guest access remains controlled by the
normal `dialout` group. Converting the Bunny image to VMware therefore does not
carry any `kvm-arduino` configuration into the student VM.

After changing this configuration on `kitty`:

```bash
sudo nixos-rebuild switch --flake .#kitty
```

Log out and back in once so the current login session picks up the new group,
then unplug/replug the Uno. Verify on the host:

```bash
id -nG | tr ' ' '\n' | grep '^kvm-arduino$'

DEV=$(
  lsusb -d 2341:0043 |
  awk '{gsub(":", "", $4); printf "/dev/bus/usb/%s/%s\n", $2, $4}'
)

ls -l "$DEV"
getfacl "$DEV"
```

The raw USB node should be owned by group `kvm-arduino` and be writable by the
group. This rule is intentionally limited to `2341:0043`; Arduino clones or
other boards with different USB vendor/product IDs need their own explicit rule.

---

## Shared development shells

The public `lib` exports include `mkPythonDevShell`, `mkArduinoDevShell`,
`mkCDevShell`, and `mkElectronDevShell`. For shells that check flake input
revisions, the consuming flake **must** supply its own lockfile path:

```nix
devShells.${system}.default = nixos-config.lib.mkPythonDevShell {
  inherit pkgs;
  inputs = { inherit nixos-config nixpkgs; };
  checkInputs = [ "nixos-config" ];
  flakeLockPath = ./flake.lock;
};
```

The lock path is relative to the **calling flake**, not this repository's
`lib/` directory. A nested flake therefore uses its own `./flake.lock`.
For shells without `checkInputs`, `inputs` and `flakeLockPath` are optional.


## Shared development shells (flake-only)

The helper functions `lib.mkPythonDevShell`, `lib.mkCDevShell`,
`lib.mkContextDevShell`, `lib.mkArduinoDevShell`,
`lib.mkElectronDevShell` and `lib.mkPythonVenvDevShell` are reusable in
projects with their own locked `nixos-config` input.

Every consuming project must pass `inputs = { inherit nixos-config; };`
and `flakeLockPath = ./flake.lock;` to get the **non-blocking** update warning.
The warning checks GitHub's current branch HEAD, respecting an explicit branch
in the input, and caches successful remote results for six hours. If offline,
it skips the check. To override the cache, use `DEVFLAKE_UPDATE_CHECK=force
nix develop`; to skip checks, set `DEVFLAKE_UPDATE_CHECK=off`.
No hook updates a lock file automatically.

The optional command `devflake-update` (available inside each shared DevShell)
updates only `nixos-config`, displays its Git diff, and evaluates the default
DevShell without building packages:

```bash
nix develop
devflake-update
```

**Python**: `pythonPackages = ps: [ ... ]` controls importable modules;
`pythonTools = ps: [ ... ]` adds optional developer modules (e.g. `ipython`,
`black`). Non-Python tools go into `extraPackages`. Bare Python is the default.

**C/C++**: default build system is `make`. Add e.g.
`buildSystems = [ "meson" "ninja" ];`, `debugTools = [ "gdb" ];`,
`utilityTools = [ "git" ];` as needed. Libraries remain in `extraBuildInputs`.

**ConTeXt**: `extraPackages` permits adding Python (e.g. PyMuPDF) without
`overrideAttrs`.

Reusable local smoke-test apps are documented in [Smoke tests](docs/smoke-tests.md).

**Arduino**: the shared shell uses the independently pinned
[`yabu76/tio`](https://github.com/yabu76/tio/tree/master_this_fork)
package instead of picocom/minicom. Update with `nix flake update tio-src` in
NixOS-Config, then build `nix build .#tio-fork`. Following the new template
in dependent repositories requires `nix flake update nixos-config` there.

---

## Codex CLI (kitty and tracy)

Codex is installed from the existing `nixpkgs-unstable` input, with native
configuration profiles managed in [codex.nix](./modules/home-manager/codex.nix).
No AI-specific development shell is needed. The cloud host is unchanged.

| Command | Model | Authentication / billing |
| --- | --- | --- |
| `codex` or `codex -p plus` | GPT-6.2 Sol, high | ChatGPT Plus OAuth |
| `codex -p free` | Particle-1 (free) | OpenRouter, dedicated zero-budget key |
| `codex -p op` | GPT-6.2 Astra, max | Dedicated OpenAI API project |

OP means Overpowered; cost is secondary within the configured monthly API
budget. The profiles configure no automatic paid fallback. OpenRouter
availability and free limits are provider-side; keep the key's spending limit
at zero if supported, and restrict it to free models using provider guardrails
if changing that limit. The actual OpenAI project spending limit is configured
in the OpenAI dashboard, not by Nix. It is not a local hard cap.

### First use

On each desktop, after rebuilding, replace any previous API-key login with
ChatGPT OAuth:

```bash
codex logout
codex login
codex login status
```

The two other profiles use command-backed bearer authentication and the
encrypted files `secrets/openai-codex.sops.env` and
`secrets/openrouter.sops.env`. They require the LUKS vault to be unlocked.
No API-key login, plaintext token file or global API environment variable is
needed. See [secrets/README.md](./secrets/README.md).

### Sessions and permissions

Use the profile flag before runtime subcommands, for example:

```bash
codex exec "Explain the current project."
codex -p free exec "Explain the current project."
codex -p op resume
codex -p plus resume
```

All profiles share `~/.codex` for local sessions. Resume a session using
the same profile; do not assume that moving a thread to a different
provider preserves its context behavior or confidentiality. The default
launcher selects Plus for runtime commands, not for management commands
such as login, logout, completion or doctor. Explicit CLI/config overrides
and manual model/provider changes are intentional escape hatches, not
protected billing boundaries.

The Home Manager profile TOMLs are read-only; change their defaults in Nix.
The base config and auth/session state remain writable. If an old
`~/.codex/config.toml` contains conflicting settings (for example legacy
sandbox or profile configuration), remove the conflicting settings first.
The sandbox extends Codex's workspace profile, denies known credential
paths (including the vault and Codex state) and disables network access in
agent commands by default. It filters credential-like environment names.
The API client itself can still access its provider. This is not a complete
isolation boundary: approved unsandboxed commands, trusted hooks/MCP servers,
other secret paths or explicit overrides require separate care. Do not send
confidential project data to third-party providers without permission.

### Updates

Update Codex together with the other Unstable packages:

```bash
nix flake update nixpkgs-unstable
git diff -- flake.lock
sudo nixos-rebuild switch --flake .#$(hostname)
codex --version
```

Use the package manager rather than Codex's self-update command.
The initial integration targets Codex 0.171.0. Smoke-test the three profiles
and sandbox behavior on a desktop before relying on them for real work:

```bash
codex -p plus exec "Reply with OK only."
codex -p free exec "Reply with OK only."
# The following makes a paid request:
codex -p op exec "Reply with OK only."
codex -p plus sandbox --permission-profile donner-workspace -- \
  sh -c 'test ! -r /secrets/sops/age/keys.txt && test ! -r "$HOME/.config/sops/age/keys.txt" && echo PASS'
```

Check the displayed provider/model and provider usage after each test.
The sandbox test must print PASS; first ensure that the vault is unlocked
and the age identity is readable outside the sandbox. Codex 0.171.0 selects
the host sandbox automatically (no `linux` positional argument).
The OP custom provider may log a model-catalog decoding error even when
inference succeeds; check the response and API project usage separately.
An auth failure or free quota exhaustion should be handled explicitly,
not by switching the session automatically to a paid provider.
