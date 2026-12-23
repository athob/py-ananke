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
import ast
import configparser
import inspect
import json
import pathlib
import re
import warnings
import xml.etree.ElementTree

import pytest

from .utils import allowed_pythons, experimental_pythons, supported_pythons

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


# -- the project files and the workflows -------------------------------------------------

@pytest.mark.parametrize("path", [
    "README.md", "LICENSE", "COPYRIGHT", "CHANGELOG.md", "CONTRIBUTING.md", "RELEASING.md", "CODE_OF_CONDUCT.md",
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

def test_no_job_of_ci_is_allowed_to_fail_but_the_install_of_an_experimental_python():
    # a job that may fail is red without holding stable back: if one is ever meant to, say so here. The only one is the job
    # that installs and tests the package, for the Pythons that the matrix marks as experimental (allowed, not supported yet)
    allowed_to_fail = re.findall(r"continue-on-error:.*", read(".github/workflows/ci.yml"))
    assert allowed_to_fail == (["continue-on-error: ${{ matrix.experimental || false }}"] if experimental_pythons() else [])
    assert not experimental_pythons() or "continue-on-error" in jobs_of("ci.yml")["install"]

def test_the_steps_that_only_python_3_15_needs_say_when_to_remove_them_and_are_for_an_experimental_python():
    # h5py (no wheel for cp315 yet) is built from source and dill (which reads what 3.15 removed) comes from its master: both are
    # for as long as no release has it, and the steps say so, so that they are not left in the day it has
    install = jobs_of("ci.yml")["install"]
    steps = install.split("\n    - name: ")[1:]
    needed = [step for step in steps if "if: matrix.python-version == '3.15'" in step]
    assert [step.splitlines()[0] for step in needed] == ["Install the HDF5 library, for h5py to build from source",
                                                         "Use the dill that handles Python 3.15, for the tests"]
    for step in needed:
        assert re.search(r"remove this step\s*(#\s*)?when a release has", step), step.splitlines()[0]
    assert 15 in experimental_pythons(), "the steps are for a Python that is not supported: they go with the releases that they stand for"
    # what is taken from a repository that has no release for it is taken at a commit, not at what its master is the day of the run
    dill = needed[1]
    assert re.search(r"^\s+DILL_COMMIT: [0-9a-f]{40}$", dill, flags=re.MULTILINE)
    assert '"$DILL_COMMIT"' in dill and "git clone" not in dill
    assert steps.index(needed[0]) < steps.index(next(s for s in steps if s.startswith("Install package")))

def test_the_readme_says_that_an_experimental_python_is_not_supported_yet_and_how_to_install_on_it():
    # the paragraph, the experimental Python and the two steps of CI go together: the day a release has what is missing, all go.
    # What the Python waits for is in the issue of this repository that the paragraph links, and that the steps of CI link too
    readme = " ".join(read("README.md").split())
    for minor in experimental_pythons():
        assert f"Python 3.{minor} is allowed but not supported yet" in readme, minor
    assert ("is allowed but not supported yet" in readme) == bool(experimental_pythons())
    if 15 in experimental_pythons():
        for needed in ("`pip` builds `h5py` from source", "`libhdf5-dev`", "a C compiler", "`dill` has to come from its git master",
                       "`code.co_lnotab`", "`pip install git+https://github.com/uqfoundation/dill.git`"):
            assert needed in readme, needed
        issue = re.search(r"\[issue \d+\]\((https://github\.com/athob/py-ananke/issues/\d+)\)", readme)
        assert issue, "the README does not link the issue that follows what Python 3.15 waits for"
        install = jobs_of("ci.yml")["install"]
        for step in (step for step in install.split("\n    - name: ")[1:] if "if: matrix.python-version == '3.15'" in step):
            assert issue.group(1) in step, step.splitlines()[0]
        assert issue.group(1) in prose("CONTRIBUTING.md")

def test_contributing_says_which_pythons_are_experimental():
    contributing = prose("CONTRIBUTING.md")
    for minor in experimental_pythons():
        assert f"the same on Python 3.{minor}, which is allowed and not supported yet" in contributing, minor
        assert f"currently 3.{minor})" in contributing
    assert "(currently 3.%d up to 3.%d)" % supported_pythons() in contributing

def test_ci_type_checks_the_tools_that_build_py_ananke_with_the_settings_made_for_them():
    ci = read(".github/workflows/ci.yml")
    assert "mypy --config-file .github/mypy-build.ini src/_build_utils.py" in ci
    settings = read(".github/mypy-build.ini")
    assert "[mypy]" in settings and "disallow_untyped_defs = True" in settings
    # what the checker reads the hints of: packaging has its own, setuptools has none and the stubs are used
    types = {line.strip() for line in read(".github/requirements/requirements-types.in").splitlines()}
    assert {"packaging", "types-setuptools"} <= types
    # and setuptools is not to be left unchecked: nothing in the settings may say its imports can be missing
    assert "[mypy-setuptools" not in settings

def test_the_marker_of_the_type_hints_is_there_and_says_nothing_is_partial():
    # PEP 561: an empty py.typed says the package is typed all through; "partial" in it would say it is not
    marker = ROOT / "src" / "ananke" / "py.typed"
    assert marker.is_file() and marker.read_bytes() == b""

def test_the_package_data_starts_with_the_marker_of_the_type_hints(monkeypatch):
    from .. import _build_utils as build
    monkeypatch.chdir(ROOT)
    data = build.make_package_data()
    assert list(data) == [build.NAME]
    assert data[build.NAME][0] == "py.typed"                            # PEP 561: the marker of the type hints
    assert {"__license__/LICENSE", "__license__/__init__.py"} <= set(data[build.NAME])

def test_setuptools_ships_the_marker_of_the_type_hints_with_the_package(monkeypatch):
    # what the wheel and the sdist hold of the package is what setuptools collects of it with its package data (alone: with
    # include_package_data, setuptools would also run egg_info, which writes in the tree)
    from setuptools import Distribution
    from setuptools.command.build_py import build_py
    from .. import _build_utils as build
    monkeypatch.chdir(ROOT)
    distribution = Distribution({"name": build.NAME, "packages": [build.NAME], "package_dir": {"": build.SRC_DIR},
                                 "package_data": build.make_package_data()})
    command = build_py(distribution)
    command.finalize_options()
    command.analyze_manifest()
    package_dir = ROOT / build.SRC_DIR / build.NAME
    shipped = command.find_data_files(build.NAME, str(package_dir))
    assert {"py.typed", "__license__/LICENSE"} <= {pathlib.Path(path).relative_to(package_dir).as_posix() for path in shipped}

def test_the_classifiers_say_the_package_is_typed_if_and_only_if_it_ships_the_marker():
    # PyPI shows "Typing :: Typed" to those who look for typed packages: it has to be true
    typed = '"Typing :: Typed"' in read("src/ananke/__metadata__.py")
    assert typed == (ROOT / "src" / "ananke" / "py.typed").is_file()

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

def test_the_classifiers_list_every_supported_python():
    # the Pythons that the package supports are the ones PyPI is told about, and CI tests them and the experimental ones, which are all allowed
    metadata = read("src/ananke/__metadata__.py")
    classified = set(re.findall(r'"Programming Language :: Python :: (3\.\d+)"', metadata))
    first, last = supported_pythons()
    supported = {f"3.{minor}" for minor in range(first, last + 1)}
    allowed = {f"3.{minor}" for minor in range(first, allowed_pythons()[1] + 1)}
    ci = read(".github/workflows/ci.yml")
    tested = set(re.findall(r'"(3\.\d+)"', re.search(r"python-version:\s*\[([^\]]*)\]", ci).group(1)))
    assert classified == supported, (sorted(classified), sorted(supported))
    assert tested == allowed, (sorted(tested), sorted(allowed))
    assert '"Programming Language :: Python :: 3 :: Only"' in metadata

def test_the_experimental_pythons_are_the_newest_ones_that_python_requires_allows():
    # an experimental Python is one that setup.py lets pip install on and that is not supported: it cannot sit below a supported one
    first, last = allowed_pythons()
    experimental = experimental_pythons()
    assert experimental == list(range(last - len(experimental) + 1, last + 1)), (experimental, last)

def test_the_readme_states_the_supported_python_range():
    # the range in setup.py is the one the README gives in its requirements
    first, last = supported_pythons()
    assert f"Python 3.{first} to 3.{last}, on a Unix system" in read("README.md")

def test_ruff_checks_for_the_oldest_python_supported():
    # syntax of a newer Python would be accepted by ruff, and fail for the users of the oldest one
    first, _ = supported_pythons()
    assert re.search(r'^target-version\s*=\s*"py3%d"\s*$' % first, read("pyproject.toml"), flags=re.MULTILINE)

def test_annotations_do_not_need_a_newer_python_than_the_oldest_one_supported():
    # An annotation is evaluated when its function is defined: `list[int]` is a TypeError before Python 3.9, and
    # `int | None` one before 3.10, unless the module has `from __future__ import annotations`. mypy cannot say so, as
    # it no longer checks against Python 3.9 (it dropped it in 2.0): this does, from the oldest Python in setup.py.
    oldest, _ = supported_pythons()
    generics = {"list", "dict", "set", "tuple", "frozenset", "type"} if oldest < 9 else set()
    unions = oldest < 10

    def annotations(tree):
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                arguments = node.args
                for argument in (arguments.posonlyargs + arguments.args + arguments.kwonlyargs
                                 + [a for a in (arguments.vararg, arguments.kwarg) if a]):
                    if argument.annotation is not None:
                        yield argument.annotation
                if node.returns is not None:
                    yield node.returns
            elif isinstance(node, ast.AnnAssign):
                yield node.annotation

    problems = []
    for path in sorted((ROOT / "src").rglob("*.py")):
        if path.is_symlink() or path.name in {"versioneer.py", "_version.py"} or not path.is_file():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and any(a.name == "annotations" for a in n.names)
               for n in tree.body):
            continue
        for annotation in annotations(tree):
            for node in ast.walk(annotation):
                if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id in generics) or \
                        (unions and isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr)):
                    problems.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert not problems, f"use typing.List, typing.Optional... (Python 3.{oldest} is supported): {problems}"

