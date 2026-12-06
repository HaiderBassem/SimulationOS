#!/usr/bin/env bash
# shell-files.sh - list every shell file in the repository, one per line.
#
# The one definition of "what ShellCheck checks", used by CI (validate.yml)
# and by validate-profile.sh, so the two cannot disagree. A shell file is:
#   *.sh, a file whose first line is a sh/bash shebang (some simos-*
#   commands are Python), or a sourced file that says "# shellcheck shell=bash"
#   (common.sh).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

case "${1:-}" in -h|--help) sed -n '2,9s/^# \{0,1\}//p' "$0"; exit 0 ;; esac

if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    files() { git ls-files; }
else                                    # an exported tree, e.g. in a build container
    files() { find . -path ./.git -prune -o -path ./work -prune -o -path ./out -prune \
                     -o -path ./.cache -prune -o -type f -print | sed 's#^\./##' | sort; }
fi

while IFS= read -r f; do
    [ -f "$f" ] || continue
    case "$f" in
        *.sh) echo "$f" ;;
        *.md|*.png|*.svg|*.jpg|*.conf|*.desc|*.qml|*.css|*.json|*.jsonc|*.lua|*.py|*.yml|*.yaml|*.txt) ;;
        *) if grep -qE '^#!.*\b(ba)?sh\b' < <(head -1 "$f") || grep -qx '# shellcheck shell=bash' "$f"; then
               echo "$f"
           fi ;;
    esac
done < <(files)
