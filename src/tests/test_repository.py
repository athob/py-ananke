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
Tests of the repository itself rather than of the code: the project files are there, the
workflows keep the habits they were given, and what has to agree with something else does.
Standard library only, and nothing here needs the siblings or their backends.
"""
import configparser
import pathlib
import re
import warnings

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


# -- the project files and the workflows -------------------------------------------------

@pytest.mark.parametrize("path", [
    "README.md", "LICENSE", "COPYRIGHT", "CHANGELOG.md", "RELEASING.md", "CODE_OF_CONDUCT.md",
    "SECURITY.md", "CITATION.cff", ".zenodo.json", ".editorconfig", ".gitattributes", ".gitmodules",
    ".pre-commit-config.yaml", ".markdownlint.yaml", ".readthedocs.yaml",
    ".github/dependabot.yml", ".github/PULL_REQUEST_TEMPLATE.md",
    ".github/ISSUE_TEMPLATE/bug_report.yml", ".github/ISSUE_TEMPLATE/feature_request.yml",
    ".github/ISSUE_TEMPLATE/config.yml",
])
def test_project_file_exists(path):
    assert (ROOT / path).is_file(), f"{path} is missing"

def test_gitattributes_keeps_versioneer_export_subst():
    # versioneer needs this to find the version in a `git archive`
    assert "src/ananke/_version.py export-subst" in read(".gitattributes")

def test_there_are_workflows():
    assert {p.name for p in WORKFLOWS} >= {"ci.yml", "cd.yml"}

@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_actions_are_pinned_to_a_commit(workflow):
    unpinned = []
    for line in workflow.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\s*(?:-\s+)?uses:\s+(?P<action>[^@\s]+)@(?P<ref>\S+)(?P<rest>.*)$", line)
        if match and not match.group("action").startswith("./"):
            if not re.fullmatch(r"[0-9a-f]{40}", match.group("ref")) or "#" not in match.group("rest"):
                unpinned.append(line.strip())
    assert not unpinned, f"{workflow.name}: pin to a commit SHA, with the version in a comment: {unpinned}"

@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_workflows_set_their_permissions(workflow):
    text = workflow.read_text(encoding="utf-8")
    assert re.search(r"^permissions:", text, flags=re.MULTILINE), \
        f"{workflow.name} has no top-level `permissions:`: the token would get the repository default"

def test_promote_waits_for_every_other_job_of_ci():
    # a job added to ci.yml and forgotten in promote's needs would not hold stable back
    ci = read(".github/workflows/ci.yml")
    jobs = re.findall(r"^  ([a-z][\w-]*):\s*$", ci.split("\njobs:\n", 1)[1], flags=re.MULTILINE)
    needs = re.search(r"^  promote:.*?^    needs:\s*\[([^\]]*)\]", ci, flags=re.MULTILINE | re.DOTALL).group(1)
    assert set(jobs) - {"promote"} == {name.strip() for name in needs.split(",")}

def test_cd_publishes_only_on_a_push():
    # the workflow can also be run by hand, to try a build out: that must never publish anything
    cd = read(".github/workflows/cd.yml")
    jobs = dict(re.findall(r"^  ([a-z][\w-]*):\s*\n(.*?)(?=^  [a-z][\w-]*:\s*\n|\Z)",
                           cd.split("\njobs:\n", 1)[1], flags=re.MULTILINE | re.DOTALL))
    for name in ("publish-to-testpypi", "publish-to-pypi", "github-release"):
        condition = re.search(r"^    if:(.*)$", jobs[name], flags=re.MULTILINE)
        assert condition and "github.event_name == 'push'" in condition.group(1), \
            f"{name} has to run only on a push: a run by hand must not publish"

def test_no_job_of_ci_is_allowed_to_fail():
    # a job that may fail is red without holding stable back: if one is ever meant to, say so here
    assert "continue-on-error" not in read(".github/workflows/ci.yml")

def test_cd_waits_for_a_workflow_that_exists():
    match = re.search(r'WORKFLOW_FILE="([^"]+)"', read(".github/workflows/cd.yml"))
    assert match, "the CD workflow no longer says which workflow it waits for"
    assert (ROOT / ".github" / "workflows" / match.group(1)).is_file()


# -- the git submodules, and what CI and CD do with them ---------------------------------

FORK_GUARD = "github.event_name != 'pull_request' || github.event.pull_request.head.repo.full_name != github.repository"


def jobs_of(workflow):
    """The jobs of a workflow, by name, as their text."""
    text = read(f".github/workflows/{workflow}")
    return dict(re.findall(r"^  ([a-z][\w-]*):\s*\n(.*?)(?=^  [a-z][\w-]*:\s*\n|\Z)",
                           text.split("\njobs:\n", 1)[1], flags=re.MULTILINE | re.DOTALL))

def needs_of(job):
    """The jobs a job needs, written as `needs: job` or as a list."""
    return re.findall(r"^    - (\S+)\s*$", job, flags=re.MULTILINE) + re.findall(r"^    needs:\s*(\w[\w-]*)\s*$", job, flags=re.MULTILINE)

def siblings():
    """The names of the two siblings, as the installer has them."""
    constants = read("src/_constants.py")
    return [re.search(rf"^{key}\s*=\s*['\"]([^'\"]+)['\"]", constants, flags=re.MULTILINE).group(1)
            for key in ("PYENBID", "PYGALAXIA")]


def test_the_submodules_are_declared_the_way_the_installer_reads_them():
    # When the sources are not a git repository (an sdist), the installer reads .gitmodules itself: it
    # joins each url, which has to be relative to the one of this repository, to the url of this repository.
    parser = configparser.ConfigParser()
    parser.read(ROOT / ".gitmodules", encoding="utf-8")
    names = siblings()
    assert parser.sections() == [f'submodule "{name}"' for name in names], parser.sections()
    for name in names:
        section = parser[f'submodule "{name}"']
        assert section["path"] == name
        assert re.fullmatch(rf"\.\./\.\./[\w.\-]+/{re.escape(name)}\.git", section["url"]), \
            f"the url of {name} has to stay relative, like ../../owner/{name}.git: {section['url']}"

def test_the_manifest_ships_the_declaration_of_the_submodules_and_not_the_submodules():
    manifest = read("MANIFEST.in").splitlines()
    assert "include .gitmodules" in manifest, "an sdist needs .gitmodules: the installer reads the urls of the siblings in it"
    for name in siblings():
        assert not [line for line in manifest if name in line and not line.startswith("prune")], \
            f"{name} is fetched when the package is installed: it is not part of the sdist"

def test_only_the_jobs_of_ci_that_install_the_package_fetch_the_submodules():
    # the commits the repository pins weigh a lot (the C++ backend that py-Galaxia-ananke holds is large):
    # only a job that installs the package pays for them
    for name, job in jobs_of("ci.yml").items():
        installs = re.search(r"^\s*pip install \.\s*$", job, flags=re.MULTILINE) is not None
        fetches = re.search(r"^\s*submodules:\s*recursive\s*$", job, flags=re.MULTILINE) is not None
        assert fetches == installs, (f"the {name} job of ci.yml " + (
            "installs the package without fetching the submodules" if installs else "fetches the submodules without building them"))

def test_every_job_of_ci_but_promote_skips_the_pull_requests_of_this_repository():
    # a pull request from a branch of this repository is already covered by the push to that branch
    for name, job in jobs_of("ci.yml").items():
        if name != "promote":
            assert f"    if: {FORK_GUARD}\n" in job, f"the {name} job of ci.yml runs twice for a pull request of this repository"

def test_cd_can_be_run_by_hand_and_does_not_classify_a_tag_then():
    assert re.search(r"^  workflow_dispatch:", read(".github/workflows/cd.yml"), flags=re.MULTILINE)
    assert "if: github.event_name == 'push'" in jobs_of("cd.yml")["meta"], "a run by hand is on a branch: there is no tag to classify"

def test_the_build_of_cd_gets_the_whole_history():
    # versioneer reads the git tags to name the version, and the build pins the siblings by the versions it reads in them
    assert re.search(r"^\s*fetch-depth:\s*0\s*$", jobs_of("cd.yml")["build"], flags=re.MULTILINE)

def test_cd_builds_the_sdist_and_the_wheel_on_the_runner():
    # the package is Python files only: the build is `python -m build`, with no container (RELEASING.md says what is published)
    build = jobs_of("cd.yml")["build"]
    assert "python3 -m build" in build
    for leftover in ("docker", "manylinux", "auditwheel", "yum "):
        assert leftover not in build, f"the build of cd.yml has {leftover!r}, which a pure Python build does not need"
    assert build.index("actions/setup-python") < build.index("python3 -m build"), "Python has to be set up before the build"

def test_pypi_is_for_releases_and_the_github_release_comes_after_it():
    jobs = jobs_of("cd.yml")
    for name in ("publish-to-pypi", "github-release"):
        assert "needs.meta.outputs.kind == 'release'" in jobs[name], f"{name} is not reserved for releases"
    assert "publish-to-pypi" in needs_of(jobs["github-release"]), "the GitHub release has to wait for the upload to PyPI"
    wait = re.search(r"- name: Wait for CI workflow to succeed\n\s*if:(.*)", jobs["build"])
    assert wait and "needs.meta.outputs.kind == 'prerelease'" in wait.group(1), "only a pre-release waits for CI"

def test_a_job_of_cd_that_reads_the_kind_of_the_tag_needs_the_job_that_works_it_out():
    for name, job in jobs_of("cd.yml").items():
        if "needs.meta." in job:
            assert "meta" in needs_of(job), f"{name} reads needs.meta without needing it"

def test_publishing_waits_for_the_pins_check():
    # a release or a pre-release is only published once the siblings that the build pins have been checked (check_pins.py)
    jobs = jobs_of("cd.yml")
    for name in ("publish-to-testpypi", "publish-to-pypi"):
        assert "pins" in needs_of(jobs[name]), f"{name} does not wait for the pins job"
    assert {"meta", "build"} <= set(needs_of(jobs["pins"])), "the pins job needs the kind of the tag and what the build made"
    assert "check_pins.py check" in jobs["pins"]

# -- the supported Pythons ---------------------------------------------------------------

def supported_pythons():
    """The first and the last minor version of Python 3 that python_requires in setup.py allows."""
    bounds = re.search(r"python_requires\s*=\s*['\"]>=3\.(\d+),\s*<3\.(\d+)", read("setup.py"))
    return int(bounds.group(1)), int(bounds.group(2)) - 1

def test_the_classifiers_list_every_supported_python():
    # the Pythons the package declares, the ones CI tests, and the ones PyPI is told about agree
    metadata = read("src/ananke/__metadata__.py")
    classified = set(re.findall(r'"Programming Language :: Python :: (3\.\d+)"', metadata))
    first, last = supported_pythons()
    supported = {f"3.{minor}" for minor in range(first, last + 1)}
    ci = read(".github/workflows/ci.yml")
    tested = set(re.findall(r'"(3\.\d+)"', re.search(r"python-version:\s*\[([^\]]*)\]", ci).group(1)))
    assert classified == supported == tested, (sorted(classified), sorted(supported), sorted(tested))
    assert '"Programming Language :: Python :: 3 :: Only"' in metadata

def test_the_readme_states_the_supported_python_range():
    # the range in setup.py is the one the README gives in its introduction
    first, last = supported_pythons()
    assert f"compatible with Python versions 3.{first} to 3.{last}" in read("README.md")

def test_ruff_checks_for_the_oldest_python_supported():
    # syntax of a newer Python would be accepted by ruff, and fail for the users of the oldest one
    first, _ = supported_pythons()
    assert re.search(r'^target-version\s*=\s*"py3%d"\s*$' % first, read("pyproject.toml"), flags=re.MULTILINE)

def test_cd_builds_with_a_supported_python():
    first, last = supported_pythons()
    python = int(re.search(r'python-version:\s*"3\.(\d+)"', read(".github/workflows/cd.yml")).group(1))
    assert first <= python <= last


# -- the sources -------------------------------------------------------------------------

def test_python_sources_compile_without_warnings():
    # An invalid escape sequence ("\s" in a plain string) is only a warning today: a DeprecationWarning, then
    # a SyntaxWarning, and the one a future Python turns into an error. What versioneer generates is exempt.
    exempt = {"versioneer.py", "_version.py"}
    sources = (list((ROOT / "src").rglob("*.py")) + list((ROOT / ".github").rglob("*.py"))
               + [ROOT / "setup.py", ROOT / "docs" / "source" / "conf.py"])
    problems = []
    for path in sources:
        if path.is_symlink() or path.name in exempt or not path.is_file():
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            try:
                compile(path.read_text(encoding="utf-8"), str(path), "exec")
            except Exception as error:
                problems.append(f"{path.relative_to(ROOT)}: {error}")
    assert not problems, problems


# -- the changelog -----------------------------------------------------------------------

def test_changelog_format():
    text = read("CHANGELOG.md")
    headings = re.findall(r"^## \[([^\]]+)\](.*)$", text, flags=re.MULTILINE)
    names = [name for name, _ in headings]
    assert names and names[0] == "Unreleased", "the first section has to be [Unreleased]"
    for name, rest in headings[1:]:
        assert re.fullmatch(r" - \d{4}-\d{2}-\d{2}", rest), f"[{name}] needs '## [{name}] - YYYY-MM-DD'"
    links = set(re.findall(r"^\[([^\]]+)\]:\s", text, flags=re.MULTILINE))
    assert set(names) <= links, f"no link at the bottom for: {sorted(set(names) - links)}"

def test_changelog_links_compare_consecutive_versions():
    # at a release `[Unreleased]` becomes the new version and the links move with it: this is the step to get wrong
    text = read("CHANGELOG.md")
    versions = re.findall(r"^## \[(\d[^\]]*)\]", text, flags=re.MULTILINE)
    links = dict(re.findall(r"^\[([^\]]+)\]:\s*(\S+)\s*$", text, flags=re.MULTILINE))
    base = "https://github.com/athob/py-ananke/compare/"
    assert versions, "the changelog has no released version"
    assert links["Unreleased"] == f"{base}v{versions[0]}...develop"
    for newer, older in zip(versions, versions[1:]):
        assert links[newer] == f"{base}v{older}...v{newer}", f"[{newer}] has to compare v{older} with v{newer}"
    # the oldest version compares with the pre-release its development started from
    assert re.fullmatch(re.escape(base) + r"v[\w.\-]+\.\.\.v" + re.escape(versions[-1]), links[versions[-1]])

def test_changelog_tells_what_came_before_0_2_0():
    # the package did not start with 0.2.0, and the changelog must not read as if it did
    text = read("CHANGELOG.md")
    assert re.search(r"^## Before 0\.2\.0$", text, flags=re.MULTILINE)
    for tag in ("v0.0.0-alpha", "v0.1.0-beta", "v0.2.0b3"):
        assert tag in text
