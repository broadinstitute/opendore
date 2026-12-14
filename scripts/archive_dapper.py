#!/usr/bin/env python3
"""Keep the installed DAPPER release in vendor/dapper-archive/, and check the converter's chains.

The service mints and checks ids with the one DAPPER release installed as the `dapper` package
(requirements.txt). An environment holds one release, so the releases used before it are kept as folders,
vendor/dapper-archive/<version>/: each is used to recognise what it minted and to re-mint a render as it would
have (docs/dapper-version-migration.md). This script writes that folder for the installed release. Run it
BEFORE moving the pin in requirements.txt to the next release:

    .venv/bin/python scripts/archive_dapper.py           # keeps the installed release: vendor/dapper-archive/0.3.4/
    # then change the pin in requirements.txt and reinstall:
    .venv/bin/pip install -r requirements-dev.txt
    .venv/bin/python scripts/archive_dapper.py --check   # the chains from every archived version to the new one

The folder holds what the service loads from an older release: every schema module, the identity module and its
test vectors, the converter and the module it imports, and the licence, with VENDOR.json naming the version, the
commit and each file's SHA-256. The service ignores a folder for the release that is still installed. `--check`
(and the test suite) confirm that DAPPER's converter steps lead from every archived version to the installed one;
if one is missing, objects minted under that version could not be migrated.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import dapper  # noqa: E402

from service import dapper_migration  # noqa: E402
from service.collections import identity_versions as iv  # noqa: E402

# Beside the schema modules: the identity module, DAPPER's release-to-release converter and the module it imports.
FILES = ["identity/dapper_identity.py", "identity/test_vectors.json", "converter/migrate.py",
         "tools/scientific_claims.py"]


def archive_installed() -> None:
    source, version = dapper.root(), dapper.__version__
    target = iv.ARCHIVE / version
    if target.exists():
        print(f"{target.relative_to(ROOT)} is already there; left as it is")
        return
    files = {}
    for rel in sorted(p.relative_to(source).as_posix() for p in (source / "schema").glob("*.yaml")) + FILES:
        out = target / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / rel, out)
        files[rel] = hashlib.sha256(out.read_bytes()).hexdigest()
    # DAPPER's licence travels with every copy of it; an installed package keeps it beside its metadata.
    shipped = importlib.metadata.distribution("dapper-model").files or []
    licence = next((f for f in shipped if f.name == "LICENSE"), None)
    if licence is not None:
        (target / "LICENSE").write_bytes(licence.locate().read_bytes())
        files["LICENSE"] = hashlib.sha256((target / "LICENSE").read_bytes()).hexdigest()
    (target / "VENDOR.json").write_text(json.dumps(
        {"repository": "broadinstitute/dapper", "ref": version, "commit": iv.installed_commit(), "files": files},
        indent=2) + "\n")
    print(f"kept dapper {version} in {target.relative_to(ROOT)}")


def check_chains() -> None:
    """Every archived version must reach the installed one through DAPPER's converter steps."""
    info = dapper_migration.version_info()
    commit = info["current"]["commit"]
    print(f"installed: dapper {info['current']['version']}" + (f" ({commit[:10]})" if commit else ""))
    for version, steps in sorted(info["chains"].items()):
        print(f"  migrates from {version}: {' -> '.join([version, *steps])}")
    if info["problems"]:
        raise SystemExit("the installed DAPPER cannot migrate everything stored before it:\n  "
                         + "\n  ".join(info["problems"])
                         + "\nAsk for the missing converter step in DAPPER before merging this release.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only print the converter's chains; archive nothing")
    args = parser.parse_args()
    if not args.check:
        archive_installed()
    check_chains()


if __name__ == "__main__":
    main()
