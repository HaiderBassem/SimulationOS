"""simos-welcome: what each answer in the setup actually does.

The real script runs with the repository's common.sh and stub commands; a
fake wofi answers each question by its prompt (which steps appear depends on
the machine: a battery with a charge limit, an NVIDIA GPU), and Esc for any
question the test does not answer.
"""
import json
import glob
import os
import stat
import subprocess
import tempfile
import unittest

from helpers import BIN, LIB, REPO

WOFI = r'''#!/bin/bash
# --prompt P: answer with the first line containing the text $ANSWERS maps P to.
prompt=""; while [ $# -gt 0 ]; do [ "$1" = --prompt ] && prompt="$2"; shift; done
lines="$(cat)"
echo "wofi: $prompt" >> "$LOG"
want="$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))
print(next((v for k, v in a.items() if k in sys.argv[2]), ""))' "$ANSWERS" "$prompt")"
[ -n "$want" ] || exit 1
case "$want" in typed:*) echo "${want#typed:}"; exit 0 ;; esac
grep -F -m1 -- "$want" <<<"$lines" || exit 1
'''
LOGGER = '#!/bin/bash\necho "$(basename "$0") $*" >> "$LOG"\n'
STUBS = {
    "wofi": WOFI,
    "busctl": "#!/bin/sh\nexit 0\n",
    "simos-update": "#!/bin/sh\necho 0\n",
    "sleep": "#!/bin/sh\nexit 0\n",
}
LOGGED = ["simos-wallpaper", "simos-theme", "simos-prayer", "simos-battery", "simos-layout",
          "kitty", "notify-send", "systemctl", "hyprctl", "sudo"]


class Harness(unittest.TestCase):
    """The script, its stubs and a home of its own; no tests here."""
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="simos-welcome-")
        stubs = os.path.join(self.dir, "bin")
        os.mkdir(stubs)
        for name in LOGGED:
            STUBS.setdefault(name, LOGGER)
        for name, body in STUBS.items():
            path = os.path.join(stubs, name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, stat.S_IRWXU)
        with open(os.path.join(BIN, "simos-welcome")) as f:
            script = (f.read()
                      .replace("/usr/lib/simulationos/common.sh", os.path.join(LIB, "common.sh"))
                      # never the live session's branch, whatever the test machine has installed
                      .replace("/usr/local/bin/simulationos-install", os.path.join(self.dir, "absent")))
        self.script = os.path.join(self.dir, "simos-welcome")
        with open(self.script, "w") as f:
            f.write(script)
        self.log = os.path.join(self.dir, "log")
        self.answers = os.path.join(self.dir, "answers.json")
        self.home = os.path.join(self.dir, "home")
        os.mkdir(self.home)
        self.env = dict(os.environ, PATH=stubs + ":/usr/bin:/bin", LOG=self.log, ANSWERS=self.answers,
                        HOME=self.home, XDG_CONFIG_HOME=os.path.join(self.home, ".config"),
                        XDG_STATE_HOME=os.path.join(self.home, ".local", "state"))

    def tearDown(self):
        subprocess.run(["rm", "-r", "--", self.dir], check=False)

    def run_welcome(self, answers, *args):
        with open(self.answers, "w") as f:
            json.dump(answers, f)
        p = subprocess.run(["bash", self.script, *args], env=self.env, capture_output=True, text=True,
                           timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        if not os.path.exists(self.log):
            return ""
        with open(self.log) as f:
            return f.read()

    def setting(self, key):
        try:
            with open(os.path.join(self.home, ".config", "simulationos", "simos.conf")) as f:
                for line in f:
                    if line.startswith(key + "="):
                        return line.split("=", 1)[1].strip()
        except OSError:
            pass
        return None


class Welcome(Harness):
    def test_prayer_times_on(self):
        # The label said "Turn them on" while the check looked for "Show":
        # turning them on turned them off (v2026.12.06).
        log = self.run_welcome({"Prayer times": "Turn them on"}, "setup")
        self.assertEqual(self.setting("PRAYER_TIMES"), "1")
        self.assertIn("simos-prayer pick", log)

    def test_prayer_times_off(self):
        log = self.run_welcome({"Prayer times": "No thanks"}, "setup")
        self.assertEqual(self.setting("PRAYER_TIMES"), "0")
        self.assertNotIn("simos-prayer", log)

    def test_prayer_times_skipped_changes_nothing(self):
        self.run_welcome({}, "setup")
        self.assertIsNone(self.setting("PRAYER_TIMES"))

    def test_second_keyboard_language(self):
        self.run_welcome({"Keyboard languages": "(Arabic)"}, "setup")
        with open(os.path.join(self.home, ".config", "hypr", "simos-setup.lua")) as f:
            lua = f.read()
        self.assertRegex(lua, r'kb_layout = "[a-z]+,ara"')

    def test_finishing_says_ready(self):
        log = self.run_welcome({}, "setup")
        self.assertIn("SimulationOS is ready", log)
        self.assertTrue(os.path.exists(os.path.join(self.home, ".local", "state", "simulationos", "welcomed")))

    def test_dont_ask_again(self):
        log = self.run_welcome({"Welcome to SimulationOS": "Don't ask again"})
        self.assertTrue(os.path.exists(os.path.join(self.home, ".local", "state", "simulationos", "welcomed")))
        self.assertNotIn("Setup ", log.replace("Setup is waiting", ""))

    def test_typed_text_is_not_a_choice(self):
        # wofi returns whatever was typed when it matches no line; that is
        # not "Set up" nor "Don't ask again".
        log = self.run_welcome({"Welcome to SimulationOS": "typed:set up"})
        self.assertIn("Setup is waiting", log)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".local", "state", "simulationos", "welcomed")))



