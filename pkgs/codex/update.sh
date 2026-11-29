#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../.."
release=$(curl --fail --silent --show-error --location https://api.github.com/repos/openai/codex/releases/latest)
tag=$(jq -er '.tag_name' <<<"$release")
[[ "$tag" =~ ^rust-v([0-9]+\.[0-9]+\.[0-9]+)$ ]] || { echo "Unexpected release: $tag" >&2; exit 1; }
version="${BASH_REMATCH[1]}"
commit=$(curl --fail --silent --show-error --location "https://api.github.com/repos/openai/codex/commits/$tag" | jq -er '.sha')
[[ "$commit" =~ ^[0-9a-f]{40}$ ]]
package=pkgs/codex/codex.nix
if grep -Fq "version = \"$version\";" "$package" && grep -Fq "buildCommit = \"$commit\";" "$package"; then
  echo "Codex $version already pinned"
  exit 0
fi
sed -i -E "s|buildCommit = \"[0-9a-f]{40}\";|buildCommit = \"$commit\";|" "$package"
bash pkgs/codex/v8/update.sh "$commit"
nix-update codex --flake --version "$version" --override-filename "$package"
echo "Review the changes, then run: nix build .#codex -L"
