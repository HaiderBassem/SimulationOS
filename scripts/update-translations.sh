#!/usr/bin/env bash
# update-translations.sh - messages to translators and back (docs/translating.md).
#
#   scripts/update-translations.sh     extract the messages of the files in
#                                      po/POTFILES into po/simulationos.pot,
#                                      merge them into each po/LANG.po, and
#                                      build airootfs/usr/share/locale/LANG/
#                                      LC_MESSAGES/simulationos.mo
#
#   scripts/update-translations.sh --check
#                                      change nothing; fail if the code has
#                                      messages po/simulationos.pot lacks (or
#                                      the reverse), a .po lacks a message, or
#                                      a .mo is not built from its .po. Run by
#                                      validate-profile.sh.
#
# Commit what it changes: the image is built from the repository as it is.
set -euo pipefail
cd "$(dirname "$0")/.."
check=0; [ "${1:-}" = --check ] && check=1
for t in xgettext msgmerge msgfmt msgcmp msgunfmt; do
    command -v "$t" >/dev/null || { echo "update-translations: $t not found (install gettext)" >&2; exit 1; }
done

mapfile -t files < <(grep -v '^#' po/POTFILES | grep .)
sh=() py=()
for f in "${files[@]}"; do
    [ -f "$f" ] || { echo "update-translations: po/POTFILES lists $f, which does not exist" >&2; exit 1; }
    if [[ "$f" == *.py ]] || grep -q python < <(head -1 "$f"); then py+=("$f"); else sh+=("$f"); fi
done

pot=po/simulationos.pot
tmp="$(mktemp -d)"; trap '[ -n "$tmp" ] && rm -r -- "$tmp"' EXIT
new="$tmp/simulationos.pot"
common=(--from-code=UTF-8 --add-location=file --add-comments=TRANSLATORS: --sort-by-file --package-name=SimulationOS
        --msgid-bugs-address=https://github.com/HaiderBassem/SimulationOS/issues -o "$new")
: > "$new"
[ ${#sh[@]} -eq 0 ] || xgettext "${common[@]}" -L Shell -k -kgettext -keval_gettext \
    -keval_ngettext:1,2 "${sh[@]}"
[ ${#py[@]} -eq 0 ] || xgettext "${common[@]}" -j -L Python -k -k_ -kngettext:1,2 "${py[@]}"
# The creation date changes on every run; without it, the file changes only
# when the messages do.
sed -i '/^"POT-Creation-Date: /d' "$new"

if [ $check = 1 ]; then
    bad=0
    fail() { echo "update-translations --check: $*" >&2; bad=1; }
    msgcmp -m --use-untranslated "$pot" "$new" 2>"$tmp/err" || fail "messages in the code are missing from $pot:
$(cat "$tmp/err")"
    msgcmp -m --use-untranslated "$new" "$pot" 2>"$tmp/err" || fail "$pot has messages the code no longer uses:
$(cat "$tmp/err")"
    while read -r lang; do
        [ -n "$lang" ] && [[ "$lang" != \#* ]] || continue
        po="po/$lang.po" mo="airootfs/usr/share/locale/$lang/LC_MESSAGES/simulationos.mo"
        [ -f "$po" ] || { fail "po/LINGUAS lists $lang; $po does not exist"; continue; }
        msgcmp -m --use-untranslated "$po" "$new" 2>"$tmp/err" || fail "$po lacks messages:
$(cat "$tmp/err")"
        msgfmt -c -o "$tmp/$lang.mo" "$po" || { fail "$po does not compile"; continue; }
        # By content: the bytes msgfmt writes differ between gettext versions.
        # (No cmp: the build container's minimal image has no diffutils.)
        if [ ! -f "$mo" ] || [ "$(msgunfmt "$mo")" != "$(msgunfmt "$tmp/$lang.mo")" ]; then
            fail "$mo is not built from $po"
        fi
    done < po/LINGUAS
    [ $bad = 0 ] || { echo "Fix: scripts/update-translations.sh, then commit what it changes." >&2; exit 1; }
    exit 0
fi
mv "$new" "$pot"

while read -r lang; do
    [ -n "$lang" ] && [[ "$lang" != \#* ]] || continue
    po="po/$lang.po" mo="airootfs/usr/share/locale/$lang/LC_MESSAGES/simulationos.mo"
    [ -f "$po" ] || msginit --no-translator -l "$lang" -i "$pot" -o "$po"
    msgmerge -q --add-location=file --update --backup=none "$po" "$pot"
    mkdir -p "$(dirname "$mo")"
    msgfmt -c -o "$mo" "$po"
    printf '%s: ' "$lang"; msgfmt --statistics -o /dev/null "$po"
done < po/LINGUAS