def real_locale():
    """A UTF-8 locale other than C: glibc's gettext ignores LANGUAGE under C."""
    out = subprocess.run(["locale", "-a"], capture_output=True, text=True).stdout.split()
    return next((loc for loc in out if loc.lower().endswith(("utf8", "utf-8"))
                 and not loc.lower().startswith(("c.", "posix"))), None)


LOCALE = real_locale()


@unittest.skipUnless(LOCALE, "no UTF-8 locale other than C here; glibc gettext ignores LANGUAGE under C")
class WelcomeInArabic(Harness):
    """The same setup with LANGUAGE=ar: Arabic on screen, the same effects.
    Answers are chosen by their Arabic label, so a translated label that no
    longer matched its effect would fail here."""
    def setUp(self):
        super().setUp()
        self.env.update(LANG=LOCALE, LANGUAGE="ar",
                        SIMOS_LOCALEDIR=os.path.join(REPO, "airootfs", "usr", "share", "locale"))

    def test_prayer_times_on_by_the_arabic_label(self):
        log = self.run_welcome({"مواقيت الصلاة": "فعّلها"}, "setup")
        self.assertIn("wofi: الإعداد ", log)
        self.assertEqual(self.setting("PRAYER_TIMES"), "1")

    def test_dont_ask_again_by_the_arabic_label(self):
        log = self.run_welcome({"مرحبًا بك في SimulationOS": "لا تسألني مجددًا"})
        self.assertTrue(os.path.exists(os.path.join(self.home, ".local", "state", "simulationos", "welcomed")))
        self.assertNotIn("الإعداد بانتظارك", log)

    def test_finishing_says_ready_in_arabic(self):
        log = self.run_welcome({}, "setup")
        self.assertIn("SimulationOS جاهز", log)


class PythonCatalogue(unittest.TestCase):
    """simos.i18n, in a process of its own (the catalogue is read at import)."""
    def say(self, language, code):
        env = dict(os.environ, LANGUAGE=language, LC_ALL="", LC_MESSAGES="", LANG="C.UTF-8",
                   SIMOS_LOCALEDIR=os.path.join(REPO, "airootfs", "usr", "share", "locale"),
                   PYTHONPATH=LIB)
        return subprocess.run(["python3", "-c", "from simos.i18n import _, ngettext\n" + code],
                              env=env, capture_output=True, text=True, check=True).stdout.strip()

    def test_arabic(self):
        self.assertEqual(self.say("ar", 'print(_("Battery"))'), "البطارية")

    def test_arabic_plural_forms(self):
        code = 'print("|".join(ngettext("Install $n update now", "Install $n updates now", n) for n in (1, 2, 11)))'
        self.assertEqual(self.say("ar", code).split("|"),
                         ["ثبّت التحديث الآن ($n)", "ثبّت التحديثين الآن ($n)", "ثبّت $n تحديثًا الآن"])

    def test_no_catalogue_is_english(self):
        self.assertEqual(self.say("xx", 'print(_("Battery"))'), "Battery")

    def test_every_language_has_its_catalogue(self):
        with open(os.path.join(REPO, "po", "LINGUAS")) as f:
            langs = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
        built = {p.split(os.sep)[-3] for p in glob.glob(os.path.join(
            REPO, "airootfs", "usr", "share", "locale", "*", "LC_MESSAGES", "simulationos.mo"))}
        self.assertEqual(set(langs), built)


if __name__ == "__main__":
    unittest.main()
