#!/usr/bin/env bash
set -euo pipefail
tasks=$(cd "${1:?Pass the directory containing the urfave__cli task folders}" && pwd -P)
cd "$(dirname "$0")"

# Keep each control in its own writable layer and mount only the grading inputs.
while read -r task control reward; do
    bundle=$tasks/urfave__cli-$task
    docker run --rm --pull=never --network none -i -w /workspace \
        --mount "type=bind,src=$bundle/tests,dst=/tests,readonly" \
        --mount "type=bind,src=$bundle/solution/patch.diff,dst=/solution/patch.diff,readonly" \
        "cli-replay:$task" python3 - "$task" "$control" "$reward" < case.py
done <<'CASES'
2237 base 0
2237 full 1
2237 unrelated 0
2237 max-zero 0.5
2237 min-above-max 0.5
2237 both 1
2237 reworded 0
2237 prefixed 1
2256 base 0
2256 full 1
2256 root 0
2256 subcommands 0
2256 one-level 0
2256 no-aliases 0
2256 no-parent-alias 0
2256 no-child-alias 0
2256 invoke-alias 0
CASES
