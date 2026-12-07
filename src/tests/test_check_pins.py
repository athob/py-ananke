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
Tests of .github/scripts/check_pins.py, which checks that the siblings a build of py-ananke pins
are exactly on a tag, and on the index that the kind of the release needs. They need no network:
the repositories are made in a temporary directory, and the indexes are stand-ins.
"""
import importlib.util
import io
import os
import pathlib
import subprocess
import tarfile
import zipfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_pins", ROOT / ".github" / "scripts" / "check_pins.py")
check_pins = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_pins)

ENBID, GALAXIA, OTHER = "a" * 40, "b" * 40, "c" * 40  # commits that the siblings could be pinned at
ORIGIN = "https://github.com/athob/py-ananke"
ENBID_URL, GALAXIA_URL = "https://github.com/athob/py-EnBiD-ananke.git", "https://github.com/athob/py-Galaxia-ananke.git"


def git_env():
    """The environment that git runs in for a test: the identity of the tests, and none of the configuration of the user or of
    the system, which may sign the commits and the tags (and ask for a key and a password), run hooks, or use templates, and
    none of which a test is about. The settings of the signing are also given directly, as the configuration of the command."""
    return dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
                GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_COUNT="3",
                GIT_CONFIG_KEY_0="commit.gpgsign", GIT_CONFIG_VALUE_0="false",
                GIT_CONFIG_KEY_1="tag.gpgsign", GIT_CONFIG_VALUE_1="false",
                GIT_CONFIG_KEY_2="tag.forceSignAnnotated", GIT_CONFIG_VALUE_2="false")


def run(*args, cwd):
    return subprocess.run(args, cwd=cwd, env=git_env(), check=True, capture_output=True, text=True).stdout


def make_repo(path, enbid=ENBID, galaxia=GALAXIA):
    """A repository whose tree pins the two siblings at the given commits, as a real one does."""
    path.mkdir(parents=True)
    run("git", "init", "-q", "-b", "develop", ".", cwd=path)
    (path / ".gitmodules").write_text(
        '[submodule "py-EnBiD-ananke"]\n\tpath = py-EnBiD-ananke\n\turl = ../../athob/py-EnBiD-ananke.git\n'
        '[submodule "py-Galaxia-ananke"]\n\tpath = py-Galaxia-ananke\n\turl = ../../athob/py-Galaxia-ananke.git\n')
    run("git", "add", ".gitmodules", cwd=path)
    run("git", "update-index", "--add", "--cacheinfo", f"160000,{enbid},py-EnBiD-ananke", cwd=path)
    run("git", "update-index", "--add", "--cacheinfo", f"160000,{galaxia},py-Galaxia-ananke", cwd=path)
    run("git", "commit", "-q", "-m", "pins", cwd=path)
    return path


def requirement_lines(pins, style):
    lines = ["Requires-Dist: numpy>=1.22"]
    for name, version in pins.items():
        lines.append(f"Requires-Dist: {name.replace('-', '_')}=={version}" if style == "plain"
                     else f"Requires-Dist: {name} (=={version})")
    return "\n".join(lines)


def metadata(pins, style="plain"):
    return f"Metadata-Version: 2.1\nName: ananke\nVersion: 1.0.0\n{requirement_lines(pins, style)}\n"


PINS = {"enbid-ananke": "1.0.0", "galaxia-ananke": "1.0.0rc0"}


def make_dist(path, pins=PINS, wheel=True, sdist=True, style="plain", sdist_pins=None, version="1.0.0"):
    path.mkdir(parents=True, exist_ok=True)
    if wheel:
        with zipfile.ZipFile(path / f"ananke-{version}-py3-none-any.whl", "w") as archive:
            archive.writestr(f"ananke-{version}.dist-info/METADATA", metadata(pins, style))
    if sdist:
        data = metadata(sdist_pins or pins, style).encode()
        with tarfile.open(path / f"ananke-{version}.tar.gz", "w:gz") as archive:
            info = tarfile.TarInfo(f"ananke-{version}/PKG-INFO")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return path


def index(pypi=(), testpypi=(), yanked=()):
    """A stand-in for the indexes: which (sibling, version) are on which, and which are yanked."""
    def fetch(url):
        base, _, rest = url.partition("/pypi/")
        name, version, _ = rest.split("/")
        on = pypi if base == "https://pypi.org" else testpypi
        if (name, version) not in on:
            return None
        return {"urls": [{"yanked": (name, version) in yanked}]}
    return fetch


def tags_of(enbid=None, galaxia=None):
    by_url = {ENBID_URL: enbid if enbid is not None else {"v1.0.0": ENBID},
              GALAXIA_URL: galaxia if galaxia is not None else {"v1.0.0rc0": GALAXIA}}
    return lambda url, repo: by_url[url]


def run_check(tmp_path, kind, pins=PINS, enbid=None, galaxia=None, fetch=None, **dist_options):
    repo = make_repo(tmp_path / "repo")
    dist = make_dist(tmp_path / "dist", pins, **dist_options)
    fetch = fetch or index(pypi=[("enbid-ananke", "1.0.0")], testpypi=[("galaxia-ananke", "1.0.0rc0")])
    return check_pins.check(dist, kind, repo, fetch=fetch, get_tags=tags_of(enbid, galaxia), origin=ORIGIN)


# ---- what the build pins

@pytest.mark.parametrize("style", ["plain", "parens"])
def test_requirements_of_reads_both_spellings_and_ignores_other_packages(style):
    assert check_pins.requirements_of(metadata(PINS, style)) == PINS


def test_requirements_of_reads_names_however_they_are_written():
    text = "Requires-Dist: EnBiD.ananke==1.0.0\nRequires-Dist: galaxia_ananke ==1.0.0rc0 ; python_version >= '3.9'\n"
    assert check_pins.requirements_of(text) == PINS


def test_pins_of_distributions_reads_the_wheel_and_the_sdist(tmp_path):
    assert check_pins.pins_of_distributions(make_dist(tmp_path)) == PINS
    assert check_pins.pins_of_distributions(make_dist(tmp_path / "w", sdist=False)) == PINS
    assert check_pins.pins_of_distributions(make_dist(tmp_path / "s", wheel=False)) == PINS


def test_pins_of_distributions_refuses_files_that_disagree(tmp_path):
    dist = make_dist(tmp_path, sdist_pins={"enbid-ananke": "1.0.0", "galaxia-ananke": "0.8.0"})
    with pytest.raises(check_pins.PinsError):
        check_pins.pins_of_distributions(dist)


def test_pins_of_distributions_refuses_a_missing_requirement_and_an_empty_folder(tmp_path):
    with pytest.raises(check_pins.PinsError):
        check_pins.pins_of_distributions(make_dist(tmp_path / "a", pins={"enbid-ananke": "1.0.0"}))
    (tmp_path / "empty").mkdir()
    with pytest.raises(check_pins.PinsError):
        check_pins.pins_of_distributions(tmp_path / "empty")


# ---- what the repository pins

def test_pinned_commit_reads_the_gitlink_without_a_checkout(tmp_path):
    repo = make_repo(tmp_path / "repo")
    assert check_pins.pinned_commit(repo, "py-EnBiD-ananke") == ENBID
    assert check_pins.pinned_commit(repo, "py-Galaxia-ananke", "HEAD") == GALAXIA


def test_pinned_commit_refuses_what_is_not_a_submodule(tmp_path):
    repo = make_repo(tmp_path / "repo")
    with pytest.raises(check_pins.PinsError):
        check_pins.pinned_commit(repo, ".gitmodules")
    with pytest.raises(check_pins.PinsError):
        check_pins.pinned_commit(repo, "py-Nothing-ananke")


def test_submodule_url_is_resolved_against_the_repository(tmp_path):
    repo = make_repo(tmp_path / "repo")
    assert check_pins.submodule_url(repo, "py-Galaxia-ananke", ORIGIN) == GALAXIA_URL
    assert check_pins.submodule_url(repo, "py-EnBiD-ananke", ORIGIN + "/") == ENBID_URL


def test_origin_url_from_the_environment_and_from_an_ssh_remote(tmp_path):
    repo = make_repo(tmp_path / "repo")
    saved = {k: os.environ.pop(k, None) for k in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY")}
    try:
        run("git", "remote", "add", "origin", "git@github.com:athob/py-ananke.git", cwd=repo)
        assert check_pins.origin_url(repo) == ORIGIN
        os.environ["GITHUB_SERVER_URL"], os.environ["GITHUB_REPOSITORY"] = "https://example.org/", "me/py-ananke"
        assert check_pins.origin_url(repo) == "https://example.org/me/py-ananke"
    finally:
        for key, value in saved.items():
            os.environ.pop(key, None)
            if value is not None:
                os.environ[key] = value


def test_git_is_run_for_the_tests_without_the_configuration_of_the_user_that_signs_commits_and_tags(tmp_path, monkeypatch):
    # A user who signs everything, with a signer that records that it was asked and refuses: no test may ask for it
    home = tmp_path / "home"
    home.mkdir()
    asked = home / "asked"
    signer = home / "signer"
    signer.write_text(f'#!/bin/sh\necho asked >> "{asked}"\nexit 1\n')
    signer.chmod(0o755)
    (home / ".gitconfig").write_text("[commit]\n\tgpgsign = true\n"
                                     "[tag]\n\tgpgSign = true\n\tforceSignAnnotated = true\n"
                                     f"[gpg]\n\tprogram = {signer}\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.delenv("GIT_CONFIG_GLOBAL", raising=False)
    make_repo(tmp_path / "pinned")                                              # commits
    work = tmp_path / "sibling"
    work.mkdir()
    run("git", "init", "-q", "-b", "main", ".", cwd=work)
    (work / "a").write_text("1")
    run("git", "add", "a", cwd=work)
    run("git", "commit", "-q", "-m", "one", cwd=work)
    run("git", "tag", "-a", "v1", "-m", "annotated", cwd=work)                  # and tags
    assert not asked.exists()


def test_remote_tags_follows_an_annotated_tag_to_its_commit(tmp_path):
    work = tmp_path / "sibling"
    work.mkdir()
    run("git", "init", "-q", "-b", "main", ".", cwd=work)
    (work / "a").write_text("1")
    run("git", "add", "a", cwd=work)
    run("git", "commit", "-q", "-m", "one", cwd=work)
    first = run("git", "rev-parse", "HEAD", cwd=work).strip()
    run("git", "tag", "-a", "v1.0.0rc0", "-m", "rc", cwd=work)
    (work / "a").write_text("2")
    run("git", "commit", "-q", "-am", "two", cwd=work)
    second = run("git", "rev-parse", "HEAD", cwd=work).strip()
    run("git", "tag", "v1.0.0", cwd=work)
    tags = check_pins.remote_tags(str(work), tmp_path)
    assert tags == {"v1.0.0rc0": first, "v1.0.0": second}
    assert check_pins.tags_at(tags, first, "1.0.0rc0") == ["v1.0.0rc0"]
    assert check_pins.tags_at(tags, first, "1.0.0") == []  # the tag v1.0.0 is one commit past it


def test_tags_at_reads_versions_however_the_tag_spells_them():
    tags = {"v1.0.0-rc0": GALAXIA, "vfoo": GALAXIA, "v1.0.0": OTHER}
    assert check_pins.tags_at(tags, GALAXIA, "1.0.0rc0") == ["v1.0.0-rc0"]
    assert check_pins.tags_at(tags, GALAXIA, "1.0.0") == []
    assert check_pins.tags_named(tags, "1.0.0") == ["v1.0.0"]


@pytest.mark.parametrize("version, final", [
    ("1.0.0", True), ("1.0.0.post1", True), ("1", True),
    ("1.0.0rc0", False), ("1.0.0a1", False), ("1.0.0b2", False), ("1.0.0.dev1", False), ("1.0.0rc0.dev1", False),
])
def test_is_final(version, final):
    assert check_pins.is_final(version) is final


# ---- the indexes

def test_on_index_needs_a_file_that_is_not_yanked():
    base = "https://pypi.org"
    assert check_pins.on_index(base, "enbid-ananke", "1.0.0", index(pypi=[("enbid-ananke", "1.0.0")]))
    assert not check_pins.on_index(base, "enbid-ananke", "1.0.1", index(pypi=[("enbid-ananke", "1.0.0")]))
    assert not check_pins.on_index(base, "enbid-ananke", "1.0.0", index(pypi=[("enbid-ananke", "1.0.0")],
                                                                        yanked=[("enbid-ananke", "1.0.0")]))


# ---- the check, by kind of tag

def test_a_prerelease_passes_with_siblings_on_a_tag_and_on_testpypi_or_pypi(tmp_path):
    problems, _, rows = run_check(tmp_path, "prerelease")
    assert problems == []
    assert [r[0] for r in rows] == ["enbid-ananke", "galaxia-ananke"]
    assert rows[1][4] == "TestPyPI"


def test_a_release_with_final_siblings_on_pypi_passes(tmp_path):
    pins = {"enbid-ananke": "1.0.0", "galaxia-ananke": "1.0.0"}
    fetch = index(pypi=[("enbid-ananke", "1.0.0"), ("galaxia-ananke", "1.0.0")])
    problems, _, _ = run_check(tmp_path, "release", pins=pins, galaxia={"v1.0.0": GALAXIA}, fetch=fetch)
    assert problems == []


def test_a_release_cannot_require_a_prerelease_nor_one_that_is_only_on_testpypi(tmp_path):
    problems, _, _ = run_check(tmp_path, "release")
    assert len(problems) == 2
    assert any("not on PyPI" in p and "galaxia-ananke" in p for p in problems)
    assert any("not a final version" in p for p in problems)


def test_a_pin_past_its_tag_is_caught(tmp_path):
    problems, _, rows = run_check(tmp_path, "prerelease", galaxia={"v1.0.0rc0": OTHER})
    assert len(problems) == 1 and "past that tag" in problems[0] and "py-Galaxia-ananke" in problems[0]
    assert "not at the pinned commit" in rows[1][3]


def test_a_version_that_has_no_tag_is_caught(tmp_path):
    problems, _, _ = run_check(tmp_path, "prerelease", galaxia={"v0.8.0": GALAXIA})
    assert len(problems) == 1 and "no tag v1.0.0rc0" in problems[0]


def test_a_version_that_is_on_no_index_or_only_yanked_is_caught(tmp_path):
    problems, _, _ = run_check(tmp_path, "prerelease", fetch=index(pypi=[("enbid-ananke", "1.0.0")]))
    assert len(problems) == 1 and "galaxia-ananke 1.0.0rc0 is not on TestPyPI or PyPI" in problems[0]
    gone = index(pypi=[("enbid-ananke", "1.0.0")], testpypi=[("galaxia-ananke", "1.0.0rc0")],
                 yanked=[("galaxia-ananke", "1.0.0rc0")])
    assert len(run_check(tmp_path / "again", "prerelease", fetch=gone)[0]) == 1


def test_an_index_that_cannot_be_reached_is_an_error_and_not_a_no(tmp_path):
    def unreachable(url):
        raise check_pins.PinsError("cannot reach")
    with pytest.raises(check_pins.PinsError):
        run_check(tmp_path, "prerelease", fetch=unreachable)


# ---- the command: errors for a release and a pre-release, warnings for the rest

def command(tmp_path, kind, extra=()):
    repo = make_repo(tmp_path / "repo", galaxia=GALAXIA)
    dist = make_dist(tmp_path / "dist")
    saved = (check_pins.remote_tags, check_pins.fetch_json, os.environ.get("GITHUB_SERVER_URL"), os.environ.get("GITHUB_REPOSITORY"))
    check_pins.remote_tags = tags_of(galaxia={"v1.0.0rc0": OTHER})   # the pin of Galaxia is past its tag
    check_pins.fetch_json = index(pypi=[("enbid-ananke", "1.0.0")], testpypi=[("galaxia-ananke", "1.0.0rc0")])
    os.environ["GITHUB_SERVER_URL"], os.environ["GITHUB_REPOSITORY"] = "https://github.com", "athob/py-ananke"
    try:
        return check_pins.main(["check", "--dist", str(dist), "--kind", kind, "--repo", str(repo), *extra])
    finally:
        check_pins.remote_tags, check_pins.fetch_json = saved[0], saved[1]
        for key, value in zip(("GITHUB_SERVER_URL", "GITHUB_REPOSITORY"), saved[2:]):
            os.environ.pop(key, None)
            if value is not None:
                os.environ[key] = value


@pytest.mark.parametrize("kind, code", [("release", 1), ("prerelease", 1), ("dev", 0), ("", 0)])
def test_the_command_fails_for_a_release_and_only_warns_for_the_rest(kind, code, tmp_path):
    assert command(tmp_path, kind) == code


def test_the_command_writes_the_table_of_the_pins_to_the_summary(tmp_path):
    summary = tmp_path / "summary.md"
    command(tmp_path, "dev", ["--summary", str(summary)])
    text = summary.read_text(encoding="utf-8")
    assert "| enbid-ananke | aaaaaaa | 1.0.0 |" in text and "| galaxia-ananke | bbbbbbb | 1.0.0rc0 |" in text
