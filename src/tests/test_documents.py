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
"""
Tests that what the README, the security policy and the issue forms say agrees with the code and with the
siblings: the requirements of the build, the licenses, the citation, what the package installs and where the
links go. The tests that read a sibling read the sources that this repository pins, in the submodule folders,
and are skipped where those are empty (a clone without its submodules). Standard library only.
"""
import ast
import importlib.util
import pathlib
import re

import pytest

from .utils import allowed_pythons, supported_pythons

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("release_meta", ROOT / ".github" / "scripts" / "release_meta.py")
release_meta = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_meta)
SIBLINGS = {"py-EnBiD-ananke": "EnBiD", "py-Galaxia-ananke": "Galaxia"}


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def sibling(name, path):
    """The text of a file of a sibling at the commit that this repository pins, or skip the test."""
    file = ROOT / name / path
    if not file.is_file():
        pytest.skip(f"{name} is not checked out: its submodule folder has no {path}")
    return file.read_text(encoding="utf-8")


def version(text):
    return tuple(int(part) for part in text.split("."))


def section(text, heading):
    """A section of a Markdown text, up to the next heading of the same level or of a higher one."""
    level = re.match(r"#+", heading).group(0)
    match = re.search(rf"^{re.escape(heading)}\n(.*?)(?=^#{{1,{len(level)}}} |\Z)", text, flags=re.MULTILINE | re.DOTALL)
    assert match, f"no section '{heading}'"
    return match.group(1)


# -- the requirements of the build -------------------------------------------------------

def test_the_readme_asks_for_the_make_and_the_gpp_that_the_stricter_of_the_two_builds_asks_for():
    needed = {"MAKE": [], "GPP": []}
    for name in SIBLINGS:
        build = sibling(name, "src/_build_utils.py")
        for tool in needed:
            found = re.search(rf'^MIN_{tool}_VERSION = Version\("([0-9.]+)"\)', build, flags=re.MULTILINE)
            assert found, f"{name} does not say which version of {tool} it needs"
            needed[tool].append(version(found.group(1)))
    said = re.search(r"GNU make \(([0-9.]+) or later\) and g\+\+ \(([0-9.]+) or later\)", read("README.md"))
    assert said, "the README does not say which versions of make and g++ it needs"
    assert (version(said.group(1)), version(said.group(2))) == (max(needed["MAKE"]), max(needed["GPP"]))

def test_the_readme_asks_for_tar_because_the_build_of_enbid_runs_it():
    build = sibling("py-EnBiD-ananke", "src/_build_utils.py")
    assert 'get_version_of_command("tar")' in build and "'tar'" in build, "EnBiD no longer runs tar"
    requirements = section(read("README.md"), "### Requirements")
    assert re.search(r"git and `tar`", requirements)

def test_the_readme_gives_the_disk_space_that_the_readme_of_galaxia_gives():
    # what Galaxia-ananke takes is Galaxia's to say: this repository repeats it
    galaxia = re.search(r"about ([0-9.]+ GB)|([0-9.]+ GB) at the time of writing", sibling("py-Galaxia-ananke", "README.md"))
    assert galaxia, "the README of Galaxia no longer gives the size of its backend"
    here = re.search(r"about ([0-9.]+ GB)", read("README.md"))
    assert here and here.group(1) == (galaxia.group(1) or galaxia.group(2))

# -- the licenses ------------------------------------------------------------------------

@pytest.mark.parametrize("name", SIBLINGS)
def test_the_readme_says_the_license_that_each_sibling_has(name):
    metadata = sibling(name, f"src/{name.replace('py-', '').replace('-ananke', '').lower()}_ananke/__metadata__.py")
    license_ = re.search(r'^__license__ = "([^"]+)"', metadata, flags=re.MULTILINE).group(1)
    sentence = re.search(rf"`{re.escape(name)}`\]\([^)]*\) is under ([^.]*?(?:\.[0-9])?[^.]*?)(?:[,.](?: and|\s|$)|$)",
                         section(read("README.md"), "## License").replace("\n", " "))
    assert sentence, f"the License of the README does not say under what license {name} is"
    said = sentence.group(1)
    assert ("Affero" in license_ or "AGPL" in license_) == ("AGPL" in said or "Affero" in said)
    assert re.search(r"v(\d)", license_).group(1) == re.search(r"v(\d)", said).group(1)
    assert "or later" in said and "or later" in license_


# -- the citation ------------------------------------------------------------------------

