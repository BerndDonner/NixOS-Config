{ inputs }:

# Both the patched and reference builds use exactly the same locked sources.
packageSet: args:
packageSet.callPackage ./luametatex.nix (
  args // {
    contextSource = inputs.context-src;
    contextRevision = inputs.context-src.rev or "unknown";
    moduleFilter = inputs.filter-src;
  }
)
