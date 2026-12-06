"""Messages in the user's language: GNU gettext, domain "simulationos".

    from simos.i18n import _, ngettext
    _("Battery")
    _("Install {n} updates").format(n=n)          # a translation may move {n}
    ngettext("{n} update", "{n} updates", n).format(n=n)

The language comes from LANGUAGE, LC_ALL, LC_MESSAGES and LANG, as for any
gettext program; with no catalogue for it, the English text is used.
Catalogues: /usr/share/locale/LANG/LC_MESSAGES/simulationos.mo, built from
po/ in the repository (docs/translating.md).
"""
import gettext
import os

DOMAIN = "simulationos"
LOCALEDIR = os.environ.get("SIMOS_LOCALEDIR", "/usr/share/locale")

_catalogue = gettext.translation(DOMAIN, LOCALEDIR, fallback=True)
_ = _catalogue.gettext
ngettext = _catalogue.ngettext