def bibtex_fields(entry):
    """The key and the fields of a BibTeX entry, with the white space of each value made single."""
    key = re.match(r"\s*@ARTICLE\{([^,]+),", entry).group(1)
    fields, position = {}, entry.index(",") + 1
    while True:
        found = re.compile(r"\s*(\w+)\s*=\s*").match(entry, position)
        if not found:
            break
        position, start = found.end(), found.end()
        if entry[start] == "{":
            depth = 0
            for end in range(start, len(entry)):
                depth += {"{": 1, "}": -1}.get(entry[end], 0)
                if depth == 0:
                    break
            value, position = entry[start + 1:end], end + 1
        elif entry[start] == '"':
            end = entry.index('"', start + 1)
            value, position = entry[start + 1:end], end + 1
        else:
            end = re.compile(r"[,\s}]").search(entry, start).start()
            value, position = entry[start:end], end
        fields[found.group(1)] = " ".join(value.split())
        position = re.compile(r"\s*,?").match(entry, position).end()
    return key, fields

def bibtex_of_the_metadata():
    for node in ast.parse(read("src/ananke/__metadata__.py")).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "__bibtex__":
            return next(part.value for part in ast.walk(node.value) if isinstance(part, ast.Constant) and "@ARTICLE" in part.value)
    raise AssertionError("__metadata__.py has no __bibtex__")

def surnames(author):
    return re.findall(r"\{([^{}\\]+)\}, ", author)

def test_the_bibtex_entry_of_the_readme_is_the_one_of_the_metadata_apart_from_how_the_authors_are_written():
    # the README gives the entry as ADS lists it today (the first name of each author as it is in the article), the
    # metadata as ADS listed it earlier (with initials, and the address of ADS before SciX): the article is the same
    block = re.search(r"```text\n(@ARTICLE.*?)\n```", read("README.md"), flags=re.DOTALL)
    assert block, "the README has no BibTeX entry"
    key, readme = bibtex_fields(block.group(1))
    metadata_key, metadata = bibtex_fields(bibtex_of_the_metadata())
    assert key == metadata_key == "2024JOSS....9.6234T"
    assert set(readme) == set(metadata)
    different = {name for name in readme if readme[name] != metadata[name]}
    assert different <= {"author", "adsurl"}, f"the README and the metadata disagree on the article: {sorted(different)}"
    assert surnames(readme["author"]) == surnames(metadata["author"]) and len(surnames(readme["author"])) == 7
    assert readme["doi"] == "10.21105/joss.06234" and readme["doi"] in read("CITATION.cff")

def test_the_bibtex_parser_reads_nested_braces_quotes_and_bare_values():
    key, fields = bibtex_fields('@ARTICLE{k,\n   author = {{A}, B and\n {C}, D},\n title = "{T u}",\n year = 2024,\n doi = {x}\n}')
    assert key == "k"
    assert fields == {"author": "{A}, B and {C}, D", "title": "{T u}", "year": "2024", "doi": "x"}


# -- what the package installs -----------------------------------------------------------

def test_the_readme_says_that_the_package_does_not_install_jupyter_and_it_does_not():
    assert "which `py-ananke` does not install" in " ".join(read("README.md").split())
    jupyter = re.compile(r"jupyter|notebook|ipykernel|ipython|nbformat|nbconvert", flags=re.IGNORECASE)
    setup = ast.parse(read("setup.py"))
    requirements = [node.value for node in ast.walk(setup) if isinstance(node, ast.Constant) and isinstance(node.value, str)
                    and re.match(r"[A-Za-z0-9_.-]+\s*([<>=!~]|$)", node.value)]
    assert requirements, "setup.py no longer lists requirements the way this test reads them"
    assert not [name for name in requirements if jupyter.search(name)], "the package installs something of Jupyter"
    for path in sorted((ROOT / "src" / "ananke").rglob("*.py")):
        imports = [name for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(node, (ast.Import, ast.ImportFrom))
                   for name in ([alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""])]
        assert not [name for name in imports if jupyter.match(name)], f"{path.name} imports {imports}: the package uses Jupyter"
    # and neither does a sibling
    for name in SIBLINGS:
        setup = ROOT / name / "setup.py"
        if setup.is_file():
            assert not jupyter.search(setup.read_text(encoding="utf-8")), f"{name} requires something of Jupyter"


# -- where the documents send the reader ------------------------------------------------

