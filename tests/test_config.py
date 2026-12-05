"""The simos.conf schema, and that the shell and Python read settings alike."""
import atexit
import os
import shutil
import subprocess
import tempfile
import unittest

import helpers
from simos import config, diagnose

SHIPPED = os.path.join(helpers.REPO, "airootfs", "etc", "xdg", "simulationos", "simos.conf")
COMMON = os.path.join(helpers.LIB, "common.sh")

TMP = tempfile.mkdtemp(prefix="simos-config-test-")
atexit.register(shutil.rmtree, TMP, True)


def user_file(text):
    d = tempfile.mkdtemp(dir=TMP)
    os.makedirs(os.path.join(d, "simulationos"))
    path = os.path.join(d, "simulationos", "simos.conf")
    with open(path, "w") as f:
        f.write(text)
    return d, path


class Schema(unittest.TestCase):
    def test_the_shipped_file_matches_the_schema(self):
        with open(SHIPPED) as f:
            self.assertEqual(config.check_shipped(f.read()), [])

    def test_every_default_is_valid_and_numbers_have_ranges(self):
        for k in config.KEYS:
            self.assertIsNone(k.check(k.default), k.name)
            if k.kind in ("int", "float"):
                self.assertIsNotNone(k.low, k.name)
                self.assertIsNotNone(k.high, k.name)
            if k.kind == "text" and k.pattern:
                self.assertTrue(k.hint, f"{k.name}: a pattern needs a hint in plain words")

    def test_kinds(self):
        S = config.SCHEMA
        self.assertIsNone(S["BLUR"].check("1"))
        self.assertIsNotNone(S["BLUR"].check("true"))          # the shell compares with 1
        self.assertIsNone(S["GAPS_IN"].check("08"))
        self.assertIsNotNone(S["GAPS_IN"].check("41"))
        self.assertIsNotNone(S["GAPS_IN"].check("4.5"))
        self.assertIsNotNone(S["GAPS_IN"].check("4px"))
        self.assertIsNone(S["POINTER_SPEED"].check("-0.5"))
        self.assertIsNotNone(S["POINTER_SPEED"].check("-1.5"))
        self.assertIsNone(S["APPEARANCE"].check("light"))
        self.assertIsNotNone(S["APPEARANCE"].check("Light"))
        self.assertIsNone(S["THEME_CUSTOM"].check("3584e4,f6d32d"))
        self.assertIsNotNone(S["THEME_CUSTOM"].check("blue"))
        self.assertIsNotNone(S["OCR_LANGS"].check("eng;rm -rf"))
        self.assertIsNone(S["DEV_KEEP"].check(""))              # empty = the default, always valid


class Effective(unittest.TestCase):
    def test_invalid_falls_back_and_is_reported(self):
        _, path = user_file("GAPS_IN=wide\nAPPEARANCE=light\nGAPSIN=3\n")
        values, problems = config.effective(SHIPPED, path)
        self.assertEqual(values["GAPS_IN"], "4")
        self.assertEqual(values["APPEARANCE"], "light")
        self.assertEqual([(p.key, p.line) for p in problems], [("GAPS_IN", 1), ("GAPSIN", 3)])
        self.assertIn("did you mean GAPS_IN", problems[1].message)

    def test_typed_get(self):
        _, path = user_file('BLUR=0\nPOINTER_SPEED="0.3"\n')
        self.assertIs(config.get("BLUR", SHIPPED, path), False)
        self.assertEqual(config.get("POINTER_SPEED", SHIPPED, path), 0.3)
        self.assertEqual(config.get("GAPS_IN", SHIPPED, path), 4)

    def test_a_missing_user_file_is_fine(self):
        values, problems = config.effective(SHIPPED, os.path.join(TMP, "nope", "simos.conf"))
        self.assertEqual(problems, [])
        self.assertEqual(values["FOCUS_MINUTES"], "25")

    def test_health_reports_invalid_settings(self):
        _, path = user_file("NIGHT_TEMP=99999\n")
        found = diagnose.check_config(path, SHIPPED)
        self.assertEqual(found[0].id, "config-invalid")
        self.assertEqual(found[0].confidence, diagnose.VERIFIED)
        self.assertIn("NIGHT_TEMP=99999", found[0].evidence[0])
        _, good = user_file("NIGHT_TEMP=3500\n")
        self.assertEqual(diagnose.check_config(good, SHIPPED), [])


class ShellAgrees(unittest.TestCase):
    """simos_get (bash) and config.effective (Python) give the same value."""

    @classmethod
    def setUpClass(cls):
        cls.schema = os.path.join(TMP, "simos.conf.schema")
        with open(cls.schema, "w") as f:
            f.write(config.tsv())

    def shell_values(self, home, keys):
        script = f'. "{COMMON}"; for k in {" ".join(keys)}; do printf "%s=%s\\n" "$k" "$(simos_get "$k" DEFAULT)"; done'
        env = dict(os.environ, XDG_CONFIG_HOME=home, SIMOS_SYSTEM_CONF=SHIPPED, SIMOS_SCHEMA=self.schema,
                   XDG_STATE_HOME=os.path.join(TMP, "state"), XDG_RUNTIME_DIR=TMP)
        out = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, check=True).stdout
        return dict(line.split("=", 1) for line in out.splitlines())

    def test_same_values_for_valid_and_invalid_input(self):
        text = "\n".join([
            "OSD_STEP=abc", "BATTERY_LOW= 30 ", "NIGHT_TEMP=99999", "APPEARANCE=light", "PRAYER_ASR=maliki",
            "GAPS_IN=08", 'THEME_CUSTOM="ff0000,00ff00"', "OCR_LANGS=eng;rm", "REPEAT_RATE=-5",
            "BLUR=yes", "DEV_KEEP=db proxy", "LAYOUT_NEW_WINDOW=keep", "FOCUS_MINUTES=",
            "ROUNDING=12", "ROUNDING=99",              # the last line wins, and 99 is out of range
        ]) + "\n"
        home, path = user_file(text)
        keys = [k.name for k in config.KEYS if k.kind != "float"]   # the shell checks floats by form only
        py, _ = config.effective(SHIPPED, path)
        sh = self.shell_values(home, keys)
        for k in keys:
            self.assertEqual(sh[k], py[k] if py[k] != "" else "DEFAULT", k)


if __name__ == "__main__":
    unittest.main()
