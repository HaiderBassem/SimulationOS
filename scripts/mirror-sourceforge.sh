#!/usr/bin/env bash
# mirror-sourceforge.sh ISO VERSION - upload a single-file ISO to SourceForge.
#
# Uploads the ISO and, from the same folder, SHA256SUMS and the SBOM
# (<iso>.spdx.json) to /home/frs/project/$SF_PROJECT/$VERSION/ over rsync+ssh,
# then checks the size of the uploaded ISO. rsync verifies every transfer
# with its own checksum; the host key must match .github/sourceforge_known_hosts.
#
# Environment: SF_PROJECT (unix name), SF_USER, SF_KEY (private key text).
# Prints the download URL on stdout.
set -euo pipefail
die() { echo "mirror-sourceforge: $*" >&2; exit 1; }

[ $# -eq 2 ] || die "usage: $0 ISO VERSION"
iso="$1" version="$2"
: "${SF_PROJECT:?}" "${SF_USER:?}" "${SF_KEY:?}"
[[ "$SF_PROJECT" =~ ^[a-z0-9][a-z0-9-]*$ ]] || die "SF_PROJECT '$SF_PROJECT' is not a SourceForge unix name"
[[ "$version" =~ ^[0-9]{4}\.[0-9]{2}\.[0-9]{2}(-[0-9A-Za-z.]+)?$ ]] || die "bad version '$version'"
[ -f "$iso" ] || die "no ISO at $iso"
dir="$(dirname "$iso")" name="$(basename "$iso")"
for f in SHA256SUMS "$name.spdx.json"; do [ -f "$dir/$f" ] || die "missing $dir/$f"; done

root="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
install -m 600 /dev/null "$work/key"
printf '%s\n' "$SF_KEY" > "$work/key"
ssh_cmd="ssh -i $work/key -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$root/.github/sourceforge_known_hosts"
dest="$SF_USER@frs.sourceforge.net:/home/frs/project/$SF_PROJECT"

# A local folder named after the version creates the remote one, without
# relying on --mkpath (rsync 3.2.3+) on SourceForge's side.
mkdir "$work/$version"
for f in "$name" SHA256SUMS "$name.spdx.json"; do ln -s "$(realpath "$dir/$f")" "$work/$version/$f"; done
rsync -rtL --partial --info=stats1 -e "$ssh_cmd" "$work/$version" "$dest/" >&2

remote="$(rsync --list-only -e "$ssh_cmd" "$dest/$version/$name" | awk '{gsub(",", "", $2); print $2}')"
[ "$remote" = "$(stat -c %s "$iso")" ] || die "uploaded size '$remote' differs from $(stat -c %s "$iso")"
echo "mirror-sourceforge: $name ($remote bytes) is on SourceForge" >&2
echo "https://sourceforge.net/projects/$SF_PROJECT/files/$version/$name/download"
