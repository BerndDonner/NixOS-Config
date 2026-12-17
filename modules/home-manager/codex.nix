# Personal coding agent, shared by kitty and tracy.
{ config, pkgs, lib, ... }:

let
  codex = pkgs.codex;
  home = config.home.homeDirectory;
  codexHome = "${home}/.codex";

  # These commands are executed by the Codex client, not by an agent shell.
  # Only encrypted SOPS files enter the store. Never eval the decrypted dotenv.
  mkToken = name: variable: secret:
    pkgs.writeShellScript "codex-token-${name}" ''
      set +x
      set -euo pipefail
      export SOPS_AGE_KEY_FILE=/secrets/sops/age/keys.txt
      unset SOPS_AGE_KEY SOPS_AGE_KEY_CMD
      dotenv="$(${pkgs.sops}/bin/sops decrypt \
        --input-type dotenv --output-type dotenv ${secret})"
      token=""
      while IFS= read -r line; do
        case "$line" in
          ${variable}=*)
            if [[ -n "$token" ]]; then
              echo "Duplicate Codex credential" >&2
              exit 1
            fi
            token="''${line#*=}"
            ;;
        esac
      done <<< "$dotenv"
      unset dotenv line
      if [[ ! "$token" =~ ^sk-[A-Za-z0-9_-]+$ ]]; then
        echo "Missing or invalid Codex credential (${name})" >&2
        exit 1
      fi
      printf '%s\n' "$token"
    '';

  freeToken = mkToken "free" "OPENROUTER_API_KEY"
    ../../secrets/openrouter.sops.env;
  opToken = mkToken "op" "OPENAI_API_KEY"
    ../../secrets/openai-codex.sops.env;

  # Preserve dev-shell PATH and build variables, but do not pass common
  # credentials or login-shell initialization to agent commands.
  # The rclone and OO7 keyring directories (and kitty's legacy KWallet)
  # are symlinks into /secrets. Deny their real target via /secrets, not the symlink paths:
  # bubblewrap refuses to mount a deny mask on a symlink destination.
  protectedPaths = [
    "/secrets"
    "${home}/.ssh"
    "${home}/.gnupg"
    "${home}/.aws"
    "${home}/.netrc"
    "${home}/.git-credentials"
    "${home}/.config/gh"
    "${home}/.config/sops"
    codexHome
  ];

  common = {
    approval_policy = "on-request";
    default_permissions = "donner-workspace";
    permissions.donner-workspace = {
      description = "Workspace writes; deny reads of known credential and Codex state paths.";
      extends = ":workspace";
      filesystem = lib.genAttrs protectedPaths (_: "deny");
      network.enabled = false;
    };

    allow_login_shell = false;
    shell_environment_policy = {
      "inherit" = "all";
      ignore_default_excludes = false;
      filters = lib.genAttrs [
        "*KEY*" "*TOKEN*" "*SECRET*" "*PASSWORD*" "*PASSWD*"
        "*CREDENTIAL*" "*AUTH*" "*COOKIE*" "SOPS_*" "AGE_*"
      ] (_: "exclude");
    };
    history.persistence = "save-all";
  };

  provider = name: url: token: {
    inherit name;
    base_url = url;
    wire_api = "responses";
    auth = {
      command = toString token;
      timeout_ms = 15000;
    };
  };

  profiles = {
    plus = lib.recursiveUpdate common {
      model_provider = "openai";
      model = "gpt-6.2-sol";
      model_reasoning_effort = "high";
      forced_login_method = "chatgpt";
      service_tier = "default";
    };

    free = lib.recursiveUpdate common {
      model_provider = "donner-free";
      model = "particle-ai/particle-1:free";
      model_reasoning_effort = "medium";
      model_providers.donner-free =
        (provider "OpenRouter Free" "https://openrouter.ai/api/v1" freeToken) // {
          stream_max_retries = 5;
          stream_retry_initial_delay_ms = 2000;
          stream_retry_max_delay_ms = 30000;
        };
      web_search = "disabled";
      features = {
        apps = false;
      };
    };

    op = lib.recursiveUpdate common {
      model_provider = "donner-op";
      model = "gpt-6.2-astra";
      model_reasoning_effort = "max";
      model_providers.donner-op =
        (provider "OpenAI API (OP)" "https://api.openai.com/v1" opToken) // {
          model_catalog_url = "https://chatgpt.com/backend-api/codex/models";
        };
      service_tier = "default";
    };
  };

  # Serialize the current Nix policy as TOML inline values. Passing complete
  # top-level tables avoids dotted-path parsing of literal filesystem keys
  # (e.g. /home/.../.ssh). JSON string escaping is valid TOML for our values.
  inlineToml = value:
    if builtins.isAttrs value then
      "{ " + lib.concatStringsSep ", " (lib.mapAttrsToList
        (key: item: "${builtins.toJSON key} = ${inlineToml item}") value) + " }"
    else if builtins.isList value then
      "[" + lib.concatMapStringsSep ", " inlineToml value + "]"
    else if builtins.isString value || builtins.isBool value || builtins.isInt value then
      builtins.toJSON value
    else
      throw "Unsupported value in Codex launcher policy";

  profileArgs = lib.mapAttrs (_: settings:
    lib.concatLists (lib.mapAttrsToList
      (key: value: [ "-c" "${key}=${inlineToml value}" ]) settings)
  ) profiles;

  # Nix owns policy; Codex owns state. Native profile files are writable.
  # Apply policy on every launch; preserve management-subcommand behavior.
  launcher = pkgs.writeShellScriptBin "codex" ''
    export CODEX_HOME=${lib.escapeShellArg codexHome}
    unset OPENAI_API_KEY CODEX_API_KEY OPENROUTER_API_KEY OPENAI_BASE_URL

    case "''${1-}" in
      login)
        exec ${lib.getExe codex} -c 'forced_login_method="chatgpt"' "$@"
        ;;
      logout|completion|update|doctor|features|plugin|app-server|remote-control|cloud|cloud-tasks|apply|a|debug|execpolicy|exec-server|git-credential|migrate-rollouts|responses-api-proxy|tcp-tunnel)
        exec ${lib.getExe codex} "$@"
        ;;
    esac

    args=("$@")
    profile=""
    explicit_profile=false
    for ((i=0; i<''${#args[@]}; i++)); do
      arg="''${args[i]}"
      case "$arg" in
        --) break ;;
        -c|--config)
          # Skip the value of an explicit config override.
          i=$((i + 1))
          ;;
        -p|--profile)
          if (( i + 1 >= ''${#args[@]} )); then
            echo "Missing Codex profile name" >&2
            exit 2
          fi
          i=$((i + 1))
          profile="''${args[i]}"
          explicit_profile=true
          ;;
        --profile=*)
          profile="''${arg#--profile=}"
          explicit_profile=true
          ;;
        -p?*)
          profile="''${arg#-p}"
          profile="''${profile#=}"
          explicit_profile=true
          ;;
      esac
    done

    if [[ "$explicit_profile" == false ]]; then
      profile=plus
      set -- --profile plus "$@"
    fi

    case "$profile" in
      ${lib.concatStringsSep "\n      " (lib.mapAttrsToList
        (name: args: "${name}) policy=( ${lib.escapeShellArgs args} ) ;;")
        profileArgs)}
      *)
        echo "Unsupported Codex profile: $profile (expected free, plus or op)" >&2
        exit 2
        ;;
    esac

    exec ${lib.getExe codex} "''${policy[@]}" "$@"
  '';

  # Keep upstream completions and helper binaries. The wrapper execs the
  # real packaged binary, so its packaged resources remain discoverable.
  profiledCodex = pkgs.symlinkJoin {
    name = "codex-profiled-${codex.version}";
    paths = [ codex ];
    postBuild = ''
      rm "$out/bin/codex"
      ln -s ${lib.getExe launcher} "$out/bin/codex"
    '';
  };
in
{
  # Use the same Bubblewrap package as the local Codex derivation.
  # Codex otherwise warns about missing bwrap on PATH and uses its bundled link.
  home.packages = [ profiledCodex pkgs.unstable.bubblewrap ];

}
