#!/usr/bin/env python3
"""Write the software bill of materials (SBOM) of a built SimulationOS image.

Reads the pacman database of the image's root filesystem and writes:
  <iso>.spdx.json   SPDX 2.3: the ISO, every package in it, versions,
                    licences, homepages and package URLs (purl)
  <iso>.packages.txt   "name version", one package per line

Usage: make-sbom.py ISO DBPATH OUTDIR
       make-sbom.py --update-ids      refresh scripts/spdx-ids.txt
       make-sbom.py --self-test       check the licence parser
  ISO     the built ISO (its name and SHA-256 identify the SBOM)
  DBPATH  the image's pacman database, e.g. work/x86_64/airootfs/var/lib/pacman

Timestamps come from SOURCE_DATE_EPOCH when set, so the SBOM of a
reproducible build is reproducible too. Needs only the Python standard
library and pacman. Licence identifiers are checked against the SPDX License
List pinned in scripts/spdx-ids.txt; anything else (old Arch names such as
GPL2, "custom") is recorded as NOASSERTION with pacman's text kept in
licenseComments, which is what SPDX prescribes.
"""
import datetime, hashlib, json, os, re, subprocess, sys

SIMPLE_LICENSE = re.compile(r"^[A-Za-z0-9.+-]+$")
LICENSE_REF = re.compile(r"^LicenseRef-[A-Za-z0-9.-]+$")   # SPDX idstring: no "+"
IDS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "spdx-ids.txt")
LIST_URL = "https://raw.githubusercontent.com/spdx/license-list-data/{tag}/json/{name}.json"


def load_ids(path=IDS_FILE):
    """The SPDX licence and exception identifiers (scripts/spdx-ids.txt)."""
    licenses, exceptions = set(), set()
    with open(path) as f:
        for line in f:
            kind, _, ident = line.strip().partition(" ")
            if kind == "license":
                licenses.add(ident)
            elif kind == "exception":
                exceptions.add(ident)
    return licenses, exceptions


LICENSES, EXCEPTIONS = load_ids()


def update_ids():
    """Refresh spdx-ids.txt from the latest SPDX License List release."""
    import urllib.request
    with urllib.request.urlopen("https://api.github.com/repos/spdx/license-list-data/releases/latest") as r:
        tag = json.load(r)["tag_name"]
    data = {}
    for name in ("licenses", "exceptions"):
        with urllib.request.urlopen(LIST_URL.format(tag=tag, name=name)) as r:
            data[name] = json.load(r)
    lic = sorted(x["licenseId"] for x in data["licenses"]["licenses"] if not x.get("isDeprecatedLicenseId"))
    exc = sorted(x["licenseExceptionId"] for x in data["exceptions"]["exceptions"] if not x.get("isDeprecatedLicenseId"))
    with open(IDS_FILE, "w") as f:
        f.write(f"# SPDX License List {data['licenses']['licenseListVersion']} ({tag}), used by make-sbom.py.\n")
        f.write("# Refresh: scripts/make-sbom.py --update-ids (needs network; review the diff).\n")
        f.write("# license <id>  /  exception <id>; deprecated identifiers omitted.\n")
        f.writelines(f"license {i}\n" for i in lic)
        f.writelines(f"exception {i}\n" for i in exc)
    print(f"{IDS_FILE}: {len(lic)} licences, {len(exc)} exceptions ({tag})")


