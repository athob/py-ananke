#!/usr/bin/env python
#
# Author: Adrien CR Thob
# Copyright (C) 2026  Adrien CR Thob
#
# This file is part of the py-ananke project,
# <https://github.com/athob/py-ananke>, which is licensed
# under the GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later).
#
# The full copyright notice, including terms governing use, modification,
# and redistribution, is contained in the files LICENSE and COPYRIGHT,
# which can be found at the root of the source code distribution tree:
# - LICENSE <https://github.com/athob/py-ananke/blob/main/LICENSE>
# - COPYRIGHT <https://github.com/athob/py-ananke/blob/main/COPYRIGHT>
#
"""
What CI checks about the distributions that a build of py-ananke makes.

    check_dist.py DIST

DIST holds what ``python -m build`` made: one sdist and one wheel, and nothing else. ``twine check``
reads their description; this reads what they hold:

* the sdist has what an install from it needs (``setup.py`` and the tools it imports, ``.gitmodules``,
  where the installer reads the addresses of the two siblings, the package with its ``py.typed`` marker
  and its license), and none of what an install fetches elsewhere (the sources of the siblings) or what
  is not part of the package (the source of the JOSS paper);
* the wheel is a pure Python one, holds the package with its ``py.typed`` marker, its license and its
  version, and nothing else (no tests, no sibling);
* each has the version in its file name baked in ``ananke/_version.py`` by versioneer, which can only
  name a version where git is, so a build from sources that git does not describe would say ``0+unknown``:
  the commit it was built from (40 hexadecimal digits), a tree that was not modified, and a date;
* the two were built from the same commit, and say the same version in their metadata.

Only the standard library is used, and ``packaging`` for the versions when it is there.
"""
import argparse
import email.parser
import json
import re
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from packaging.version import InvalidVersion, Version
except ImportError:  # the check still works, on the versions as they are written
    Version = None  # type: ignore[assignment,misc]

NAME = "ananke"
# what an install from the sdist needs: setup.py imports _build_utils and versioneer, whose configuration is in
# setup.cfg; .gitmodules is where the installer reads the addresses of the siblings, which are fetched, not shipped
SDIST_REQUIRED = [
    "PKG-INFO", "setup.py", "setup.cfg", "pyproject.toml", "MANIFEST.in", "README.md", "requirements.txt", "LICENSE", "COPYRIGHT", ".gitmodules",
    "versioneer.py", "src/_build_utils.py",
    f"src/{NAME}/__init__.py", f"src/{NAME}/py.typed", f"src/{NAME}/_version.py", f"src/{NAME}/__license__/LICENSE",
]
# what the sdist must not hold: the siblings are fetched when the package is installed, and the source of the paper
# (joss/) is not part of the package
SDIST_FORBIDDEN = ["py-EnBiD-ananke", "py-Galaxia-ananke", "joss", ".git"]
WHEEL_REQUIRED = [f"{NAME}/__init__.py", f"{NAME}/py.typed", f"{NAME}/_version.py", f"{NAME}/__license__/LICENSE"]
VERSION_FILE = f"{NAME}/_version.py"
BAKED_RE = re.compile(r"^version_json = '''\n(.*?)\n'''  # END VERSION_JSON$", re.MULTILINE | re.DOTALL)
SDIST_NAME_RE = re.compile(rf"^{NAME}-(?P<version>.+)\.tar\.gz$")
WHEEL_NAME_RE = re.compile(rf"^{NAME}-(?P<version>[^-]+)-(?P<tags>[^-]+-[^-]+-[^-]+)\.whl$")


def normalize(version: str) -> str:
    """The version as pip and the indexes write it (1.0.0-rc1 is 1.0.0rc1), when packaging is there."""
    version = version.strip()
    if Version is not None:
        try:
            return str(Version(version))
        except InvalidVersion:
            pass
    return version