def test_every_function_of_the_package_and_of_the_tools_that_build_it_is_annotated():
    # every parameter (self and cls apart) and the return of every function and method, the nested ones too:
    # mypy is told to refuse the others of the package (disallow_untyped_defs in pyproject.toml), and this holds without it
    def not_annotated(function):
        arguments = function.args
        positional = arguments.posonlyargs + arguments.args
        if positional and positional[0].arg in ("self", "cls"):
            positional = positional[1:]
        parameters = positional + arguments.kwonlyargs + [a for a in (arguments.vararg, arguments.kwarg) if a]
        return [a.arg for a in parameters if a.annotation is None] + (["return"] if function.returns is None else [])

    gaps = []
    sources = [p for p in sorted((ROOT / "src" / "ananke").rglob("*.py")) if not p.is_symlink() and p.name != "_version.py"]
    for path in sources + [ROOT / "src" / "_build_utils.py"]:     # the package, and the tools that build it
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not_annotated(node):
                gaps.append(f"{path.relative_to(ROOT)}:{node.lineno} {node.name}: {not_annotated(node)}")
    assert not gaps, gaps


def documentable_nodes():
    """
    The functions and classes at the top of the modules of the package, the tools that build it included, and the methods of
    those classes. What is inside a function is not (a helper next to the code that uses it), and neither are the setters of a
    property, which the property documents.
    """
    sources = [p for p in sorted((ROOT / "src" / "ananke").rglob("*.py")) if not p.is_symlink() and p.name != "_version.py"]
    sources.append(ROOT / "src" / "_build_utils.py")
    functions = (ast.FunctionDef, ast.AsyncFunctionDef)
    for path in sources:
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, functions + (ast.ClassDef,)):
                yield path, node
                for member in node.body if isinstance(node, ast.ClassDef) else []:
                    is_setter = isinstance(member, functions) and any(
                        isinstance(d, ast.Attribute) and d.attr in ("setter", "deleter") for d in member.decorator_list)
                    if isinstance(member, functions) and not is_setter:
                        yield path, member


def test_everything_of_the_package_that_can_be_documented_has_a_docstring():
    gaps = [f"{path.relative_to(ROOT)}:{node.lineno} {node.name}" for path, node in documentable_nodes()
            if not ast.get_docstring(node)]
    assert not gaps, f"no docstring (an empty one is none): {gaps}"


def test_the_parameters_and_the_result_of_every_function_are_documented():
    # numpy style: a Parameters section naming each parameter ('a, b : type' names two), a Returns (or Yields) section for
    # what is returned. **kwargs may be documented by naming the keywords it takes. A property is documented by its
    # description, and so are a cached_property and a classproperty, which this package has as well.
    property_like = ("property", "cached_property", "classproperty")

    def sections(docstring):
        parts = re.split(r"^(\w[\w ]*)\n-{3,}\n", inspect.cleandoc(docstring), flags=re.MULTILINE)
        return dict(zip(parts[1::2], parts[2::2]))

    problems = []
    for path, node in documentable_nodes():
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not ast.get_docstring(node):
            continue
        if any((isinstance(d, ast.Name) and d.id in property_like)
               or (isinstance(d, ast.Attribute) and d.attr in ("getter",) + property_like) for d in node.decorator_list):
            continue
        where = f"{path.relative_to(ROOT)}:{node.lineno} {node.name}"
        found = sections(ast.get_docstring(node, clean=False))
        arguments = node.args
        explicit = [a.arg for a in arguments.posonlyargs + arguments.args + arguments.kwonlyargs]
        if explicit and explicit[0] in ("self", "cls") and (arguments.posonlyargs + arguments.args)[:1]:
            explicit = explicit[1:]
        if explicit or arguments.vararg or arguments.kwarg:
            if "Parameters" not in found:
                problems.append(f"{where}: no Parameters section")
            else:
                documented = []
                for line in found["Parameters"].splitlines():
                    if line.strip() and not line[0].isspace():
                        documented += [name.strip().replace("\\", "") for name in line.split(" : ")[0].split(",")]
                problems += [f"{where}: {name} is not documented" for name in explicit if name not in documented]
                keywords = [name for name in documented if name not in explicit and not name.startswith("*")]
                if arguments.vararg and "*" + arguments.vararg.arg not in documented:
                    problems.append(f"{where}: *{arguments.vararg.arg} is not documented")
                if arguments.kwarg and "**" + arguments.kwarg.arg not in documented and not keywords:
                    problems.append(f"{where}: **{arguments.kwarg.arg} is not documented")
        returns = node.returns
        returns_something = returns is not None and not (isinstance(returns, ast.Constant) and returns.value is None)
        if returns_something and not ({"Returns", "Yields"} & set(found)):
            problems.append(f"{where}: no Returns section")
    assert not problems, problems


def figures_of_the_docstrings():
    """
    The figures that the docstrings of the package draw, as they are written in the source: for each ``.. figure::`` directive,
    where it is, the section of the docstring that it is in, its path, its options and its caption.
    """
    found = []
    for path, node in documentable_nodes():
        docstring = ast.get_docstring(node, clean=False)
        lines = inspect.cleandoc(docstring).splitlines() if docstring else []
        section = None
        for number, line in enumerate(lines):
            if line.strip() and not line[0].isspace() and number + 1 < len(lines) and re.fullmatch(r"-{3,}", lines[number + 1]):
                section = line
            directive = re.fullmatch(r"( *)\.\. figure:: (\S+)", line)    # (indented where it is in the entry of a parameter)
            if not directive:
                continue
            indent = directive.group(1) + "   "
            options, end = {}, number + 1
            while end < len(lines) and re.match(rf"{indent}:(\w+): ?(.*)", lines[end]):
                key, value = re.match(rf"{indent}:(\w+): ?(.*)", lines[end]).groups()
                options[key] = value
                end += 1
            caption = []
            if end < len(lines) and not lines[end].strip():
                end += 1
                while end < len(lines) and lines[end].startswith(indent) and lines[end].strip():
                    caption.append(lines[end].strip())
                    end += 1
            found.append((f"{path.relative_to(ROOT)}:{node.lineno} {node.name}", section, directive.group(2), options,
                          " ".join(caption)))
    return found


def test_a_figure_of_a_docstring_is_in_its_notes_and_is_a_figure_of_the_documentation_with_an_alt_text_and_a_caption():
    # The API reference shows the figure, from the file that the build copies (a path that starts with /, which Sphinx reads
    # from docs/source: a path without it is read from the page of the API, which is not where the figures are), and the
    # docstring as it is printed (display_kernels_docs, help) says in its caption what the figure shows and where to see it.
    figures = figures_of_the_docstrings()
    assert figures, "no docstring has a figure"
    problems = []
    for where, section, path, options, caption in figures:
        if section != "Notes":
            problems.append(f"{where}: {path} is in {section!r}, and a figure belongs to the Notes")
        if not path.startswith("/_static/"):
            problems.append(f"{where}: {path} does not start with /_static/")
        elif not (ROOT / "docs" / "source" / path[1:]).is_file():
            problems.append(f"{where}: {path} is not in docs/source")
        if not options.get("alt"):
            problems.append(f"{where}: {path} has no alt text")
        if not caption:
            problems.append(f"{where}: {path} has no caption")
        if options.get("class") != "dark-light":
            # the theme gives an image that does not say so a white background and a filter in its dark mode, which shows
            # around the rounded corners of the figures (the class is that of the image: figclass is that of the figure)
            problems.append(f"{where}: {path} is not of the class dark-light")
        raw = f"https://raw.githubusercontent.com/athob/py-ananke/main/docs/source{path}"
        if options.get("target") != raw:
            problems.append(f"{where}: the target of {path} is {options.get('target')!r}, and not {raw}")
    assert not problems, problems