def test_the_documents_send_only_to_files_of_the_repository_that_exist_on_the_branch_they_name():
    repository = re.search(r'^__url__ = "([^"]+)"', read("src/ananke/__metadata__.py"), flags=re.MULTILINE).group(1)
    documents = ["README.md", "CONTRIBUTING.md", "RELEASING.md", "SECURITY.md", "CODE_OF_CONDUCT.md", "CHANGELOG.md"]
    missing = []
    for document in documents:
        for path in re.findall(rf"{re.escape(repository)}/(?:blob|tree)/(?:main|develop)/([^)\s#\"'>]+)", read(document)):
            if not (ROOT / path.rstrip("/")).exists():
                missing.append(f"{document}: {path}")
    assert not missing, missing

def test_the_contact_links_of_the_issue_forms_go_to_this_repository_and_to_its_siblings():
    repository = re.search(r'^__url__ = "([^"]+)"', read("src/ananke/__metadata__.py"), flags=re.MULTILINE).group(1)
    links = re.findall(r"^\s+url: (\S+)$", read(".github/ISSUE_TEMPLATE/config.yml"), flags=re.MULTILINE)
    siblings_urls = re.findall(r"^\s+url = \.\./\.\./(\S+?)\.git$", read(".gitmodules"), flags=re.MULTILINE)
    assert sorted(links) == sorted([f"{repository}/security/advisories/new"] +
                                   [f"https://github.com/{path}/issues" for path in siblings_urls])
    assert len(siblings_urls) == 2

@pytest.mark.parametrize("form", ["bug_report", "feature_request"])
def test_the_issue_forms_are_forms(form):
    text = read(f".github/ISSUE_TEMPLATE/{form}.yml")
    assert re.search(r"^name: \S", text, flags=re.MULTILINE) and re.search(r"^description: \S", text, flags=re.MULTILINE)
    assert re.search(r"^body:\n  - type: ", text, flags=re.MULTILINE)
    assert "required: true" in text

