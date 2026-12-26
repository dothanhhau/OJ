#!/usr/bin/env bash
# Use a private test installation of VNOJ judge-server. Never pass the production judge key.
set -euo pipefail
if [[ $# != 2 ]]; then
    echo "Usage: bash scripts/verify_classroom_judge.sh JUDGE_SOURCE TEST_RUNTIME_YML" >&2
    exit 2
fi
script_dir=$(cd "$(dirname "$0")" && pwd)
config=$(realpath "$2")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python "$script_dir/classroom_fixtures.py" "$tmp/fixtures"
cd "$1"
python -m dmoj.testsuite -e CPP17 --no-ansi -c "$config" "$tmp/fixtures" 2>&1 | tee "$tmp/log"
if grep -qiE 'Skipped|ptrace.*(failed|not permitted)|failed self-test' "$tmp/log"; then
    echo 'Judge skipped or failed a required check. Not accepted.' >&2
    exit 1
fi
if [[ $(grep -Ec 'Test case[[:space:]]+[0-9]+ AC ' "$tmp/log") != 100 ]]; then
    echo 'Expected exactly 100 accepted cases.' >&2
    exit 1
fi
for problem in schooladd schoolfunc; do
    grep -qF "Result of case cpp17 for $problem: Success" "$tmp/log" || {
        echo "Missing positive judge result for $problem." >&2
        exit 1
    }
done