def test_the_figures_of_the_extinction_are_all_in_the_notes_of_the_extinction_driver():
    shown = [path for where, section, path, options, caption in figures_of_the_docstrings()
             if where.startswith("src/ananke/ExtinctionDriver.py") and section == "Notes"]
    figures = (ROOT / "docs" / "source" / "_static").glob("extinction_*.svg")
    assert sorted(shown) == sorted(f"/_static/{path.name}" for path in figures)


def test_the_docstring_of_the_extinction_driver_is_filled_in_with_what_it_is_given_and_nothing_else():
    # (utils.format_docstring fills it in when the package is imported: a brace in the figures would break the import)
    source = (ROOT / "src" / "ananke" / "ExtinctionDriver.py").read_text(encoding="utf-8")
    init = next(member for node in ast.parse(source).body if isinstance(node, ast.ClassDef) and node.name == "ExtinctionDriver"
                for member in node.body if isinstance(member, ast.FunctionDef) and member.name == "__init__")
    docstring = ast.get_docstring(init, clean=False)
    placeholders = re.findall(r"\{(\w+)\}", docstring)
    assert sorted(re.findall(r"[{}]", docstring)) == sorted(["{", "}"] * len(placeholders))
    assert set(placeholders) == {"Q_DUST", "TOTAL_TO_SELECTIVE", "_col_density", "_extinction_0"}
    filled = docstring.format(Q_DUST=2.5e22, TOTAL_TO_SELECTIVE=3.1, _col_density="log10_NH", _extinction_0="A_0")
    assert filled.count(".. figure:: /_static/extinction_") == 4 and "{" not in filled


# what the docstrings that utils.format_docstring fills in have for placeholders, and the names that these stand for: where
# the docstring says one of them it is with its placeholder, so that it says what the code has if the code changes
FILLED_IN = {("Ananke.py", "Ananke", "__init__"): ["pos3", "vel3", "padova/GAIA__DR2", "G,Gbp-Grp"],
             ("Ananke.py", "Ananke", "run"): ["_Intrinsic", "A_", "_Sig", "_Err", "_Clean", "dmod", "log10_NH", "col_NH", "E(B-V)", "A_0"],
             ("ExtinctionDriver.py", "ExtinctionDriver", "__init__"): ["log10_NH", "A_0"]}


def format_calls():
    """The calls of ``utils.format_docstring`` of the package, with the name of the function that each fills in and the names
    of the keywords that it gives, by the file and the function."""
    calls = {}
    for filename in ("Ananke.py", "ExtinctionDriver.py"):
        tree = ast.parse((ROOT / "src" / "ananke" / filename).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format_docstring"
                    and node.args and isinstance(node.args[0], (ast.Name, ast.Attribute))):
                target = node.args[0].id if isinstance(node.args[0], ast.Name) else node.args[0].attr
                calls.setdefault((filename, target), []).append({keyword.arg for keyword in node.keywords})
    return calls


