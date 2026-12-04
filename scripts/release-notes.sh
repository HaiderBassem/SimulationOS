#!/usr/bin/env bash
# release-notes.sh - the Markdown notes of a release, on stdout.
#
# Environment (set by release.yml):
#   TAG VERSION ISO SHA256 SIZE REPO GITHUB_SHA   always
#   PARTS     space-separated part names, empty for a single-file ISO
#   MIRROR    single-file download URL, empty without a mirror
# The highlights come from this version's section of CHANGELOG.md.
set -euo pipefail
: "${TAG:?}" "${VERSION:?}" "${ISO:?}" "${SHA256:?}" "${SIZE:?}" "${REPO:?}" "${GITHUB_SHA:?}"
PARTS="${PARTS:-}" MIRROR="${MIRROR:-}"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
read -r -a parts <<< "$PARTS"
base="https://github.com/$REPO/releases/download/$TAG"
fence='```'

# This version's section of CHANGELOG.md, without its heading.
awk -v v="$VERSION" '
    /^## \[/ { on = index($0, "[" v "]") > 0; next }
    /^\[[^]]+\]: / { next }
    on' "$REPO_DIR/CHANGELOG.md" | sed -e '/./,$!d'
echo

echo "## Download"
echo
if [ -n "$MIRROR" ]; then
    echo "**[Download $ISO]($MIRROR)** ($SIZE, one file), then check it against [\`SHA256SUMS\`]($base/SHA256SUMS)."
    echo
fi
if [ "${#parts[@]}" -gt 0 ]; then
    if [ -n "$MIRROR" ]; then
        echo "From GitHub, the ISO comes in ${#parts[@]} parts, because GitHub limits each file to 2 GiB."
    else
        echo "The ISO ($SIZE) comes in ${#parts[@]} parts, because GitHub limits each file to 2 GiB."
    fi
    echo "Download every \`.part\` file and \`SHA256SUMS\` into one folder, then join them:"
    echo
    echo "**Linux, macOS**"
    echo
    echo "${fence}sh"
    echo "cat $ISO.part* > $ISO"
    echo "sha256sum -c SHA256SUMS --ignore-missing     # macOS: shasum -a 256 -c SHA256SUMS --ignore-missing"
    echo "$fence"
    echo
    echo "**Windows** (PowerShell, in the download folder)"
    echo
    echo "${fence}powershell"
    plus="$(printf '%s+' "${parts[@]}")"
    echo "cmd /c copy /b ${plus%+} $ISO"
    echo "(Get-FileHash $ISO).Hash -eq '$SHA256'     # True"
    echo "$fence"
else
    echo "Download [\`$ISO\`]($base/$ISO) ($SIZE) and [\`SHA256SUMS\`]($base/SHA256SUMS), then check it:"
    echo
    echo "${fence}sh"
    echo "sha256sum -c SHA256SUMS --ignore-missing"
    echo "$fence"
fi
echo
echo "SHA-256 of the ISO: \`$SHA256\`"
echo
echo "## Install"
echo
echo "Write the ISO to a USB stick of 8 GB or more ([balenaEtcher](https://etcher.balena.io), [Rufus](https://rufus.ie) in DD mode, [Ventoy](https://www.ventoy.net) or \`dd\`), boot from it with Secure Boot off, and click **Install SimulationOS** in the top bar. It boots on both UEFI and legacy BIOS computers."
echo
echo "The [install guide](https://github.com/$REPO/blob/$TAG/docs/install.md) covers every step, dual boot with Windows, virtual machines and troubleshooting. Already running SimulationOS? \`simos-update\` keeps it current."
echo
echo "## Verify"
echo
echo "This release passed the full pipeline on its tagged commit: static validation, ISO build and inspection, UEFI and BIOS boot, live desktop health, and a complete graphical installation booted from disk."
echo
echo "${fence}sh"
echo "# Built by this repository's release pipeline, from commit ${GITHUB_SHA::12}:"
echo "gh attestation verify $ISO -R $REPO"
echo "# The SBOM describes exactly this ISO:"
echo "gh attestation verify $ISO -R $REPO --predicate-type https://spdx.dev/Document/v2.3"
echo "$fence"
echo
echo "\`$ISO.spdx.json\` is the software bill of materials (SPDX 2.3): every package in the image with its version and licence. \`$ISO.packages.txt\` is the same list as plain text."