def baked_version(text: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """(what versioneer baked in the text of a _version.py, why there is none)."""
    match = BAKED_RE.search(text)
    if not match:
        return None, "has no version baked in (it is the one of a source tree, which only a git checkout can complete)"
    try:
        baked = json.loads(match.group(1))
    except ValueError as error:
        return None, f"has a baked version that is not JSON ({error})"
    if not isinstance(baked, dict):
        return None, "has a baked version that is not a JSON object"
    return baked, ""


def problems_of_baked(label: str, text: str, version: str) -> Tuple[List[str], Optional[Dict[str, Any]]]:
    """What is wrong with the version that the _version.py of LABEL has baked in, given the VERSION of its file name."""
    baked, reason = baked_version(text)
    if baked is None:
        return [f"{label}: {VERSION_FILE} {reason}"], None
    problems = []
    if not isinstance(baked.get("version"), str) or normalize(baked["version"]) != normalize(version):
        problems.append(f"{label}: {VERSION_FILE} says version {baked.get('version')!r}, the file name says {version!r}")
    revision = baked.get("full-revisionid")
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        problems.append(f"{label}: {VERSION_FILE} has no commit to say what it was built from (full-revisionid is {revision!r})")
    if baked.get("dirty") is not False:
        problems.append(f"{label}: {VERSION_FILE} says the tree was modified (dirty is {baked.get('dirty')!r}): "
                        "what was built is not exactly a commit")
    if not isinstance(baked.get("date"), str) or not baked["date"].strip():
        problems.append(f"{label}: {VERSION_FILE} has no date (date is {baked.get('date')!r})")
    if baked.get("error") is not None:
        problems.append(f"{label}: {VERSION_FILE} was baked with an error that versioneer reported: {baked['error']!r}")
    return problems, baked


def problems_of_metadata(label: str, text: str, version: str) -> List[str]:
    """What is wrong with the name and the version in the PKG-INFO or the METADATA of LABEL."""
    metadata = email.parser.Parser().parsestr(text)
    problems = []
    if metadata.get("Name") != NAME:
        problems.append(f"{label}: the name in the metadata is {metadata.get('Name')!r}, not {NAME!r}")
    if normalize(metadata.get("Version") or "") != normalize(version):
        problems.append(f"{label}: the version in the metadata is {metadata.get('Version')!r}, the file name says {version!r}")
    return problems


def tar_text(archive: tarfile.TarFile, name: str) -> str:
    handle = archive.extractfile(name)
    return handle.read().decode("utf-8") if handle is not None else ""


def check_sdist(path: Path) -> Tuple[List[str], Optional[Dict[str, Any]]]:
    """(the problems of the sdist at PATH, what it has baked in)."""
    label = path.name
    match = SDIST_NAME_RE.match(label)
    if not match:
        return [f"{label}: not named {NAME}-VERSION.tar.gz"], None
    version, top = match.group("version"), label[:-len(".tar.gz")]
    try:
        archive = tarfile.open(path)
    except (tarfile.TarError, OSError) as error:
        return [f"{label}: cannot be read as a tar archive ({error})"], None
    with archive:
        members = archive.getmembers()
        outside = sorted(m.name for m in members if m.name != top and not m.name.startswith(top + "/"))
        if outside:
            return [f"{label}: holds {outside[:3]} outside of its folder {top}/"], None
        names = {m.name[len(top) + 1:] for m in members if m.name != top and not m.isdir()}
        problems = [f"{label}: lacks {name}" for name in SDIST_REQUIRED if name not in names]
        for name in SDIST_FORBIDDEN:
            found = sorted(n for n in names if n == name or n.startswith(name + "/"))
            if found:
                problems.append(f"{label}: holds {found[0]}"
                                + (f" and {len(found) - 1} more" if len(found) > 1 else "")
                                + ", which is not part of the sdist")
        baked = None
        version_file = f"src/{VERSION_FILE}"
        if version_file in names:
            found_problems, baked = problems_of_baked(label, tar_text(archive, f"{top}/{version_file}"), version)
            problems += found_problems
        if "PKG-INFO" in names:
            problems += problems_of_metadata(label, tar_text(archive, f"{top}/PKG-INFO"), version)
    return problems, baked


def check_wheel(path: Path) -> Tuple[List[str], Optional[Dict[str, Any]]]:
    """(the problems of the wheel at PATH, what it has baked in)."""
    label = path.name
    match = WHEEL_NAME_RE.match(label)
    if not match:
        return [f"{label}: not named {NAME}-VERSION-PYTHON-ABI-PLATFORM.whl"], None
    version = match.group("version")
    problems = []
    if match.group("tags") != "py3-none-any":
        problems.append(f"{label}: tagged {match.group('tags')}, but the package is Python files only: py3-none-any")
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as error:
        return problems + [f"{label}: cannot be read as a zip archive ({error})"], None
    with archive:
        names = {n for n in archive.namelist() if not n.endswith("/")}
        dist_info = f"{NAME}-{version}.dist-info"
        problems += [f"{label}: lacks {name}" for name in WHEEL_REQUIRED + [f"{dist_info}/METADATA"] if name not in names]
        for license_file in ("LICENSE", "COPYRIGHT"):  # in the .dist-info folder, or in its licenses/ folder (setuptools 77)
            if f"{dist_info}/{license_file}" not in names and f"{dist_info}/licenses/{license_file}" not in names:
                problems.append(f"{label}: lacks {license_file} in {dist_info}/ or in {dist_info}/licenses/")
        others = sorted({n.split("/", 1)[0] for n in names} - {NAME, dist_info})
        if others:
            problems.append(f"{label}: holds {others}, which is not the package: it ships {NAME}/ and {dist_info}/ only")
        baked = None
        if VERSION_FILE in names:
            found_problems, baked = problems_of_baked(label, archive.read(VERSION_FILE).decode("utf-8"), version)
            problems += found_problems
        if f"{dist_info}/METADATA" in names:
            problems += problems_of_metadata(label, archive.read(f"{dist_info}/METADATA").decode("utf-8"), version)
    return problems, baked


def check_dist(dist: Path) -> List[str]:
    """All that is wrong with the distributions in DIST."""
    if not dist.is_dir():
        return [f"{dist} is not a folder"]
    files = sorted(p for p in dist.iterdir() if p.is_file())
    sdists = [p for p in files if p.name.endswith(".tar.gz")]
    wheels = [p for p in files if p.name.endswith(".whl")]
    problems = [f"{p.name}: neither an sdist nor a wheel" for p in files if p not in sdists + wheels]
    if len(sdists) != 1:
        problems.append(f"{dist} holds {len(sdists)} sdists, there has to be one")
    if len(wheels) != 1:
        problems.append(f"{dist} holds {len(wheels)} wheels, there has to be one")
    baked = []
    for check, paths in ((check_sdist, sdists), (check_wheel, wheels)):
        for path in paths:
            found, content = check(path)
            problems += found
            if content is not None:
                baked.append((path.name, content))
    if len(baked) == 2 and baked[0][1].get("full-revisionid") != baked[1][1].get("full-revisionid"):
        problems.append(f"{baked[0][0]} was built from {baked[0][1].get('full-revisionid')}, "
                        f"{baked[1][0]} from {baked[1][1].get('full-revisionid')}")
    return problems


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("dist", type=Path, help="the folder that python -m build wrote the distributions in")
    args = parser.parse_args(argv)
    problems = check_dist(args.dist)
    for problem in problems:
        print(f"::error::{problem}")
    if problems:
        return 1
    print(f"{', '.join(sorted(p.name for p in args.dist.iterdir()))}: complete, and built from one commit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