def test_the_security_policy_and_the_code_of_conduct_give_the_same_address():
    # the documents of governance have one address to write to (the package metadata has another one, as contact of the
    # authors)
    addresses = {document: set(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", read(document)))
                 for document in ("SECURITY.md", "CODE_OF_CONDUCT.md")}
    assert all(len(found) == 1 for found in addresses.values()), addresses
    assert addresses["SECURITY.md"] == addresses["CODE_OF_CONDUCT.md"]

def test_the_security_policy_names_the_two_submodules_that_the_repository_has():
    names = set(re.findall(r"^\s+path = (\S+)$", read(".gitmodules"), flags=re.MULTILINE))
    assert names == set(SIBLINGS)
    for name in names:
        assert name in " ".join(read("SECURITY.md").split())


# -- the versioning ----------------------------------------------------------------------

def header_of_the_changelog():
    return " ".join(read("CHANGELOG.md").split("\n## [Unreleased]", 1)[0].split())

def versioning_of_the_contributing_guide():
    return " ".join(section(read("CONTRIBUTING.md"), "## Versioning").split())

def test_no_document_says_any_more_that_the_package_is_in_initial_development_or_that_its_major_number_is_0():
    stale = ("initial development", "as far as `0.x` allows", "While the major number is 0", "major number is still",
             "anything may change between minor versions")
    texts = {name: " ".join(read(name).split()) for name in ("README.md", "CONTRIBUTING.md", "RELEASING.md", "SECURITY.md",
                                                           "CODE_OF_CONDUCT.md")}
    texts["the header of CHANGELOG.md"] = header_of_the_changelog()
    found = [(name, phrase) for name, text in texts.items() for phrase in stale if phrase in text]
    assert not found, found

def test_the_changelog_and_the_contributing_guide_say_the_same_about_the_versions_from_1_0_0_on():
    for name, text in (("CHANGELOG.md", header_of_the_changelog()), ("CONTRIBUTING.md", versioning_of_the_contributing_guide())):
        assert "[Semantic Versioning](https://semver.org/)" in text, name
        assert "since `1.0.0`" in text, name
        assert "new major version" in text, name
        assert re.search(r"Before (it|`1\.0\.0`) the major number was `0`", text), name
        assert "minor version could change the interface" in text, name

def test_the_tags_that_the_contributing_guide_gives_as_examples_are_tags_that_the_workflow_accepts():
    guide = versioning_of_the_contributing_guide()
    tags = re.findall(r"`(v[0-9][^`]*)`", guide)
    assert tags[0] == "v1.0.0", "the guide no longer gives the tag of a release first"
    kinds = {tag: release_meta.classify(tag)[0] for tag in tags}
    assert kinds == {"v1.0.0": "release", "v1.0.0a1": "prerelease", "v1.0.0b1": "prerelease", "v1.0.0rc0": "prerelease",
                     "v1.0.0.dev1": "dev"}

def test_the_security_policy_supports_the_latest_release_only():
    policy = " ".join(section(read("SECURITY.md"), "## Supported versions").split())
    assert policy == "Security fixes go into the latest release only."


# -- the summary of the first stable release ---------------------------------------------

def notes_of_the_first_stable_release():
    """The section [1.0.0]: what [Unreleased] held until the release, and the notes of the release."""
    return release_meta.release_section("1.0.0", read("CHANGELOG.md"))

def newest_notes():
    """The text of the newest section of the changelog that has entries: [Unreleased], or the release that has just been made
    when [Unreleased] has none yet."""
    for section in re.findall(r"^## \[[^\]]+\][^\n]*\n(.*?)(?=^## |^\[Unreleased\]:)", read("CHANGELOG.md"), flags=re.MULTILINE | re.DOTALL):
        if section.strip():
            return section
    raise AssertionError("no section of the changelog has any entry")

def summary_of_the_release():
    """What stands under `## [1.0.0]` before its first group of entries: the summary of the release."""
    return notes_of_the_first_stable_release().split("\n### ", 1)[0]

def test_the_section_of_the_first_stable_release_opens_with_its_summary():
    summary = " ".join(summary_of_the_release().split())
    assert summary.startswith("The first stable release: its interface is stable from here on, Semantic Versioning applies")
    assert "a change that breaks it will be a new major version" in summary
    assert "What a user gets:" in summary and "What breaks for a user of 0.6.0" in summary
    assert notes_of_the_first_stable_release().count("\n### Added\n") == 1

def test_the_readme_says_that_a_run_asks_the_svo_service_and_works_without_the_network():
    requirements = read("README.md").split("\n### Requirements\n", 1)[1].split("\n### ", 1)[0]
    requirements = " ".join(requirements.split())
    assert "Galaxia asks the SVO filter profile service, once for each photometric system" in requirements
    assert "Without the network the run still works, with a warning" in requirements
    assert "network access, git and `tar`" in requirements, "the installation needs the network too"

def test_the_summary_gives_the_pythons_that_the_release_supported():
    # (what 1.0.0 supported: a later release that supports more says so in its own section, and the test of the range below
    # holds the newest notes to the range of setup.py)
    assert "Python 3.9 to 3.14;" in " ".join(summary_of_the_release().split())

def test_what_the_summary_says_breaks_is_told_under_changed_or_removed():
    summary = " ".join(summary_of_the_release().split())
    breaks = summary.split("What breaks for a user of 0.6.0", 1)[1]
    names = set(re.findall(r"`([^`]+)`", breaks)) - {"True"}
    assert len(names) >= 10, "the paragraph no longer names what breaks"
    told = notes_of_the_first_stable_release().split("\n### Changed\n", 1)[1].split("\n### Fixed\n", 1)[0]
    assert not [name for name in sorted(names) if name not in told], "the summary names what the entries below do not tell"

def test_the_notes_of_the_release_are_its_dated_section_and_start_with_the_summary():
    # RELEASING.md, step 2: `## [Unreleased]` became `## [1.0.0] - YYYY-MM-DD`, and the notes of the release are its section
    notes = notes_of_the_first_stable_release()
    assert notes.startswith("The first stable release") and "What breaks for a user of 0.6.0" in notes
    assert re.search(r"^## \[1\.0\.0\] - 2026-12-14$", read("CHANGELOG.md"), flags=re.MULTILINE)

def test_the_newest_notes_give_no_python_range_but_the_one_of_setup_py():
    # the entries of a release say what it is, not the steps that were taken to get there: a range that an earlier step
    # had would be wrong for whoever reads the section as the notes of the release (at a release [Unreleased] is empty
    # for a while, and the notes are those of the release; they have to give the range as long as no later entry does)
    first, last = supported_pythons()
    text = " ".join(newest_notes().split())
    assert set(re.findall(r"Python 3\.\d+ to 3\.\d+", text)) <= {f"Python 3.{first} to 3.{last}"}
    assert set(re.findall(r"`python_requires` is `([^`]+)`", text)) <= {f">=3.{first},<3.{allowed_pythons()[1] + 1}"}
