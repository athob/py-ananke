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
Tests that RELEASING.md says what the CD workflow does: the tags it lists are classified the way
it says, the jobs it lists are the jobs of cd.yml in that order, and the publishing is the one it
describes. A release is not the moment to find out that the checklist was written for another
workflow. Standard library only.
"""
import importlib.util
import json
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("release_meta", ROOT / ".github" / "scripts" / "release_meta.py")
release_meta = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_meta)

KINDS = {"release": "release", "pre-release": "prerelease", "development": "dev"}
JOBS = {   # what RELEASING.md calls each job of cd.yml
    "Classify the tag": "meta",
    "Build": "build",
    "Pins": "pins",
    "TestPyPI": "publish-to-testpypi",
    "PyPI": "publish-to-pypi",
    "GitHub release": "github-release",
}


def releasing():
    return (ROOT / "RELEASING.md").read_text(encoding="utf-8")


def section(heading, text=None):
    """The text of a second-level section, up to the next one."""
    text = releasing() if text is None else text
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, flags=re.MULTILINE | re.DOTALL)
    assert match, f"RELEASING.md has no '## {heading}' section"
    return match.group(1)


def cd_jobs():
    """The jobs of cd.yml, by name, in order, as their text."""
    text = (ROOT / ".github" / "workflows" / "cd.yml").read_text(encoding="utf-8")
    found = re.findall(r"^  ([a-z][\w-]*):\s*\n(.*?)(?=^  [a-z][\w-]*:\s*\n|\Z)",
                       text.split("\njobs:\n", 1)[1], flags=re.MULTILINE | re.DOTALL)
    return dict(found)


def needs(job):
    return re.findall(r"^    - (\S+)\s*$", job, flags=re.MULTILINE) + \
        re.findall(r"^    needs:\s*(\w[\w-]*)\s*$", job, flags=re.MULTILINE)


def table(text):
    """The rows of the first Markdown table of a text, as lists of cells, without its header."""
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in text.splitlines() if line.startswith("|")]
    return rows[2:]


def tags_of(cell):
    return re.findall(r"`(v[^`]+)`", cell)


def published_to(kind):
    """Where cd.yml publishes a tag of this kind: the publishing jobs whose condition lets it through."""
    jobs = cd_jobs()
    reached = []
    for name, destination in (("publish-to-testpypi", "TestPyPI"), ("publish-to-pypi", "PyPI"),
                              ("github-release", "GitHub release")):
        condition = re.search(r"^    if:(.*)$", jobs[name], flags=re.MULTILINE).group(1)
        kinds = re.findall(r"needs\.meta\.outputs\.kind == '(\w+)'", condition)
        if not kinds or kind in kinds:
            reached.append(destination)
    return reached


def numbered_jobs():
    """The jobs that RELEASING.md numbers after the steps, by the name it gives them in bold."""
    text = section("Steps").split("The workflow then runs these jobs", 1)[1]
    return [re.findall(r"\*\*([^*]+)\*\*", item) for item in re.findall(r"^\d+\. (.*?)(?=^\d+\. |\Z)", text,
                                                                       flags=re.MULTILINE | re.DOTALL)]


# -- the tags ----------------------------------------------------------------------------

def test_the_table_of_tags_has_the_three_kinds_and_each_has_tags():
    rows = table(section("Which tag"))
    assert [row[1] for row in rows] == ["release", "pre-release", "development"]
    assert all(tags_of(row[0]) for row in rows)

def test_every_tag_of_the_table_is_classified_as_the_kind_it_is_listed_under():
    wrong = []
    for tag_cell, kind, _ in table(section("Which tag")):
        for tag in tags_of(tag_cell):
            found, version = release_meta.classify(tag)
            if found != KINDS[kind]:
                wrong.append(f"{tag}: {kind} in RELEASING.md, {found} for the script")
            assert version == tag[1:]
    assert not wrong, wrong

def test_the_tags_that_the_document_says_are_refused_are_refused():
    refused = re.search(r"Anything else \((.*?)\) is refused", " ".join(section("Which tag").split()))
    assert refused, "RELEASING.md no longer lists tags that are refused"
    tags = tags_of(refused.group(1))
    assert tags
    for tag in tags:
        with pytest.raises(release_meta.ReleaseError):
            release_meta.classify(tag)

def test_every_tag_that_the_document_writes_is_one_that_the_workflow_accepts():
    text = releasing()
    refused = set(tags_of(re.search(r"Anything else \((.*?)\) is refused", " ".join(text.split())).group(1)))
    written = set(re.findall(r"`(v[0-9][^`\s]*)`", text)) - refused
    assert written
    for tag in written:
        release_meta.classify(tag)   # raises for a tag that would be refused

def test_the_tag_that_the_rehearsal_installs_is_the_one_it_pushes():
    steps = section("Steps")
    rehearsal = re.search(r"pre-release, `(v[^`]+)`", steps)
    installed = re.search(r"ananke==(\S+)", steps)
    assert rehearsal and installed
    assert release_meta.classify(rehearsal.group(1)) == ("prerelease", installed.group(1))

def test_the_release_that_the_steps_tag_is_the_version_that_the_changelog_step_renames():
    steps = section("Steps")
    heading = re.search(r"`## \[([^\]]+)\] - YYYY-MM-DD`", steps)
    tag = re.search(r"git tag (v\S+)", steps)
    pushed = re.search(r"git push origin (v\S+)", steps)
    merged = re.search(r"git merge --ff-only (v\S+)", steps)
    assert heading and tag and pushed and merged
    assert tag.group(1) == pushed.group(1) == merged.group(1) == f"v{heading.group(1)}"
    assert release_meta.classify(tag.group(1)) == ("release", heading.group(1))

def test_the_heading_that_the_steps_ask_for_is_the_one_that_a_release_needs(tmp_path):
    # `## [1.0.0] - YYYY-MM-DD` with a real date passes the first job; the placeholder does not
    version = re.search(r"`## \[([^\]]+)\] - YYYY-MM-DD`", section("Steps")).group(1)
    changelog = tmp_path / "CHANGELOG.md"
    for heading, passes in ((f"## [{version}] - 2026-01-01", True), (f"## [{version}] - YYYY-MM-DD", False),
                            (f"## [{version}]", False)):
        changelog.write_text(f"# Changelog\n\n## [Unreleased]\n\n{heading}\n\n- something\n", encoding="utf-8")
        code = release_meta.main(["check", f"v{version}", "--changelog", str(changelog)])
        assert (code == 0) is passes, heading

def test_only_a_release_needs_its_changelog_section(tmp_path):
    # "for a release CHANGELOG.md has to have its dated section": a pre-release and a development tag do without
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text("# Changelog\n\n## [Unreleased]\n\n- something\n", encoding="utf-8")
    for tag, code in (("v1.0.0", 1), ("v1.0.0.post1", 1), ("v1.0.0rc0", 0), ("v1.0.0.dev0", 0)):
        assert release_meta.main(["check", tag, "--changelog", str(changelog)]) == code, tag

# -- where each kind goes ----------------------------------------------------------------

def test_each_kind_is_published_where_the_table_says():
    for tag_cell, kind, destinations in table(section("Which tag")):
        said = {name for name, pattern in (("TestPyPI", r"TestPyPI"), ("PyPI", r"(?<!Test)PyPI"),
                                           ("GitHub release", r"GitHub release")) if re.search(pattern, destinations)}
        assert said == set(published_to(KINDS[kind])), f"{kind}: RELEASING.md says {sorted(said)}, cd.yml publishes to {published_to(KINDS[kind])}"

def test_only_a_pre_release_is_said_to_wait_for_ci_and_only_it_does():
    waits = re.search(r"- name: Wait for CI workflow to succeed\n\s*if:(.*)", cd_jobs()["build"]).group(1)
    for _, kind, destinations in table(section("Which tag")):
        said = "CI" in destinations
        assert said == (f"== '{KINDS[kind]}'" in waits), f"{kind}: the wait for CI"

def test_the_kinds_for_which_the_pins_check_fails_are_the_ones_that_the_second_table_says():
    # check_pins.py makes a mistake an error for a release and a pre-release only
    text = section("What is published").split("What is an error depends on the kind of tag:", 1)[1]
    said = {KINDS[row[0]] for row in table(text) if row[2].startswith("yes")}
    assert len(table(text)) == 3 and said == {"release", "prerelease"}
    pins = (ROOT / ".github" / "scripts" / "check_pins.py").read_text(encoding="utf-8")
    enforced = re.search(r"enforce = args\.kind in \(([^)]*)\)", pins)
    assert enforced and set(re.findall(r'"(\w+)"', enforced.group(1))) == said

# -- the jobs ----------------------------------------------------------------------------

def test_the_jobs_that_the_document_numbers_are_the_jobs_of_cd_yml_in_that_order():
    numbered = [JOBS[name] for item in numbered_jobs() for name in item]
    assert numbered == list(cd_jobs()), "RELEASING.md lists jobs that are not those of cd.yml, or not in their order"

def test_every_job_waits_only_for_jobs_that_the_document_lists_before_it():
    # "a job starts only when the jobs it needs have succeeded" holds because a job does not start before those it needs
    order = list(cd_jobs())
    for name, job in cd_jobs().items():
        for needed in needs(job):
            assert order.index(needed) < order.index(name), f"{name} needs {needed}, which comes after it"

def test_the_two_publishing_jobs_do_not_wait_for_each_other_as_the_document_says():
    assert "the two publishing jobs do not wait for each other" in " ".join(section("Steps").split())
    assert "publish-to-pypi" not in needs(cd_jobs()["publish-to-testpypi"])
    assert "publish-to-testpypi" not in needs(cd_jobs()["publish-to-pypi"])

def test_the_document_names_the_workflow_file_and_the_file_exists():
    text = releasing()
    # every workflow file that it writes exists, and the trusted publisher is registered for the one that publishes
    for name in set(re.findall(r"[\w-]+\.yml", text)):
        assert (ROOT / ".github" / "workflows" / name).is_file(), f"RELEASING.md names {name}, which is not a workflow"
    publisher = re.search(r"trusted publisher .*? names the workflow file, `([^`]+)`", " ".join(text.split()))
    assert publisher and publisher.group(1) == "cd.yml"
    assert "pypa/gh-action-pypi-publish" in cd_jobs()["publish-to-pypi"]

def test_the_script_that_the_pins_job_runs_is_the_one_that_the_document_describes():
    for script, job in (("check_pins.py", "pins"), ("release_meta.py", "meta")):
        assert (ROOT / ".github" / "scripts" / script).is_file()
        assert f".github/scripts/{script}" in cd_jobs()[job]

def test_a_run_by_hand_publishes_nothing_as_the_document_says():
    text = (ROOT / ".github" / "workflows" / "cd.yml").read_text(encoding="utf-8")
    assert re.search(r"^  workflow_dispatch:", text, flags=re.MULTILINE)
    for name in ("publish-to-testpypi", "publish-to-pypi", "github-release"):
        assert "github.event_name == 'push'" in cd_jobs()[name], f"{name} could run from a run by hand"
    assert "python-package-distributions" in cd_jobs()["build"] and "python-package-distributions" in section("Trying the build")

# -- the trusted publishing --------------------------------------------------------------

def test_publishing_uses_the_environment_and_the_trusted_publishing_that_the_document_says():
    text = section("Steps")
    environment = re.search(r"through the `(\w+)` environment", text).group(1)
    for name in ("publish-to-testpypi", "publish-to-pypi"):
        job = cd_jobs()[name]
        assert re.search(rf"^      name: {environment}$", job, flags=re.MULTILINE), f"{name} is not in the {environment} environment"
        assert re.search(r"^      id-token: write", job, flags=re.MULTILINE)
    for name, job in cd_jobs().items():
        if name not in ("publish-to-testpypi", "publish-to-pypi"):
            assert "id-token" not in job and "environment:" not in job, f"{name} is not a publishing job"

def test_no_token_is_stored_or_used_for_publishing_as_the_document_says():
    workflow = (ROOT / ".github" / "workflows" / "cd.yml").read_text(encoding="utf-8")
    assert "no API token is stored anywhere" in " ".join(section("Steps").split())
    assert not re.search(r"password\s*:|PYPI_API_TOKEN|TWINE_PASSWORD|TWINE_USERNAME|__token__", workflow)
    assert set(re.findall(r"secrets\.(\w+)", workflow)) <= {"GITHUB_TOKEN"}

def test_the_zenodo_record_that_the_document_links_is_the_one_of_the_project():
    dois = set(re.findall(r"10\.5281/zenodo\.\d+", releasing()))
    cff = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    assert dois == {re.search(r"^doi: (\S+)$", cff, flags=re.MULTILINE).group(1)}
    assert json.loads((ROOT / ".zenodo.json").read_text(encoding="utf-8"))["title"]
