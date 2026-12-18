# Mitos editor

Mitos (`ms`) replaces the custom Helix/Steel build on kitty, tracy and cloud.
Its upstream flake follows our existing `nixpkgs-unstable` input, with no
separate nixpkgs or Rust toolchain pin. The editor revision follows normal
flake updates. Mitos 0.3.0 was built with our unstable pin and tested for
persistent cursor positions, including multiple editor processes, on kitty.

`modules/home-manager/mitos.nix` generates `~/.config/mitos/config.toml` and
`languages.toml` on all hosts. It keeps the Gruvbox theme, modal editing,
formatting and other existing editor preferences using Mitos's own settings.
The statusline places the filename on the left because there is no center
section. All hosts expose the common Nix, Python, Bash and Markdown tools in the
editor's PATH (project devShell tools take precedence for those resolved
via PATH). Kitty and tracy additionally retain the workstation language
servers. The Nix and workstation TypeScript formatter overrides use the
same selected unstable packages as before. Black, shfmt and Prettier are
also available to the editor without adding new language-specific
format-on-save overrides for Python, Bash or Markdown.

There is no Steel runtime, cursor-history cog or native locking helper.
Mitos remembers cursor positions natively, restores sessions in detected
workspaces, and keeps its mutable history and session state outside Git.
Persistent undo is optional and is left at its upstream default. Existing
Helix history is not migrated or deleted; Mitos starts with its own history.

The interactive shell editor variables and the tmux editor binding now
use `ms`. Existing shells and tmux servers may need to reload their settings.

## Update and verification

Run `nix flake lock` after adding the Mitos input, so it is locked and the
unused Helix/Steel dependency graph is removed without updating unrelated
inputs. Then build and deploy the host normally.

After activation:

```sh
ms --version
ms --health
ms --health nix
ms --health python
ms --health bash
ms --health markdown
ms flake.nix
```

Check cursor restoration when reopening a file and when closing two instances
that edited different files. Also check workspace restoration with bare
`ms`, clipboard integration, the language servers and formatters actually
used, and the tmux editor binding. Missing tools for languages not used on
the host are expected in the health report. See the [Mitos configuration
reference](https://mitos.computer/docs/configuration.html) and
[sessions guide](https://mitos.computer/docs/sessions.html).
