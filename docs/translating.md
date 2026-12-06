# Translating SimulationOS

SimulationOS's own messages (the `simos-*` commands, the first-login setup,
notifications) use GNU gettext, the same system as the rest of the desktop:
one text domain, `simulationos`, and a catalogue per language.

| What | Where |
|---|---|
| Files with messages | `po/POTFILES` |
| Languages | `po/LINGUAS` |
| Template (all messages, generated) | `po/simulationos.pot` |
| A language's translations | `po/LANG.po` (e.g. `po/ar.po`) |
| Built catalogue, shipped in the image (generated) | `airootfs/usr/share/locale/LANG/LC_MESSAGES/simulationos.mo` |

The built catalogues are committed because the image is built from the
repository as it is. `scripts/validate-profile.sh` (and CI) runs
`scripts/update-translations.sh --check`, which fails when the code has
messages the template lacks (or the reverse), a `.po` lacks a message, a
translation drops or renames a variable, or a `.mo` is not built from its
`.po`.

## Which language is shown

The usual variables, in gettext's order: `LANGUAGE`, `LC_ALL`, `LC_MESSAGES`,
`LANG`. The installer sets `LANG` from the language you choose and generates
that locale. To see the desktop's messages in Arabic while keeping English
elsewhere, set `LANGUAGE=ar` (in `~/.config/environment.d/`). A message with no
translation is shown in English.

One glibc rule to know: shell commands ignore `LANGUAGE` while the locale is
`C` or `C.UTF-8`, so a real locale must be set (any, e.g. `en_US.UTF-8`).
Python commands do not have this limit.

## Translating

1. Edit `po/LANG.po` (Poedit, Lokalize, or a text editor). Keep every
   `$name` (shell) or `{name}` (Python) and every `%d`/`%s` exactly; they may
   move within the sentence. Keyboard shortcuts (`Super+D`) and product names
   stay as they are on the keyboard and on screen.
2. `scripts/update-translations.sh` (needs `gettext`): rebuilds the catalogue
   and prints how many messages are translated.
3. Commit `po/LANG.po` and the `.mo` together.

A new language: add its code to `po/LINGUAS` and run the script; it creates
`po/LANG.po` from the template.

## Making a message translatable

Shell, in a command that sources `common.sh`:

```bash
"$(gettext "Battery")"
"$(eval_gettext "Only my keyboard (\$base)")"          # variables as \$name
"$(eval_ngettext "Install \$n update now" "Install \$n updates now" "$n")"
```

Python:

```python
from simos.i18n import _, ngettext
_("Battery")
_("Only my keyboard ({base})").format(base=base)
ngettext("{n} update", "{n} updates", n).format(n=n)
```

Then add the file to `po/POTFILES` if it is not there, run
`scripts/update-translations.sh`, and commit the template, the `.po` files and
the `.mo` files with the change.

Never act on a translated text: compare keys, not labels. The first-login
setup's `ask` returns the key of the answer chosen for this reason (#86).

## Coverage

| Part | Translatable | Arabic |
|---|---|---|
| First-login setup (`simos-welcome`) | yes | complete |
| Notifications of the other `simos-*` commands | not yet | — |
| Settings (Super+S) | not yet | — |
| Keyboard-shortcut descriptions (Super+/) | not yet | — |

The Arabic catalogue was written by the maintainers; corrections from native
speakers are welcome (issue #13).
