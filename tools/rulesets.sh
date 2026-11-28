#!/usr/bin/env bash
# Apply .github/rulesets/*.json to the GitHub repository (ADR 0014).
#
#   tools/rulesets.sh [owner/repo]     default: the repository of this checkout
#
# A ruleset that already exists under the same name is updated, so the files
# stay the source of truth. Needs `gh` logged in as an admin of the repository,
# `jq`, and a repository that may have rulesets (public, or GitHub Pro).
set -euo pipefail
cd "$(dirname "$0")/.."

repo="${1:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}"
existing="$(gh api "repos/$repo/rulesets" --paginate)"

for file in .github/rulesets/*.json; do
  name="$(jq -r .name "$file")"
  id="$(jq -r --arg name "$name" '.[] | select(.name == $name) | .id' <<<"$existing")"
  if [ -n "$id" ]; then
    gh api --method PUT "repos/$repo/rulesets/$id" --input "$file" >/dev/null
    echo "updated: $name"
  else
    gh api --method POST "repos/$repo/rulesets" --input "$file" >/dev/null
    echo "created: $name"
  fi
done