def packages(dbpath):
    out = subprocess.run(["pacman", "-Qi", "--dbpath", dbpath], check=True,
                         capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"}).stdout
    pkg, key = {}, None
    for line in out.splitlines() + [""]:
        if not line.strip():
            if pkg:
                yield pkg
            pkg, key = {}, None
        elif line[:1] != " " and ":" in line:
            key, _, val = line.partition(":")
            key = key.strip()
            pkg[key] = val.strip()
        elif key:                                   # wrapped continuation
            pkg[key] += "  " + line.strip()         # (two spaces: a list entry)


def _entry_expr(entry):
    """One pacman licence entry as an SPDX expression, or None if it is not one."""
    words = entry.replace("(", " ( ").replace(")", " ) ").split()
    ops = {"AND", "OR", "WITH", "(", ")"}
    if not words or not all(w in ops or SIMPLE_LICENSE.match(w) for w in words):
        return None
    depth, prev = 0, "OP"
    for i, w in enumerate(words):
        depth += (w == "(") - (w == ")")
        if depth < 0:
            return None
        kind = "OP" if w in ("AND", "OR", "WITH", "(") else "ID"
        if kind == "ID" and prev == "ID" and w != ")":
            return None             # two identifiers in a row: not an expression
        if w not in ops:
            after_with = i > 0 and words[i - 1] == "WITH"
            if after_with and w not in EXCEPTIONS:
                return None         # WITH must name an SPDX exception
            if not after_with and w not in LICENSES and not LICENSE_REF.match(w):
                return None         # not on the SPDX License List (GPL2, BSD, custom, ...)
        prev = "ID" if w == ")" else kind
    if depth or prev == "OP":
        return None
    return " ".join(entry.split())


def license_expr(raw):
    """pacman's Licenses field as an SPDX expression, or NOASSERTION.

    pacman separates licence ENTRIES with two spaces; all of them apply, so
    they are joined with AND. Each entry is an identifier or a full SPDX
    expression (AND / OR / WITH, parentheses), kept as written and
    parenthesised when combined. Anything else (custom:..., free text) makes
    the whole field NOASSERTION; the caller keeps the raw text.
    """
    raw = (raw or "").strip()
    if not raw or raw == "None":
        return "NOASSERTION"
    exprs = []
    for entry in re.split(r"\s{2,}", raw):
        e = _entry_expr(entry)
        if e is None:
            return "NOASSERTION"
        if " " in e and len(re.split(r"\s{2,}", raw)) > 1 and not (e.startswith("(") and e.endswith(")")):
            e = f"({e})"
        if e not in exprs:
            exprs.append(e)
    return " AND ".join(exprs)


def spdx_id(name):
    return "SPDXRef-Package-" + re.sub(r"[^A-Za-z0-9.-]", "-", name)


def main(iso, dbpath, outdir):
    iso_name = os.path.basename(iso)
    h = hashlib.sha256()
    with open(iso, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    iso_sha = h.hexdigest()
    epoch = int(os.environ.get("SOURCE_DATE_EPOCH") or datetime.datetime.now(datetime.timezone.utc).timestamp())
    created = datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    version = iso_name.removeprefix("simulationos-").removesuffix("-x86_64.iso")

    pkgs = sorted(packages(dbpath), key=lambda p: p["Name"])
    if len(pkgs) < 100:
        sys.exit(f"make-sbom: only {len(pkgs)} packages in {dbpath}; is that the image's database?")

    doc = {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": iso_name,
        "documentNamespace": f"https://github.com/HaiderBassem/SimulationOS/sbom/{iso_name}-{iso_sha}",
        "creationInfo": {"created": created,
                         "creators": ["Organization: SimulationOS", "Tool: simulationos-make-sbom"]},
        "documentDescribes": ["SPDXRef-ISO"],
        "packages": [{
            "name": "SimulationOS",
            "SPDXID": "SPDXRef-ISO",
            "versionInfo": version,
            "packageFileName": iso_name,
            "primaryPackagePurpose": "OPERATING-SYSTEM",
            "downloadLocation": f"https://github.com/HaiderBassem/SimulationOS/releases/tag/v{version}",
            "homepage": "https://github.com/HaiderBassem/SimulationOS",
            "checksums": [{"algorithm": "SHA256", "checksumValue": iso_sha}],
            "filesAnalyzed": False,
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": "GPL-3.0-only",
            "copyrightText": "NOASSERTION",
        }],
        "relationships": [],
    }
    for p in pkgs:
        entry = {
            "name": p["Name"],
            "SPDXID": spdx_id(p["Name"]),
            "versionInfo": p["Version"],
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": license_expr(p.get("Licenses")),
            "copyrightText": "NOASSERTION",
            "externalRefs": [{
                "referenceCategory": "PACKAGE-MANAGER",
                "referenceType": "purl",
                "referenceLocator": f"pkg:alpm/arch/{p['Name']}@{p['Version']}?arch={p.get('Architecture', 'any')}",
            }],
        }
        if p.get("URL") and p["URL"] != "None":
            entry["homepage"] = p["URL"]
        if p.get("Description"):
            entry["summary"] = p["Description"]
        if entry["licenseDeclared"] == "NOASSERTION" and p.get("Licenses") not in (None, "", "None"):
            entry["licenseComments"] = "pacman: " + p["Licenses"]
        doc["packages"].append(entry)
        doc["relationships"].append({"spdxElementId": "SPDXRef-ISO",
                                     "relationshipType": "CONTAINS",
                                     "relatedSpdxElement": entry["SPDXID"]})
    refs = sorted({r for p in doc["packages"] for r in re.findall(r"LicenseRef-[A-Za-z0-9.-]+", p["licenseDeclared"])})
    if refs:
        doc["hasExtractedLicensingInfos"] = [{
            "licenseId": r,
            "name": r.removeprefix("LicenseRef-"),
            "extractedText": "A licence without an SPDX identifier, named by the package. "
                             "Its text is in /usr/share/licenses/<package>/ on SimulationOS.",
        } for r in refs]
    doc["relationships"].insert(0, {"spdxElementId": "SPDXRef-DOCUMENT",
                                    "relationshipType": "DESCRIBES",
                                    "relatedSpdxElement": "SPDXRef-ISO"})

    base = os.path.join(outdir, iso_name)
    with open(base + ".spdx.json", "w") as f:
        json.dump(doc, f, indent=1, sort_keys=False)
        f.write("\n")
    with open(base + ".packages.txt", "w") as f:
        f.writelines(f"{p['Name']} {p['Version']}\n" for p in pkgs)
    print(f"make-sbom: {len(pkgs)} packages -> {base}.spdx.json, {base}.packages.txt")


SELF_TEST = [
    ("MIT", "MIT"),
    ("GPL-2.0-or-later  LGPL-2.1-or-later", "GPL-2.0-or-later AND LGPL-2.1-or-later"),
    ("MIT OR Apache-2.0", "MIT OR Apache-2.0"),
    ("GPL-3.0-or-later WITH GCC-exception-3.1  GFDL-1.3-or-later",
     "(GPL-3.0-or-later WITH GCC-exception-3.1) AND GFDL-1.3-or-later"),
    ("0BSD OR ISC  ISC", "(0BSD OR ISC) AND ISC"),
    ("GPL-2.0-only AND (GPL-2.0-only OR LGPL-2.1-only)", "GPL-2.0-only AND (GPL-2.0-only OR LGPL-2.1-only)"),
    ("LicenseRef-Foo.1  MIT", "LicenseRef-Foo.1 AND MIT"),
    ("MIT  MIT", "MIT"),
    # Not valid SPDX: recorded as NOASSERTION, never guessed.
    ("custom:none", "NOASSERTION"), ("MIT  custom:Public_Domain", "NOASSERTION"),
    ("GPL2", "NOASSERTION"), ("BSD", "NOASSERTION"), ("MIT BSD-3-Clause", "NOASSERTION"),
    ("GPL-3.0-only  Qt-GPL-exception-1.0", "NOASSERTION"), ("MIT WITH GPL-2.0-only", "NOASSERTION"),
    ("LicenseRef-sdbus-c++-x", "NOASSERTION"), ("(MIT", "NOASSERTION"), ("MIT OR", "NOASSERTION"),
    ("None", "NOASSERTION"), ("", "NOASSERTION"),
]


def self_test():
    bad = 0
    for raw, want in SELF_TEST:
        got = license_expr(raw)
        if got != want:
            bad += 1
            print(f"FAIL {raw!r}: {got!r}, expected {want!r}")
    print(f"make-sbom self-test: {len(SELF_TEST) - bad}/{len(SELF_TEST)} passed")
    return bad == 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(0 if self_test() else 1)
    if sys.argv[1:] == ["--update-ids"]:
        update_ids()
        sys.exit(0)
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
