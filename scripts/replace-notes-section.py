#!/usr/bin/env python3
"""replace-notes-section.py CURRENT NEW HEADING - print CURRENT with one section taken from NEW.

The section is the lines from "## HEADING" up to the next "## " heading. Used to
put a mirror link into a published release's Download section while keeping
the rest of its notes (including GitHub's generated changelog) unchanged.
"""
import re
import sys


def section(text, heading):
    m = re.search(rf"^## {re.escape(heading)}\n.*?(?=^## |\Z)", text, re.M | re.S)
    if not m:
        sys.exit(f"replace-notes-section: no '## {heading}' section")
    return m


if len(sys.argv) != 4:
    sys.exit(__doc__)
current = open(sys.argv[1], encoding="utf-8").read().replace("\r\n", "\n")
new = open(sys.argv[2], encoding="utf-8").read()
old, fresh = section(current, sys.argv[3]), section(new, sys.argv[3])
sys.stdout.write(current[:old.start()] + fresh.group(0) + current[old.end():])
