#!/usr/bin/env python3
"""Check that every relative link and #anchor in the Markdown docs resolves.

Usage: scripts/check-doc-links.py [repo root]   (exit 1 on any broken link)
"""
import re, os, sys, glob
root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); bad = 0
def anchors(path):
    out = set()
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^#{1,6}\s+(.*)", line)
        if m:
            t = m.group(1).strip().lower()
            t = re.sub(r"[^\w\- ]", "", t).replace(" ", "-")
            out.add(t)
    return out
files = [f for f in glob.glob(root + "/**/*.md", recursive=True) if "/work/" not in f and "/out/" not in f and "/node_modules/" not in f]
for f in sorted(files):
    text = open(f, encoding="utf-8").read()
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    for link in re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'src="([^"]+)"', text):
        if re.match(r"^(https?:|mailto:)", link): continue
        target, _, frag = link.partition("#")
        if link.startswith("../../"): continue   # GitHub-relative (issues, discussions)
        p = os.path.normpath(os.path.join(os.path.dirname(f), target)) if target else f
        if not os.path.exists(p):
            print(f"BROKEN {os.path.relpath(f, root)}: {link}"); bad += 1; continue
        if frag and p.endswith(".md") and frag not in anchors(p):
            print(f"ANCHOR {os.path.relpath(f, root)}: {link}"); bad += 1
print(f"{len(files)} files, {bad} problems"); sys.exit(1 if bad else 0)