def test_every_placeholder_of_a_docstring_that_is_filled_in_has_its_keyword():
    # (without it the package does not import, with a KeyError)
    calls, checked = format_calls(), []
    for filename in ("Ananke.py", "ExtinctionDriver.py"):
        tree = ast.parse((ROOT / "src" / "ananke" / filename).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and (filename, node.name) in calls:
                placeholders = set(re.findall(r"\{(\w+)\}", ast.get_docstring(node, clean=False) or ""))
                (keywords,) = calls[(filename, node.name)]
                assert placeholders <= keywords, f"{filename} {node.name}: no keyword for {sorted(placeholders - keywords)}"
                checked.append((filename, node.name))
    assert sorted(checked) == sorted(calls) and len(checked) >= 5


@pytest.mark.parametrize("where", sorted(FILLED_IN), ids=lambda where: ".".join(where[1:]))
def test_a_docstring_that_is_filled_in_gives_what_it_is_filled_in_with_by_a_placeholder_and_never_written_out(where):
    filename, cls, name = where
    tree = ast.parse((ROOT / "src" / "ananke" / filename).read_text(encoding="utf-8"))
    method = next(member for node in tree.body if isinstance(node, ast.ClassDef) and node.name == cls
                  for member in node.body if isinstance(member, ast.FunctionDef) and member.name == name)
    text = re.sub(r"\{\w+\}", "", ast.get_docstring(method, clean=False))          # (what is left when the placeholders are gone)
    written = [value for value in FILLED_IN[where] if re.search(rf"(?<![\w.]){re.escape(value)}(?![\w])", text)]
    assert not written, f"{'.'.join(where[1:])} writes out {written}, that it is filled in with: use their placeholders"


def test_the_figures_of_the_kernels_and_of_the_age_windows_are_all_in_the_notes_of_the_kernels_driver():
    shown = [path for where, section, path, options, caption in figures_of_the_docstrings()
             if where.startswith("src/ananke/KernelsDriver.py") and section == "Notes"]
    static = ROOT / "docs" / "source" / "_static"
    figures = [path for family in ("age_windows_*.svg", "kernels_*.svg") for path in static.glob(family)]
    assert sorted(shown) == sorted(f"/_static/{path.name}" for path in figures)


def dollars(text):
    """How many dollar signs of math are in a text: those of the formulas in the line (one pair for each) and of the displays
    (``$$``, one pair for each too), and not those of the examples of code."""
    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    displays = prose.count("$$")
    return displays, prose.replace("$$", "").count("$")


def test_the_formulas_of_the_readme_and_of_the_docstrings_are_closed():
    # the documentation renders what is between two dollars as a formula: a dollar that is left alone turns the text between it
    # and the next one into a formula, and the page shows it wrong
    displays, inline = dollars(read("README.md"))
    assert displays % 2 == 0 and inline % 2 == 0, "a formula of the README is not closed"
    unclosed = []
    for path, node in documentable_nodes():
        displays, inline = dollars(ast.get_docstring(node, clean=False) or "")
        if displays % 2 or inline % 2:
            unclosed.append(f"{path.relative_to(ROOT)}:{node.lineno} {node.name}")
    assert not unclosed, unclosed


def test_the_figure_of_the_magnitudes_is_in_the_notes_of_the_run_of_ananke_and_nowhere_else_in_its_docstrings():
    shown = [(where, section, path) for where, section, path, options, caption in figures_of_the_docstrings()
             if path == "/_static/magnitude_anatomy.svg"]
    assert [(where.split(":")[0], where.split()[-1], section) for where, section, _ in shown] == [
        ("src/ananke/Ananke.py", "run", "Notes")]


def test_the_docstrings_give_the_address_of_a_figure_only_as_the_target_of_the_figure():
    problems = [f"{path.relative_to(ROOT)}:{node.lineno} {node.name}: {line.strip()}"
                for path, node in documentable_nodes()
                for line in (ast.get_docstring(node, clean=False) or "").splitlines()
                if re.search(r"raw\.githubusercontent\.com", line) and not re.fullmatch(r" *:target: \S+", line)]
    assert not problems, problems


def test_the_docstring_of_run_gives_the_column_density_that_the_extinction_adds_as_col_NH_and_not_as_a_logarithm():
    tree = ast.parse(read("src/ananke/Ananke.py"))
    run = next(member for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Ananke"
               for member in node.body if isinstance(member, ast.FunctionDef) and member.name == "run")
    text = " ".join(ast.get_docstring(run, clean=True).split())
    assert "via key ``{col_NH}``" in text and "key ``{log10_NH}`` is that of the particles" in text
    assert "logarithmic scale via key" not in text
    assert re.search(r"^        col_NH = ExtinctionDriver\._interp_col_dens,$", read("src/ananke/Ananke.py"), flags=re.M)


def notebook_markdown(starting):
    """The text of the markdown cell of the example notebook that starts with a given text."""
    notebook = json.loads(read("jupyter/example_notebook.ipynb"))
    (text,) = ["".join(cell["source"]) for cell in notebook["cells"]
               if cell["cell_type"] == "markdown" and "".join(cell["source"]).startswith(starting)]
    return text


def test_the_notebook_lists_the_columns_of_the_catalog_as_the_code_makes_them():
    # the catalog has the column density of the stars as `col_NH`, in cm^-2: `log10_NH` is the key of the particles, which the
    # extinction step reads and does not write; and it has the copies without the error and the partition of each star
    cell = notebook_markdown("The output is saved as")
    keys = re.findall(r"^- keys? (.*?) for ", cell, flags=re.M)
    extinction = read("src/ananke/ExtinctionDriver.py")
    (column,) = re.findall(r'^    _interp_col_dens = "(\w+)"', extinction, flags=re.M)
    assert f"`{column}`" in keys and "`log10_NH`" not in keys
    assert re.search(r"^    _col_density = \"log10_NH\"", extinction, flags=re.M)         # (the key of the particles)
    (clean,) = re.findall(r"^    _clean_formatter = '(.*)'", read("src/ananke/ErrorModelDriver.py"), flags=re.M)
    assert f"`{clean.format('{X}')}`" in keys and "`partitionid`" in keys


def test_the_notebook_lists_the_keys_of_the_particles_that_the_dummy_input_has_and_the_parameters_that_are_not_implemented():
    cell = notebook_markdown("The input data must be formatted")
    keys = re.findall(r"^- keys? `(\w+)`", cell, flags=re.M)
    assert {"pos3", "vel3", "massinit", "age", "feh", "parentid", "id", "partitionid", "mass", "log10_NH", "dform", "alpha"} <= set(keys)
    # the warning names the parameters that Galaxia says are not implemented, and none of those that the notebook lists
    runs = notebook_markdown("As mentioned above")
    listed = set(re.findall(r"^- `(\w+)`", runs, flags=re.M))
    warning = re.search(r"<p>(.*?)</p>", runs, flags=re.S).group(1)
    named = set(re.findall(r"<code>(\w+)</code>", warning))
    assert {"max_gen_workers", "star_type", "geometry_opt", "survey_area", "pop_id", "warp_flare_on", "photo_error"} <= named
    assert listed and not listed & named, listed & named
    assert "currently not properly implemented" not in runs


def test_no_heading_of_the_documentation_is_followed_by_a_rule():
    # docutils refuses a section that begins with a transition ("Document or section may not begin with a transition"),
    # and the docs job fails on the warning. The documentation is made of the README and of the notebook.
    notebook = json.loads(read("jupyter/example_notebook.ipynb"))
    sources = {"README.md": read("README.md")}
    sources.update({f"the notebook, cell {number}": "".join(cell["source"])
                    for number, cell in enumerate(notebook["cells"]) if cell["cell_type"] == "markdown"})
    heading, rule = re.compile(r"^#{1,6} "), re.compile(r"^(?:-{3,}|\*{3,}|_{3,})\s*$")
    problems = []
    for where, text in sources.items():
        lines = [line for line in text.splitlines() if line.strip()]
        problems += [f"{where}: {before!r} is followed by a rule" for before, after in zip(lines, lines[1:])
                     if heading.match(before) and rule.match(after)]
    assert not problems, problems


def test_no_docstring_goes_back_to_a_less_indented_line_straight_after_an_indented_block():
    # reStructuredText wants a blank line after an indented block or a list: `Type of smoothing used:` with its options
    # indented under it is a definition list, and the line that goes back to the indentation of the description, straight
    # after the options, gives Sphinx "Definition list ends without a blank line; unexpected unindent". The same goes for
    # a bullet list, whose text starts after its `- `. The docs job only warns.
    # A marker (`- `, `64. `) starts a list item only at the start of a block, after a blank line, or as the next item of
    # the list being read: a line of a paragraph that happens to start with a number and a full stop is text.
    marker = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
    problems = []
    for path, node in documentable_nodes():
        docstring = ast.get_docstring(node, clean=False)
        previous_text, last_item = None, None       # where the text of the previous line starts, and the last list marker
        for number, line in enumerate(inspect.cleandoc(docstring).splitlines() if docstring else [], 1):
            if not line.strip():
                previous_text, last_item = None, None
                continue
            indent = len(line) - len(line.lstrip())
            item = marker.match(line)
            starts_an_item = bool(item) and (previous_text is None or indent == last_item)
            if previous_text is not None and 0 < indent < previous_text and not starts_an_item:
                problems.append(f"{path.relative_to(ROOT)}: {node.name}, docstring line {number}: {line.strip()!r}")
            previous_text = len(item.group(0)) if starts_an_item else indent
            if starts_an_item:
                last_item = indent
    assert not problems, problems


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

# -- the locks of the CI requirements, and the workflows that install them ------------

REQUIREMENTS = ROOT / ".github" / "requirements"
FROZEN = ROOT / ".github" / "requirements-frozen"
LOCKS = sorted(REQUIREMENTS.glob("requirements-*.txt")) + sorted(FROZEN.glob("requirements-*.txt"))
SOURCES = sorted(REQUIREMENTS.glob("requirements-*.in")) + sorted(FROZEN.glob("requirements-*.in"))


def header_of(lock):
    """The first lines of a lock, where uv records the command that wrote it."""
    return "\n".join(lock.read_text(encoding="utf-8").splitlines()[:3])


def test_pip_installs_in_workflows_are_pinned_by_hash():
    # installing this repository itself (`pip install .`) cannot be pinned by hash; any other
    # pip install has to be of a lock (see .github/requirements/update.sh)
    unpinned = []
    for workflow in WORKFLOWS:
        for number, line in enumerate(workflow.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("#", 1)[0].strip()
            if re.search(r"\bpip install\b", code) and "--require-hashes" not in code \
                    and not re.search(r"\bpip install \.$", code):
                unpinned.append(f"{workflow.name}:{number}: {code}")
    assert not unpinned, f"pip install without --require-hashes: {unpinned}"

def test_contributing_names_each_job_that_installs_this_repository_itself():
    # Scorecard raises one Pinned-Dependencies alert for each `pip install .` line of ci.yml, and
    # CONTRIBUTING accepts them by naming the jobs: a job added later has to be named there too
    ci = read(".github/workflows/ci.yml")
    jobs = re.split(r"^  ([\w-]+):\s*$", ci.split("\njobs:\n", 1)[1], flags=re.MULTILINE)
    installing = [name for name, body in zip(jobs[1::2], jobs[2::2])
                  if any(re.search(r"\bpip install \.$", line.split("#", 1)[0].strip()) for line in body.splitlines())]
    assert installing, "no job of ci.yml installs this repository"
    contributing = " ".join(read("CONTRIBUTING.md").split())
    bullet = re.search(r"\*\*Pinned-Dependencies, the `pip install \.` lines of `ci\.yml`\*\* \(([^)]*)\)", contributing)
    assert bullet, "CONTRIBUTING does not accept the `pip install .` lines of ci.yml by naming their jobs"
    for name in installing:
        assert f"`{name}`" in bullet.group(1), f"CONTRIBUTING does not name the job {name}, which runs `pip install .`"


def test_no_test_looks_for_a_bare_url_in_a_text():
    # CodeQL reads `"https://host" in text` and `"host.com" in text` (and startswith, endswith) as an incomplete
    # check of a URL (py/incomplete-url-substring-sanitization, a high alert): the words that go with the address
    # are looked for, or a regular expression, which it does not read so
    bare = re.compile(r"(?i)(https?://)?([a-z0-9-]+\.)+(com|org|edu|gov|uk|net|io|fr)/?")
    found = []
    for path in sorted((ROOT / "src" / "tests").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
                literals = [node.left, *node.comparators]
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr in ("startswith", "endswith"):
                literals = node.args
            else:
                continue
            found += [f"{path.name}:{node.lineno}: {item.value}" for item in literals
                      if isinstance(item, ast.Constant) and isinstance(item.value, str) and bare.fullmatch(item.value)]
    assert not found, f"a bare URL is looked for in a text: {found}"

@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_workflows_install_locks_that_exist(workflow):
    # the names are found wherever they are written, in a command or in a matrix, relative to .github/
    text = workflow.read_text(encoding="utf-8")
    for lock in set(re.findall(r"requirements(?:-frozen)?/requirements-[\w.\-]+\.txt", text)):
        assert (ROOT / ".github" / lock).is_file(), f"{workflow.name} installs {lock}, which does not exist"

def test_the_cd_build_python_is_the_one_its_lock_is_compiled_for():
    # the build tools are locked for one Python: the runner has to build with that one
    python = re.search(r'python-version:\s*"3\.(\d+)"', read(".github/workflows/cd.yml"))
    assert python, "cd.yml does not say which Python it builds with"
    assert re.search(rf"--python-version\s+3\.{python.group(1)}\b", header_of(REQUIREMENTS / "requirements-cd-build.txt")), \
        f"cd.yml builds with Python 3.{python.group(1)}: run .github/requirements/update.sh"

def test_each_python_of_the_matrix_has_the_right_test_lock():
    # the Pythons below the one requirements-test.txt is compiled for use the frozen lock, the others do not
    ci = read(".github/workflows/ci.yml")
    versions = re.findall(r'"(3\.\d+)"', re.search(r"python-version:\s*\[([^\]]*)\]", ci).group(1))
    frozen = dict(re.findall(r'-\s*python-version:\s*"(3\.\d+)"\s*\n\s*test-lock:\s*(\S+)', ci))
    lowest = int(re.search(r"--python-version\s+3\.(\d+)", header_of(REQUIREMENTS / "requirements-test.txt")).group(1))
    for version in versions:
        if int(version.split(".")[1]) < lowest:
            assert frozen.get(version) == "requirements-frozen/requirements-test.txt", \
                f"Python {version} needs the frozen lock"
        else:
            assert version not in frozen, f"Python {version} is covered by requirements-test.txt"

def test_the_frozen_lock_is_a_complete_lock():
    # Compiled with the oldest Python the package supports, it holds an answer for every Python
    # from there up: that is what lets a Python be retired to it without touching it, and what a
    # copy of the live lock (compiled for a newer Python) would lose.
    oldest = re.search(r"python_requires\s*=\s*['\"]>=3\.(\d+)", read("setup.py")).group(1)
    assert re.search(rf"--python-version\s+3\.{oldest}\b", header_of(FROZEN / "requirements-test.txt")), \
        f"requirements-frozen/requirements-test.txt has to be compiled for Python 3.{oldest}, the oldest the package supports"

def requirement_names(path):
    """The names of the packages a requirements file asks for, the files it includes with -r too."""
    names = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line.startswith("-r"):
            names |= requirement_names((path.parent / line[2:].strip()).resolve())
        elif line and not line.startswith("-"):
            names.add(re.sub(r"[-_.]+", "-", re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", line).group(0)).lower())
    return names

@pytest.mark.parametrize("source", SOURCES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_every_requirement_is_in_its_lock(source):
    # a requirement added to a .in file, and no run of update.sh after it, would leave the tools without it
    lock = source.with_suffix(".txt").read_text(encoding="utf-8")
    pinned = {re.sub(r"[-_.]+", "-", name).lower()
              for name in re.findall(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?==", lock, flags=re.MULTILINE)}
    missing = sorted(requirement_names(source) - pinned)
    assert not missing, f"{source.name} asks for {missing}, which {source.with_suffix('.txt').name} does not pin: run update.sh"

def test_the_live_and_the_frozen_test_requirements_ask_for_the_same_tools():
    def tools(path):
        lines = path.read_text(encoding="utf-8").splitlines()
        return sorted(line.strip() for line in lines if line.strip() and not line.startswith("#"))
    assert tools(REQUIREMENTS / "requirements-test.in") == tools(FROZEN / "requirements-test.in")

def test_the_test_requirements_have_setuptools_which_the_tests_of_the_build_import():
    # Python 3.12 and up come with neither setuptools nor distutils, which _build_utils imports (the 3.9 to 3.11 environments
    # that CI makes have setuptools, so that only the others fail)
    importing = [path.name for path in sorted((ROOT / "src" / "tests").glob("test_*.py"))
                 if re.search(r"^\s*(?:from|import)\s+(?:setuptools|\.\.\s+import\s+_build_utils)", path.read_text(encoding="utf-8"), re.M)]
    assert importing, "no test imports setuptools or the tools of the build any more: this requirement can go"
    for source in (REQUIREMENTS / "requirements-test.in", FROZEN / "requirements-test.in"):
        assert "setuptools" in requirement_names(source), f"{source.parent.name}/{source.name} has no setuptools"

def test_there_are_ci_requirements():
    assert SOURCES

@pytest.mark.parametrize("source", SOURCES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_ci_requirements_are_locked_with_hashes(source):
    lock = source.with_suffix(".txt")
    assert lock.is_file(), f"{lock.name} is missing: run .github/requirements/update.sh"
    pins = [line for line in lock.read_text(encoding="utf-8").splitlines()
            if re.match(r"^[A-Za-z0-9_.\-]+(\[[^\]]*\])?==", line)]
    assert pins, f"{lock.name} pins nothing"
    # every pin is followed by the hashes of its files, which is what the trailing backslash says
    assert all(line.rstrip().endswith("\\") for line in pins), f"a pin without hashes in {lock.name}"
    assert "--hash=sha256:" in lock.read_text(encoding="utf-8")

@pytest.mark.parametrize("lock", LOCKS, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_locks_record_the_command_dependabot_runs_again(lock):
    header = header_of(lock)
    assert f"uv pip compile {lock.stem}.in" in header, f"{lock.name} does not record its uv pip compile command"
    for option in ("--universal", "--generate-hashes", "--python-version"):
        assert option in header, f"{lock.name} was not compiled with {option}: Dependabot would not keep it"

def test_update_sh_locks_every_input_with_the_python_its_lock_records():
    # a .in file nobody locks, or a lock compiled with another Python than update.sh asks for,
    # is a script and its files that have drifted apart
    script = (REQUIREMENTS / "update.sh").read_text(encoding="utf-8")
    wanted = {}
    for name, python, folder in re.findall(r"^lock (\S+) (3\.\d+)(?: (\S+))?\s*(?:#.*)?$", script, flags=re.MULTILINE):
        wanted[((REQUIREMENTS / folder).resolve() if folder else REQUIREMENTS) / f"requirements-{name}.in"] = python
    assert {p.resolve() for p in SOURCES} == {p.resolve() for p in wanted}, \
        "update.sh does not lock exactly the requirements-*.in files there are"
    for source, python in wanted.items():
        lock = source.with_suffix(".txt")
        assert re.search(rf"--python-version\s+{re.escape(python)}\b", header_of(lock)), \
            f"update.sh locks {source.name} for Python {python}, but {lock.parent.name}/{lock.name} was compiled otherwise"

def test_the_actionlint_download_has_its_checksum():
    checksum = (REQUIREMENTS / "actionlint.sha256").read_text(encoding="utf-8").strip()
    assert re.fullmatch(r"[0-9a-f]{64}", checksum)

# -- Dependabot and the locks --------------------------------------------------------

def docs_job_of_ci():
    return jobs_of("ci.yml")["docs"]

def test_the_docs_job_of_ci_installs_the_docs_lock_and_runs_on_the_python_it_is_compiled_for():
    job = docs_job_of_ci()
    lock_python = re.search(r"--python-version\s+(\d+\.\d+)\b", header_of(REQUIREMENTS / "requirements-docs.txt")).group(1)
    ci_python = re.search(r'python-version:\s*"(\d+\.\d+)"', job).group(1)
    assert ci_python == lock_python, (
        f"the docs job of CI runs Python {ci_python}, the docs lock is compiled for {lock_python}")
    assert re.search(r"^\s*pip install --require-hashes -r \.github/requirements/requirements-docs\.txt\s*$", job,
                     flags=re.MULTILINE), "the docs job of CI does not install the docs lock with its hashes"
    assert re.search(r"\bsphinx-build\b", job), "the docs job of CI does not build the documentation"

def test_the_package_job_of_ci_installs_the_package_lock_and_runs_on_the_python_it_is_compiled_for():
    job = jobs_of("ci.yml")["package"]
    lock_python = re.search(r"--python-version\s+(\d+\.\d+)\b", header_of(REQUIREMENTS / "requirements-package.txt")).group(1)
    ci_python = re.search(r'python-version:\s*"(\d+\.\d+)"', job).group(1)
    assert ci_python == lock_python, (
        f"the package job of CI runs Python {ci_python}, the package lock is compiled for {lock_python}")
    assert re.search(r"^\s*(?:run:\s*)?pip install --require-hashes -r \.github/requirements/requirements-package\.txt\s*$", job,
                     flags=re.MULTILINE), "the package job of CI does not install the package lock with its hashes"

def test_the_package_job_of_ci_builds_the_way_the_build_of_cd_does():
    # the point of the job is to find, before a tag is pushed, what the build of the tag would meet: the same Python, the same
    # history for versioneer, the same command; and no submodules, which the build fetches itself
    job, build = jobs_of("ci.yml")["package"], jobs_of("cd.yml")["build"]
    assert re.search(r"^\s*fetch-depth:\s*0\s*$", job, flags=re.MULTILINE), "versioneer needs the tags: the history is not whole"
    assert not re.search(r"^\s*submodules:", job, flags=re.MULTILINE), "the build fetches the siblings itself, as it does in CD"
    assert re.search(r'python-version:\s*"(\d+\.\d+)"', job).group(1) == re.search(r'python-version:\s*"(\d+\.\d+)"', build).group(1)
    assert re.search(r"^\s*run:\s*python3? -m build\s*$", job, flags=re.MULTILINE), "the job does not build with python -m build"
    assert job.index("pip install --require-hashes") < job.index("-m build"), "the tools have to be installed before the build"

def test_the_package_job_of_ci_checks_the_description_strictly_after_the_build():
    job = jobs_of("ci.yml")["package"]
    assert re.search(r"^\s*run:\s*twine check --strict dist/\*\s*$", job, flags=re.MULTILINE), \
        "the package job does not run twine check --strict on what it built"
    assert job.index("-m build") < job.index("twine check"), "twine can only check what is built"

def test_the_package_job_of_ci_checks_what_the_distributions_hold_once_they_are_built():
    job = jobs_of("ci.yml")["package"]
    assert re.search(r"^\s*run:\s*python3? \.github/scripts/check_dist\.py dist\s*$", job, flags=re.MULTILINE), \
        "the package job does not run check_dist.py on the folder that the build wrote"
    assert (ROOT / ".github" / "scripts" / "check_dist.py").is_file()
    assert job.index("-m build") < job.index("check_dist.py"), "check_dist.py can only check what is built"

def test_contributing_says_how_to_run_the_check_of_the_distributions_by_hand():
    assert "python .github/scripts/check_dist.py dist" in read("CONTRIBUTING.md")

def test_the_package_requirements_ask_for_the_tools_of_the_build_and_of_the_check():
    assert {"build", "twine"} <= requirement_names(REQUIREMENTS / "requirements-package.in")

def test_read_the_docs_builds_with_the_python_and_the_lock_of_the_docs_job_of_ci():
    # one build in two places: the same Python, and the tools of the same lock (the docs job says so)
    rtd = read(".readthedocs.yaml")
    lock_python = re.search(r"--python-version\s+(\d+\.\d+)\b", header_of(REQUIREMENTS / "requirements-docs.txt")).group(1)
    rtd_python = re.search(r'^\s*python:\s*"(\d+\.\d+)"', rtd, flags=re.MULTILINE).group(1)
    assert rtd_python == lock_python, f".readthedocs.yaml runs Python {rtd_python}, the docs lock is compiled for {lock_python}"
    assert re.search(r"^\s*-\s*requirements:\s*\.github/requirements/requirements-docs\.txt\s*$", rtd, flags=re.MULTILINE), \
        ".readthedocs.yaml has to install .github/requirements/requirements-docs.txt, the lock the docs job installs"

def test_a_warning_fails_the_documentation_build_on_read_the_docs_and_in_ci():
    assert re.search(r"^\s*fail_on_warning:\s*true\s*$", read(".readthedocs.yaml"), flags=re.MULTILINE), \
        "fail_on_warning is not set in .readthedocs.yaml"
    assert re.search(r"\bsphinx-build\s+-W\b", docs_job_of_ci()), "the docs job of CI builds without -W"

def test_the_limits_on_sphinx_9_2_match_the_python_of_the_docs_lock():
    # Sphinx 9.2 needs Python 3.13. While the docs lock is compiled for an older Python, Dependabot cannot lock it and
    # reports an error (the ignore in dependabot.yml), and update.sh --upgrade would give Sphinx one version for 3.12 and
    # another for 3.13 and up, which a lock must not do (the bound in requirements-docs.in). Once the lock is compiled for
    # 3.13 or later neither is needed, and they would hold Sphinx back for good.
    text = read(".github/dependabot.yml")
    ignored = re.search(r"dependency-name:\s*sphinx\s*\n\s*versions:\s*\[\"?>=9\.2\"?\]", text) is not None
    bounded = re.search(r"^sphinx<9\.2\s*$", (REQUIREMENTS / "requirements-docs.in").read_text(encoding="utf-8"),
                        flags=re.MULTILINE) is not None
    lowest = int(re.search(r"--python-version\s+3\.(\d+)", header_of(REQUIREMENTS / "requirements-docs.txt")).group(1))
    what = "has to stay" if lowest < 13 else "has to go"
    assert ignored == (lowest < 13), (
        f"the docs lock is compiled for Python 3.{lowest}, so the ignore of sphinx >=9.2 in dependabot.yml {what}")
    assert bounded == (lowest < 13), (
        f"the docs lock is compiled for Python 3.{lowest}, so the bound sphinx<9.2 in requirements-docs.in {what}")

def test_dependabot_updates_the_locks_with_uv():
    # The pip ecosystem would regenerate a lock with pip-compile for its own Python only, and drop
    # what the other Pythons need. The uv ecosystem runs the lock's own `uv pip compile` command again.
    text = read(".github/dependabot.yml")
    entries = [e for e in re.split(r"^\s*- package-ecosystem:\s*", text, flags=re.MULTILINE)[1:]
               if re.search(r"^\s*directory:\s*/\.github/requirements\s*$", e, flags=re.MULTILINE)]
    assert len(entries) == 1, "dependabot.yml needs exactly one entry for /.github/requirements"
    assert entries[0].split()[0].strip("\"'") == "uv", "the locks must be updated by the uv ecosystem, not pip"

def test_dependabot_proposes_its_updates_against_develop():
    # without target-branch it would target main, where nothing is merged between releases
    entries = re.split(r"^\s*- package-ecosystem:\s*", read(".github/dependabot.yml"), flags=re.MULTILINE)[1:]
    assert entries
    for entry in entries:
        assert re.search(r"^\s*target-branch:\s*develop\s*$", entry, flags=re.MULTILINE), \
            f"the {entry.split()[0]} entry of dependabot.yml does not target develop"

@pytest.mark.parametrize("lock", sorted(REQUIREMENTS.glob("requirements-*.txt")), ids=lambda p: p.name)
def test_locks_dependabot_maintains_pin_each_package_once(lock):
    # Dependabot takes one version as the current one and checks the newest can be pinned for
    # every Python the lock covers: a package locked once per Python is reported as an error.
    # Such a lock belongs in requirements-frozen/, which it does not scan.
    pins = [line for line in lock.read_text(encoding="utf-8").splitlines()
            if re.match(r"^[A-Za-z0-9_.\-]+(\[[^\]]*\])?==", line)]
    names = [re.match(r"^([A-Za-z0-9_.\-]+)", line).group(1).lower() for line in pins]
    twice = sorted({name for name in names if names.count(name) > 1})
    assert not twice, f"{lock.name} pins {twice} more than once: it cannot be maintained by Dependabot"

def test_the_folder_dependabot_scans_has_no_subfolders():
    # Dependabot fetches the subfolders of the folder it is given, not only its files. A lock it
    # must not maintain lives next to the folder, as requirements-frozen/ does.
    subfolders = [p.name for p in REQUIREMENTS.iterdir() if p.is_dir() and p.name != "__pycache__"]
    assert not subfolders, f".github/requirements/ has subfolders {subfolders}: Dependabot would scan them"
    assert not re.search(r"directory:\s*/\.github/requirements-frozen", read(".github/dependabot.yml"))

# -- the contributing guide ------------------------------------------------------------

def prose(path):
    """A document as running text: the way its lines break is not part of what it says."""
    return " ".join(read(path).split())


def test_contributing_describes_every_job_of_ci():
    # a job added to ci.yml and left out of the guide would be a check nobody knows to run
    contributing = read("CONTRIBUTING.md")
    for name in jobs_of("ci.yml"):
        assert f"- **{name}**" in contributing, f"CONTRIBUTING.md does not describe the {name} job of ci.yml"

def test_contributing_points_only_to_files_that_exist():
    unresolved = [link for link in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", read("CONTRIBUTING.md"))
                  if not link.startswith("http") and not (ROOT / link).exists()]
    assert not unresolved, f"CONTRIBUTING.md points to files that do not exist: {unresolved}"

def test_contributing_is_about_this_repository():
    # the guide began as the one of a sibling: what was not adapted would still talk about it
    contributing = prose("CONTRIBUTING.md")
    for leftover in ("ANANKE_SYSTEM_PREFIX", "py_custom", "_patch_vaex", "vaex", "cmd_box", "GALAXIA_SUBMODULE_NAME"):
        assert leftover not in contributing, f"CONTRIBUTING.md still has {leftover}, which is about a sibling"
    for command in re.findall(r"gh api[^\n]*?(repos/\S+)", contributing):
        assert command.startswith("repos/athob/py-ananke/"), f"a gh command of CONTRIBUTING.md names {command}"

def test_contributing_says_which_pythons_use_which_test_lock():
    ci = read(".github/workflows/ci.yml")
    frozen = [version for version, _ in re.findall(r'-\s*python-version:\s*"(3\.\d+)"\s*\n\s*test-lock:\s*(\S+)', ci)]
    assert frozen, "no Python uses the frozen lock"
    listed = ", ".join(frozen[:-1]) + (" and " if len(frozen) > 1 else "") + frozen[-1]
    lowest = int(re.search(r"--python-version\s+3\.(\d+)", header_of(REQUIREMENTS / "requirements-test.txt")).group(1))
    oldest = supported_pythons()[0]
    contributing = prose("CONTRIBUTING.md")
    assert f"(3.{lowest} and up)" in contributing, "the Pythons of requirements-test.txt"
    assert f"oldest the package supports (3.{oldest})" in contributing
    assert f"at the end of their life ({listed})" in contributing, f"the Pythons of the frozen lock are {listed}"

def test_contributing_states_the_supported_python_range():
    first, last = supported_pythons()
    contributing = prose("CONTRIBUTING.md")
    assert f"(currently 3.{first} up to 3.{last})" in contributing
    assert f"each Python version from 3.{first} to 3.{last}," in contributing

def test_documents_point_only_to_workflows_that_exist():
    # a workflow that is renamed leaves its old name in the documents that link it
    for document in ("README.md", "CONTRIBUTING.md", "RELEASING.md", "SECURITY.md"):
        for name in re.findall(r"(?:\.github|actions)/workflows/([\w.\-]+\.ya?ml)", read(document)):
            assert (ROOT / ".github" / "workflows" / name).is_file(), f"{document} points to the workflow {name}, which does not exist"

# -- what has to agree with something else --------------------------------------------

ZENODO_DOI = "10.5281/zenodo.13942954"   # all versions of this package
JOSS_DOI = "10.21105/joss.06234"         # the py-ananke article
OPENSSF_PROJECT = "18021"                # the OpenSSF Best Practices badge entry


def test_the_dois_agree():
    metadata = re.search(r'^__doi__ = "([^"]+)"', read("src/ananke/__metadata__.py"), flags=re.MULTILINE)
    assert metadata and metadata.group(1) == JOSS_DOI
    cff = read("CITATION.cff")
    assert re.search(rf"^doi: {re.escape(ZENODO_DOI)}$", cff, flags=re.MULTILINE)
    assert re.search(rf"^  doi: {re.escape(JOSS_DOI)}$", cff, flags=re.MULTILINE)
    readme = read("README.md")
    assert set(re.findall(r"10\.5281/zenodo\.\d+", readme)) == {ZENODO_DOI}, "the Zenodo DOI of the README"
    assert set(re.findall(r"10\.21105/joss\.\d+", readme)) == {JOSS_DOI}, "the article DOI of the README"
    related = json.loads(read(".zenodo.json"))["related_identifiers"]
    assert any(item["identifier"] == JOSS_DOI for item in related)


def test_the_zenodo_badge_of_the_readme_is_the_one_of_the_doi_of_all_versions():
    assert f"[![DOI](https://zenodo.org/badge/DOI/{ZENODO_DOI}.svg)](https://doi.org/{ZENODO_DOI})" in read("README.md").splitlines()


def test_the_openssf_badge_names_one_project_everywhere():
    pattern = re.compile(r"bestpractices\.dev/projects/(\d+)")
    readme = read("README.md")
    # the image and the page it opens are the same entry, and the other documents agree with it
    assert (f"(https://www.bestpractices.dev/projects/{OPENSSF_PROJECT}/badge)]"
            f"(https://www.bestpractices.dev/projects/{OPENSSF_PROJECT})") in readme
    assert set(pattern.findall(readme)) == {OPENSSF_PROJECT}
    for name in ("CONTRIBUTING.md", "SECURITY.md", "RELEASING.md"):
        assert set(pattern.findall(read(name))) <= {OPENSSF_PROJECT}, f"{name} names another badge entry"


def test_the_license_is_said_the_same_way_everywhere():
    assert json.loads(read(".zenodo.json"))["license"] == "AGPL-3.0-or-later"
    assert re.search(r"^license: AGPL-3.0-or-later$", read("CITATION.cff"), flags=re.MULTILINE)
    assert "(AGPLv3+)" in read("src/ananke/__metadata__.py")
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in read("LICENSE")
    readme = read("README.md")
    assert "GNU Affero General Public License v3.0 or later" in readme and "AGPL--3.0--or--later" in readme
    assert "General Public License (GPL) version 3" not in readme   # which is what the README used to say

def test_the_license_shipped_in_the_package_is_the_one_of_the_repository():
    assert read("LICENSE") == read("src/ananke/__license__/LICENSE")

def test_zenodo_and_citation_files_name_the_same_software():
    title = json.loads(read(".zenodo.json"))["title"]
    assert re.search(rf'^title: "{re.escape(title)}"$', read("CITATION.cff"), flags=re.MULTILINE)

def test_source_files_carry_the_license_header():
    # empty files, Sphinx's conf.py, and what versioneer generates are the exceptions; so is
    # a symlink that a checkout without symlink support holds as a line of text
    exempt = {"conf.py", "_version.py", "versioneer.py"}
    missing = []
    candidates = list((ROOT / "src").rglob("*.py")) + list((ROOT / ".github").rglob("*.py")) + [ROOT / "setup.py"]
    for path in candidates:
        if path.is_symlink() or path.name in exempt:
            continue
        text = path.read_text(encoding="utf-8")
        if len(text.splitlines()) >= 3 and "(AGPL-3.0-or-later)" not in text:
            missing.append(str(path.relative_to(ROOT)))
    assert not missing, f"no AGPL-3.0-or-later header in: {missing}"

def test_the_readme_says_what_the_installation_needs():
    # the installer refuses Windows, and the README says where to start and what to do when it goes wrong
    assert 'platform.system() == "Windows"' in read("src/_build_utils.py")
    readme = read("README.md")
    assert "Windows is not supported" in readme
    assert "pip install ananke" in readme                    # from PyPI first
    # a package that is installed without its C++ programs is not built again unless pip is told to reinstall it
    assert "pip install --no-cache-dir --force-reinstall ananke\n" in readme

def test_the_links_of_the_readme_resolve_from_the_home_page_of_the_documentation():
    # the home page of the documentation includes the README (docs/source/index.md): a link without a scheme is read from
    # docs/source and not from the root of the repository, and an anchor of the README is not one of the page that
    # includes it, so that the build warns of both, and fails. The README has relative links, which GitHub follows, and the
    # hook of conf.py makes them absolute where it includes it (src/_readme_links.py, tested in test_readme_links.py): it is
    # the README as the home page has it that is read here
    from .. import __metadata__ as metadata
    from .. import _readme_links
    for link in re.findall(r"\]\(([^)\s]+)\)", _readme_links.translated_readme(ROOT, metadata.__url__, image_class="dark-light")):
        assert ":" in link, f"the README has the link {link}, without a scheme, which the home page of the documentation cannot follow"

def test_the_documentation_is_built_from_the_readme_and_not_from_a_copy_of_it():
    # a text is said in one place: the home page includes the README. An include that fails only warns, and the page would
    # be published empty: this is what notices.
    docs = ROOT / "docs" / "source"
    index = (docs / "index.md").read_text(encoding="utf-8")
    included = re.search(r"^```\{include\} (\S+)", index, flags=re.MULTILINE)
    assert included, "docs/source/index.md does not include anything"
    assert (docs / included.group(1)).resolve() == (ROOT / "README.md").resolve(), (
        f"docs/source/index.md includes {included.group(1)}, and not the README")
    # there is one master document, and no page that is, or copies parts of, the README
    for name in ("index.rst", "index_toc.py", "installation.rst", "intro.rst", "README.md"):
        assert not (docs / name).exists(), f"docs/source/{name} would say again what the README says"
    # what the table of contents lists is there
    for name in re.findall(r"^([\w./-]+\.(?:rst|md|ipynb))$", index, flags=re.MULTILINE):
        assert (docs / name).is_file(), f"{name} is in the table of contents of the documentation, and is not there"

def test_the_readme_explains_the_age_windows_with_the_three_figures_that_the_documentation_has_of_them():
    readme = read("README.md")
    assert "\n### Age windows\n" in readme.split("\n## What's under the hood\n")[1].split("\n## Project genesis\n")[0]
    pattern = r"\]\(docs/source/_static/(age_windows_\w+\.svg)\)"
    shown = set(re.findall(pattern, readme))
    assert shown == {path.name for path in (ROOT / "docs" / "source" / "_static").glob("age_windows_*.svg")}
    section = readme.split("### Age windows")[1].split("\n### ")[0]
    for key in ("edges", "nodes", "kind", "reach", "width", "epsilon", "scale", "k_params", "structures", "field", "mask",
                "age_window"):
        assert f"`{key}`" in section, key


def test_the_readme_says_that_the_edges_and_the_nodes_are_given_one_or_the_other_and_not_the_reverse_of_each_other():
    section = read("README.md").split("### Age windows")[1].split("\n### ")[0]
    assert "(the two cannot be given together)" in section
    assert "not the reverse of `edges`" in section and "only when the bins have equal widths" in section
    for name in ("edges", "uneven", "nodes"):                    # (each figure is shown in the README, as an image and not as a link)
        assert re.search(rf"!\[[^\]]+\]\([^)]*age_windows_{name}\.svg\)", section), name


def test_the_figures_of_the_readme_that_come_from_this_repository_exist_and_are_well_formed():
    # the README shows them by their path in the repository, which GitHub follows; PyPI and the documentation, which copy the README
    # elsewhere, get the translation of src/_readme_links.py (test_readme_links.py)
    for path in re.findall(r"!\[[^\]]+\]\((docs/[^)\s]+)\)", read("README.md")):
        assert (ROOT / path).is_file(), f"the README shows {path}, which is not in the repository"
        if path.endswith(".svg"):
            xml.etree.ElementTree.parse(ROOT / path)   # raises when the file is not well-formed


def test_the_readme_explains_the_extinction_with_the_four_figures_that_the_documentation_has_of_it():
    readme = read("README.md")
    assert "\n### Extinction\n" in readme.split("\n## What's under the hood\n")[1].split("\n## Project genesis\n")[0]
    section = readme.split("\n### Extinction\n")[1].split("\n### ")[0]
    pattern = r"\]\(docs/source/_static/(extinction_\w+\.svg)\)"
    assert set(re.findall(pattern, section)) == {path.name for path in (ROOT / "docs" / "source" / "_static").glob("extinction_*.svg")}
    for name in ("chain", "particles", "sightlines", "universal_law"):        # (each figure is shown in the README, as an image and not as a link)
        assert re.search(rf"!\[[^\]]+\]\([^)]*extinction_{name}\.svg\)", section), name
        assert re.search(rf"extinction_{name}\.svg\)\n\n\*[^\n]+\*\n", section), f"{name} has no caption"
    assert "`Ananke.display_extinction_docs()`" in section


FIGURES = sorted((ROOT / "docs" / "source" / "_static").glob("*.svg"))


def test_the_figures_of_the_documentation_are_the_schematic_and_those_of_the_age_windows_the_errors_the_extinction_the_kernels_the_magnitudes_the_stars_and_the_observer():
    assert [path.name for path in FIGURES] == ["age_windows_edges.svg", "age_windows_nodes.svg", "age_windows_uneven.svg",
                                               "error_model.svg", "extinction_chain.svg", "extinction_particles.svg",
                                               "extinction_sightlines.svg", "extinction_universal_law.svg", "kernels_estimation.svg",
                                               "magnitude_anatomy.svg", "observer_frames.svg", "pipeline.svg",
                                               "stars_galaxia.svg"]


@pytest.mark.parametrize("figure", FIGURES, ids=lambda path: path.name)
def test_a_figure_has_a_viewbox_and_no_size_so_that_it_takes_the_width_of_the_page_it_is_shown_in(figure):
    # with a width and a height an image is shown at that size, which is narrower than the page of the README and of the
    # documentation; with the viewBox alone it has its proportions and no size, and the page gives it its width
    root = xml.etree.ElementTree.parse(figure).getroot()
    assert root.get("viewBox") and len(root.get("viewBox").split()) == 4, f"{figure.name} has no viewBox"
    assert root.get("width") is None and root.get("height") is None, f"{figure.name} has a fixed size, that it should not have"


@pytest.mark.parametrize("figure", FIGURES, ids=lambda path: path.name)
def test_a_figure_has_a_dark_mode_for_every_color_it_sets(figure):
    # the figure follows the color mode of the reader, so a color rule added for the light mode needs its twin in the dark one
    css = re.search(r"<style>(.*?)</style>", figure.read_text(encoding="utf-8"), flags=re.S).group(1)
    light, _, dark = css.partition("@media")
    assert "prefers-color-scheme:dark" in dark.replace(" ", ""), "the schematic has no dark mode"

    def colored(block):
        rules = re.findall(r"([^{}@]+)\{([^{}]*)\}", block)
        return {selector.strip() for selector, body in rules if re.search(r"(?:^|;)(?:fill|stroke):(?!none)", body)}

    missing = colored(light) - colored(dark)
    assert not missing, f"colors set for the light mode without a dark twin: {sorted(missing)}"


def test_the_coverage_is_measured_on_the_package_and_reported_by_ci_on_one_python():
    # a source that is not the package, or that is not there, would report a coverage of nothing
    section = re.search(r"\[tool\.coverage\.run\](.*?)(?=\n\[|\Z)", read("pyproject.toml"), flags=re.S).group(1)
    assert re.search(r"^branch = true$", section, flags=re.M), "the coverage is not measured by branch"
    sources = re.findall(r'"([^"]+)"', re.search(r"^source = \[(.*?)\]", section, flags=re.M | re.S).group(1))
    assert sources == ["src/ananke"], sources
    assert all((ROOT / source).is_dir() for source in sources)
    report = re.search(r"\[tool\.coverage\.report\](.*?)(?=\n\[|\Z)", read("pyproject.toml"), flags=re.S).group(1)
    assert "if __name__ == .__main__.:" in report, "the footer of the modules is counted against the coverage"
    ci = read(".github/workflows/ci.yml")
    assert ci.count("pytest src --cov") == 1 and ci.count("python -m coverage report") == 1, "CI reports the coverage once"
    assert "matrix.python-version == '3.12'" in ci
    # the floor is in the settings of the coverage, and the report of CI enforces it, so that the table is in the summary
    floor = re.search(r"^fail_under = (\d+)$", report, flags=re.M)
    assert floor and 1 <= int(floor.group(1)) <= 100, "there is no floor of the coverage"
    assert "pytest src --cov --cov-fail-under=0" in ci, "pytest, and not the report, enforces the floor"
    assert not re.search(r"coverage report[^\n]*--fail-under", ci), "the report of CI has a floor of its own"
    assert f"{floor.group(1)}%" in read("CONTRIBUTING.md"), "the guide does not say what the floor is"


def test_pytest_is_strict_about_expected_failures_markers_and_settings():
    # a known bug is recorded as an expected failure, and the run has to fail when the fix makes it pass
    section = re.search(r"\[tool\.pytest\.ini_options\](.*?)(?=\n\[|\Z)", read("pyproject.toml"), flags=re.S).group(1)
    assert re.search(r"^xfail_strict = true$", section, flags=re.M), "an expected failure that passes does not fail the run"
    assert "--strict-markers" in section and "--strict-config" in section


def test_editorconfig_asks_of_json_files_the_indent_that_zenodo_json_has():
    # the one JSON file of the repository: what .editorconfig asks of JSON (its default, unless a section for JSON says
    # otherwise) is what the file is written with
    indent = min(len(line) - len(line.lstrip(" ")) for line in read(".zenodo.json").splitlines() if line.startswith(" "))
    sections = re.findall(r"^\[([^\]]+)\]\n((?:(?!\[).*\n)*)", read(".editorconfig"), flags=re.MULTILINE)
    asked = None
    for header, body in sections:
        size = re.search(r"^indent_size = (\d+)", body, flags=re.MULTILINE)
        if size and (header == "*" or "json" in header):
            asked = int(size.group(1))
    assert asked == indent


def test_setup_makes_the_long_description_after_it_has_checked_the_submodules_and_checks_them_once():
    # the links of the README to the two siblings are put on the commit that each is at, which is read from their folders. An sdist does not hold
    # them and check_submodules (which append_install_requires_with_submodules starts with) clones them, so that the long description has to be
    # made after that call, or the wheel that is built from the sdist gets the links as they are in the README, not pinned
    tree = ast.parse(read("setup.py"))

    def calls(node, name):
        return [n for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == name]

    def assigned(name):
        return [i for i, node in enumerate(tree.body) if isinstance(node, ast.Assign) and [t.id for t in node.targets if isinstance(t, ast.Name)] == [name]]

    checked, made = assigned("install_requires"), assigned("long_description")
    assert len(checked) == 1 and len(made) == 1 and checked[0] < made[0]
    assert len(calls(tree.body[checked[0]], "append_install_requires_with_submodules")) == 1
    setup_calls = [node for node in tree.body if isinstance(node, ast.Expr) and calls(node, "setup")]
    assert len(setup_calls) == 1
    keywords = {keyword.arg: keyword.value for keyword in setup_calls[0].value.keywords}
    assert isinstance(keywords["install_requires"], ast.Name) and keywords["install_requires"].id == "install_requires"
    assert isinstance(keywords["long_description"], ast.Name) and keywords["long_description"].id == "long_description"
    assert not calls(setup_calls[0], "append_install_requires_with_submodules"), "the submodules are checked once, before"


def test_the_requirements_of_the_package_are_in_a_file_that_setup_reads_and_that_the_sdist_holds():
    # the wheel is built from the sdist, so that a requirements file that the sdist does not hold fails the build of the wheel
    tree = ast.parse(read("setup.py"))
    requirements = [node for node in tree.body if isinstance(node, ast.Assign) and [t.id for t in node.targets if isinstance(t, ast.Name)] == ["install_requires"]]
    assert len(requirements) == 1
    call = requirements[0].value
    assert isinstance(call, ast.Call) and getattr(call.func, "id", "") == "append_install_requires_with_submodules"
    readers = [node for node in ast.walk(call) if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "read_requirements"]
    assert len(readers) == 1 and "requirements.txt" in ast.dump(readers[0]), "the requirements are read from the file, and not written in a list"
    assert not [node for node in ast.walk(call) if isinstance(node, ast.List)], "no list of requirements in setup.py"
    assert re.search(r"^include requirements\.txt$", read("MANIFEST.in"), flags=re.MULTILINE), "the sdist does not hold the requirements"
    assert '"requirements.txt"' in read(".github/scripts/check_dist.py"), "the check of the sdist does not ask for the requirements"
    assert (ROOT / "requirements.txt").is_file()


def test_the_requirements_file_is_one_that_the_reader_takes_with_each_package_once_and_the_names_of_pypi():
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name
    from .. import _build_utils
    requirements = _build_utils.read_requirements(ROOT / "requirements.txt")
    parsed = [Requirement(text) for text in requirements]
    assert requirements and all(item.specifier for item in parsed), "each requirement has bounds"
    assert {canonicalize_name(item.name) for item in parsed} >= {"numpy", "scipy", "pandas", "docstring-parser", "astroquery", "opencv-python"}
