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
What the CD workflow checks about the two siblings that a build of py-ananke pins.

    check_pins.py check --dist DIST [--kind KIND] [--repo REPO] [--summary FILE]

A distribution of py-ananke requires one version of each of ``enbid_ananke`` and
``galaxia_ananke``: the version that versioneer reads in the submodule at the tagged commit,
without what follows a ``+``. Nothing complains when a submodule is not exactly on a tag: the
requirement then names the tag before it, which is older than the code that is pinned. So the
build is checked, from its own metadata, before anything is published:

* the tag ``v<version>`` of the sibling is exactly the commit that this repository pins;
* that version is on the index it has to be on, and not yanked;
* for a release, it is a final version (no ``a``, ``b``, ``rc`` or ``.dev``).

What is an error depends on the kind of the tag (see release_meta.py):

    release      exact tag, a final version, on PyPI              an error otherwise
    pre-release  exact tag, on TestPyPI or on PyPI                an error otherwise
    development  the same checks, reported as warnings only; so is a run by hand

Only the standard library is used, and ``packaging`` for the versions when it is there.
"""
import argparse
import email.parser
import json
import os
import re
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from packaging.version import InvalidVersion, Version
except ImportError:  # the check still works, on the versions as they are written
    Version = None  # type: ignore[assignment,misc]

# the name of each requirement, and the submodule that its version comes from
SIBLINGS = {"enbid-ananke": "py-EnBiD-ananke", "galaxia-ananke": "py-Galaxia-ananke"}
INDEXES = {"PyPI": "https://pypi.org", "TestPyPI": "https://test.pypi.org"}
REQUIREMENT_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*\(?\s*==\s*([^\s);,]+)")
FINAL_RE = re.compile(r"^[0-9]+(\.[0-9]+)*(\.post[0-9]+)?$")


class PinsError(Exception):
    pass


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def normalize(version: str) -> str:
    """The version as pip and the indexes write it (1.0.0-rc0 is 1.0.0rc0), when packaging is there."""
    version = version.strip()
    if Version is not None:
        try:
            return str(Version(version))
        except InvalidVersion:
            pass
    return version


def is_final(version: str) -> bool:
    if Version is not None:
        try:
            parsed = Version(version)
            return not (parsed.is_prerelease or parsed.is_devrelease)
        except InvalidVersion:
            pass
    return bool(FINAL_RE.match(version))


# ---- what the build pins ---------------------------------------------------------------------

def requirements_of(metadata: str) -> Dict[str, str]:
    """{name of a sibling: version it is pinned to} out of a METADATA or PKG-INFO text."""
    found: Dict[str, str] = {}
    for line in email.parser.Parser().parsestr(metadata).get_all("Requires-Dist") or []:
        match = REQUIREMENT_RE.match(line)
        if match and canonical(match.group(1)) in SIBLINGS:
            found[canonical(match.group(1))] = match.group(2)
    return found


def pins_of_distributions(dist: Path) -> Dict[str, str]:
    """The pins that the wheel and the sdist of DIST carry, which have to be the same."""
    per_file: Dict[str, Dict[str, str]] = {}
    for wheel in sorted(dist.glob("*.whl")):
        with zipfile.ZipFile(wheel) as archive:
            names = [n for n in archive.namelist() if n.endswith(".dist-info/METADATA")]
            if not names:
                raise PinsError(f"{wheel.name} has no METADATA")
            per_file[wheel.name] = requirements_of(archive.read(names[0]).decode("utf-8"))
    for sdist in sorted(dist.glob("*.tar.gz")):
        with tarfile.open(sdist) as archive:
            names = sorted((m.name for m in archive.getmembers() if m.name.endswith("/PKG-INFO")),
                           key=lambda n: n.count("/"))
            if not names:
                raise PinsError(f"{sdist.name} has no PKG-INFO")
            handle = archive.extractfile(names[0])
            assert handle is not None
            per_file[sdist.name] = requirements_of(handle.read().decode("utf-8"))
    if not per_file:
        raise PinsError(f"no wheel and no sdist in {dist}")
    first_name, first = next(iter(per_file.items()))
    for name, pins in per_file.items():
        if pins != first:
            raise PinsError(f"{name} pins {pins}, but {first_name} pins {first}")
    for sibling in SIBLINGS:
        if sibling not in first:
            raise PinsError(f"the build has no requirement '{sibling}==VERSION': nothing says which "
                            f"version of {sibling} it needs")
    return {sibling: first[sibling] for sibling in SIBLINGS}


# ---- what this repository pins ---------------------------------------------------------------

def git(*args: str, cwd: Path) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if done.returncode:
        raise PinsError(f"git {' '.join(args)} failed in {cwd}: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout


def pinned_commit(repo: Path, path: str, commit: str = "HEAD") -> str:
    """The commit of the submodule PATH that COMMIT pins, read from its tree (no checkout needed)."""
    out = git("ls-tree", commit, "--", path, cwd=repo).strip()
    match = re.match(r"^160000 commit ([0-9a-f]{40})\t", out)
    if not match:
        raise PinsError(f"{path} is not a submodule of {commit} (git ls-tree said: {out or 'nothing'})")
    return match.group(1)


def origin_url(repo: Path) -> str:
    """The URL of this repository, as https, for the relative URLs of .gitmodules."""
    server, name = os.environ.get("GITHUB_SERVER_URL"), os.environ.get("GITHUB_REPOSITORY")
    if server and name:
        return f"{server.rstrip('/')}/{name}"
    url = git("remote", "get-url", "origin", cwd=repo).strip()
    ssh = re.match(r"^git@([^:]+):(.+?)(\.git)?$", url)
    return f"https://{ssh.group(1)}/{ssh.group(2)}" if ssh else re.sub(r"\.git$", "", url)


def submodule_url(repo: Path, path: str, origin: Optional[str] = None) -> str:
    url = git("config", "-f", ".gitmodules", "--get", f"submodule.{path}.url", cwd=repo).strip()
    if url.startswith("."):  # relative to the URL of this repository
        url = urllib.parse.urljoin((origin or origin_url(repo)).rstrip("/") + "/", url)
    return url


def remote_tags(url: str, repo: Path) -> Dict[str, str]:
    """{tag: commit it points at} of the repository at URL, annotated tags followed to the commit."""
    tags: Dict[str, str] = {}
    peeled: Dict[str, str] = {}
    for line in git("ls-remote", "--tags", url, cwd=repo).splitlines():
        sha, _, ref = line.partition("\t")
        if not ref.startswith("refs/tags/"):
            continue
        name = ref[len("refs/tags/"):]
        if name.endswith("^{}"):
            peeled[name[:-3]] = sha
        else:
            tags[name] = sha
    tags.update(peeled)  # an annotated tag's own line is its tag object: the peeled one is the commit
    return tags


def tags_at(tags: Dict[str, str], commit: str, version: str) -> List[str]:
    """The tags that are called v<version> (whatever way the version is spelled) and are exactly COMMIT."""
    wanted = normalize(version)
    return sorted(t for t, sha in tags.items() if t.startswith("v") and normalize(t[1:]) == wanted and sha == commit)


def tags_named(tags: Dict[str, str], version: str) -> List[str]:
    wanted = normalize(version)
    return sorted(t for t in tags if t.startswith("v") and normalize(t[1:]) == wanted)


# ---- the indexes -----------------------------------------------------------------------------

def fetch_json(url: str, tries: int = 3) -> Optional[Any]:
    """The JSON at URL, None for a 404, an error when the index cannot be reached (it is not a 'no')."""
    last: Optional[BaseException] = None
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            last = exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
        time.sleep(2 * (attempt + 1))
    raise PinsError(f"cannot reach {url}: {last}. Nothing is known about the version, so nothing is published: "
                    "re-run the failed jobs.")


def on_index(base: str, sibling: str, version: str, fetch: Callable[[str], Optional[Any]]) -> bool:
    """Whether VERSION of SIBLING is on the index at BASE, with at least one file that is not yanked."""
    data = fetch(f"{base}/pypi/{sibling}/{version}/json")
    if data is None:
        return False
    return any(not f.get("yanked") for f in data.get("urls", []))


# ---- the check -------------------------------------------------------------------------------

def check(dist: Path, kind: str, repo: Path, commit: str = "HEAD",
          fetch: Optional[Callable[[str], Optional[Any]]] = None,
          get_tags: Optional[Callable[[str, Path], Dict[str, str]]] = None,
          origin: Optional[str] = None) -> Tuple[List[str], List[str], List[Tuple[str, ...]]]:
    """(problems, notes, rows of the summary table) for the pins of DIST, in the repository REPO."""
    fetch = fetch or fetch_json
    get_tags = get_tags or remote_tags
    pins = pins_of_distributions(dist)
    problems: List[str] = []
    rows: List[Tuple[str, ...]] = []
    for sibling, path in SIBLINGS.items():
        version = pins[sibling]
        commit_pinned = pinned_commit(repo, path, commit)
        tags = get_tags(submodule_url(repo, path, origin), repo)
        exact = tags_at(tags, commit_pinned, version)
        homonyms = tags_named(tags, version)
        if exact:
            where = f"v{normalize(version)} is the pinned commit"
        elif homonyms:
            where = f"{homonyms[0]} is at {tags[homonyms[0]][:7]}, not at the pinned commit"
            problems.append(
                f"{path} is pinned at {commit_pinned[:7]}, but the tag {homonyms[0]} that the requirement "
                f"'{sibling}=={version}' names is at {tags[homonyms[0]][:7]}: the pin is past that tag, so "
                f"the build requires an older version than the code it pins. Move the submodule to the "
                f"commit of {homonyms[0]}, or tag {path} at {commit_pinned[:7]} and release it first.")
        else:
            where = f"no tag v{normalize(version)} on the remote"
            problems.append(
                f"{path} is pinned at {commit_pinned[:7]}, and the requirement '{sibling}=={version}' names "
                f"a version that has no tag v{normalize(version)} in {submodule_url(repo, path, origin)}.")
        present = {name: on_index(base, sibling, version, fetch) for name, base in INDEXES.items()}
        needed = ["PyPI"] if kind == "release" else ["TestPyPI", "PyPI"]
        if not any(present[name] for name in needed):
            problems.append(
                f"{sibling} {version} is not on {' or '.join(needed)} (or every file of it is yanked): "
                f"pip could not install a py-ananke that requires it. Publish it there first.")
        if kind == "release" and not is_final(version):
            problems.append(
                f"A release of py-ananke cannot require {sibling}=={version}, which is not a final version. "
                f"Pin {path} at a release of {sibling}.")
        rows.append((sibling, commit_pinned[:7], version, where,
                     ", ".join(name for name in INDEXES if present[name]) or "none"))
    return problems, [], rows


def summary_table(rows: List[Tuple[str, ...]]) -> str:
    lines = ["### The siblings that this build pins", "",
             "| Requirement | Pinned commit | Version | Tag | On |", "|---|---|---|---|---|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def cmd_check(args: argparse.Namespace) -> int:
    enforce = args.kind in ("release", "prerelease")
    problems, notes, rows = check(args.dist, args.kind, args.repo, args.commit)
    for row in rows:
        print(f"{row[0]}=={row[2]}: pinned commit {row[1]}, {row[3]}, on: {row[4]}")
    if args.summary:
        with open(args.summary, "a", encoding="utf-8") as handle:
            handle.write(summary_table(rows))
    level = "error" if enforce else "warning"
    for problem in problems + notes:
        print(f"::{level}::{problem}")
    if problems and not enforce:
        print(f"::notice::These are warnings, not errors: a {args.kind or 'manual'} run publishes no release.")
    return 1 if problems and enforce else 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check")
    p.add_argument("--dist", type=Path, required=True)
    p.add_argument("--kind", default="", choices=["release", "prerelease", "dev", ""],
                   help="the kind of the tag, as release_meta.py classifies it; empty for a run by hand")
    p.add_argument("--repo", type=Path, default=Path("."))
    p.add_argument("--commit", default="HEAD", help="the commit whose submodule pins are checked")
    p.add_argument("--summary", help="a file that the table of the pins is appended to")
    args = parser.parse_args(argv)
    try:
        return {"check": cmd_check}[args.command](args)
    except PinsError as exc:
        print(f"::error::{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
