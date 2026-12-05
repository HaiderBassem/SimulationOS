"""Search as a command palette: ranking, the action list, SSH hosts."""
import os
import shutil
import subprocess
import tempfile
import time
import unittest

from helpers import LIB
from simos import palette as p

ROOT = os.path.join(LIB, "..", "..", "..")
MENU = os.path.join(ROOT, "usr", "local", "bin", "simos-menu")


class Ranking(unittest.TestCase):
    def test_name_beats_description(self):
        self.assertGreater(p.match("wifi", "Wi-Fi", "Networks in range"),
                           p.match("wifi", "Why doesn't the internet work?", "Wi-Fi, address, router"))

    def test_every_word_must_match(self):
        self.assertEqual(p.match("night off", "Night light on", "warmer colours"), 0)

    def test_ranking_1000_entries_is_fast(self):
        entries = [(f"Entry {i}", f"description {i} word{i % 37}", "Category") for i in range(1000)]
        start = time.perf_counter()
        for q in ("entry 5", "word3", "cat", "zzz"):
            [p.match(q, *e) for e in entries]
        per_query_ms = (time.perf_counter() - start) * 1000 / 4
        self.assertLess(per_query_ms, 25, f"{per_query_ms:.1f} ms per keystroke")


class Actions(unittest.TestCase):
    def test_parse(self):
        a = p.parse_actions("󰖩  Wi-Fi\tsimos-wifi\tConnections\tNetworks in range\nbroken line\n󰌾  Lock\tsimos-lock\n")
        self.assertEqual([(x.title, x.glyph, x.command, x.category) for x in a],
                         [("Wi-Fi", "󰖩", "simos-wifi", "Connections"), ("Lock", "󰌾", "simos-lock", "")])

    def test_the_shipped_list(self):
        out = subprocess.run(["bash", MENU, "--actions"], capture_output=True, text=True, timeout=5).stdout
        actions = p.parse_actions(out)
        self.assertGreater(len(actions), 25)
        for a in actions:
            self.assertTrue(a.glyph and a.title and a.category and a.description, a)
        self.assertEqual(len({a.title for a in actions}), len(actions), "titles must be unique")
        top = max(actions, key=lambda a: p.match("internet", a.title, a.description, a.category, a.command))
        self.assertEqual(top.command, "simos-center --network")


class Ssh(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="simos-ssh-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w") as f:
            f.write(text)
        return path

    def test_hosts(self):
        self.write("work.conf", "Host build\n  HostName 10.0.0.5\n")
        cfg = self.write("config", f"""# comment
Include {self.dir}/*.conf
Host *
  ServerAliasInterval 30
Host pi homelab   # two aliases
  HostName 192.168.0.50
  User bit
Host !bad -oProxyCommand=x web-?
Match host foo
  User nobody
Host=gitlab
  HostName=gitlab.example.org
Host pi
  User other
""")
        hosts = p.ssh_hosts(cfg)
        self.assertEqual([h.alias for h in hosts], ["build", "pi", "homelab", "gitlab"])
        self.assertEqual((hosts[1].hostname, hosts[1].user), ("192.168.0.50", "bit"))   # first value wins
        self.assertEqual(hosts[3].hostname, "gitlab.example.org")

    def test_include_loop_and_missing_file(self):
        a = self.write("a", f"Include {self.dir}/b\nHost one\n")
        self.write("b", f"Include {self.dir}/a\nHost two\n")
        self.assertEqual([h.alias for h in p.ssh_hosts(a)], ["two", "one"])
        self.assertEqual(p.ssh_hosts(os.path.join(self.dir, "missing")), [])

    def test_the_command_never_takes_an_option(self):
        cmd = p.ssh_command(p.SshHost("pi"))
        self.assertEqual(cmd[-3:], ["ssh", "--", "pi"])
        self.assertIsNone(p.HOST_NAME.match("-oProxyCommand=touch /tmp/x"))


if __name__ == "__main__":
    unittest.main()
