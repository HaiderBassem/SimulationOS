#!/usr/bin/env bash
# release-assets.sh - turn a tested ISO into the files of a GitHub Release.
#
#   scripts/release-assets.sh out/simulationos-<v>-x86_64.iso release/
#
# Writes into the (new) release directory:
#   the ISO itself, or <iso>.part0, .part1, ... when it is at least 2 GiB
#   (GitHub's per-asset limit); the parts are joined back and must give the
#   ISO's SHA-256, or nothing is written;
#   <iso>.spdx.json, <iso>.packages.txt, build-info.json (from beside the ISO);
#   SHA256SUMS covering the ISO and every file above.
#
# In GitHub Actions it also sets the step outputs size, sha256 and parts.
# SIMOS_ASSET_LIMIT and SIMOS_PART_SIZE (bytes) override the limits, for tests.
set -euo pipefail

die() { echo "release-assets: $*" >&2; exit 1; }
[ $# -eq 2 ] || die "usage: release-assets.sh ISO RELEASE_DIR"
src="$1" dest="$2"
[ -f "$src" ] || die "no ISO at $src"
[ -f "$src.sha256" ] || die "no checksum at $src.sha256"
[ ! -e "$dest" ] || die "$dest already exists"

iso="${src##*/}" dir="$(dirname "$src")"
limit="${SIMOS_ASSET_LIMIT:-$((2 * 1024 * 1024 * 1024))}"
part_size="${SIMOS_PART_SIZE:-$((1900 * 1024 * 1024))}"
size="$(stat -c %s "$src")"
sha="$(cut -d' ' -f1 < "$src.sha256")"
[ "$(sha256sum "$src" | cut -d' ' -f1)" = "$sha" ] || die "$iso does not match its checksum"

mkdir -p "$dest"
trap 'rm -rf "$dest"' ERR
parts=()
if [ "$size" -ge "$limit" ]; then
    split -b "$part_size" -d -a 1 "$src" "$dest/$iso.part"
    for p in "$dest/$iso".part*; do parts+=("${p##*/}"); done
    [ "${#parts[@]}" -le 10 ] || die "more than 10 parts; raise SIMOS_PART_SIZE"
    joined="$(cat "$dest/$iso".part* | sha256sum | cut -d' ' -f1)"
    [ "$joined" = "$sha" ] || die "the joined parts do not match the ISO ($joined != $sha)"
else
    cp "$src" "$dest/"
fi
for f in "$iso.spdx.json" "$iso.packages.txt" build-info.json; do
    [ -s "$dir/$f" ] || die "missing $dir/$f"
    cp "$dir/$f" "$dest/"
done

sums="$(
    cd "$dest"
    echo "$sha  $iso"
    for f in *; do
        [ "$f" = "$iso" ] || sha256sum "$f"
    done
)"
printf '%s\n' "$sums" > "$dest/SHA256SUMS"
trap - ERR

if [ -n "${GITHUB_OUTPUT:-}" ]; then
    {
        echo "size=$(numfmt --to=iec --suffix=B "$size")"
        echo "sha256=$sha"
        echo "parts=${parts[*]}"
    } >> "$GITHUB_OUTPUT"
fi
echo "release-assets: $iso ($size bytes) -> $dest: ${#parts[@]} part(s)"
cat "$dest/SHA256SUMS"
