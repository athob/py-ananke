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
Tests of the relative links of the README (src/_readme_links.py): the README points to its images and to its own files by relative paths,
which GitHub follows inside of the repository (the branch, the tag or the pull request that is shown), and the two places that show it
without the repository, the long description of PyPI (setup.py) and the home page of the documentation (docs/source/conf.py), translate them
into absolute links on the default branch. This file is the same in the three repositories of the suite.
"""
import ast
import importlib.util
import pathlib
import re

import pytest

from .. import __metadata__ as metadata
from .. import _readme_links as links

ROOT = pathlib.Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
URL = metadata.__url__
REPOSITORY = URL.rsplit("github.com/", 1)[1]
SUBMODULES = links.submodule_addresses(ROOT, URL)
INLINE = re.compile(r"(!?)\[(?:[^\[\]]|\[[^\]]*\])*\]\(([^)\s]+(?:\([^)]*\))?[^)\s]*)(?:\s+\"[^\"]*\")?\)")


def outside_of_code(text):
    """The text of a README without its fenced blocks and its code spans."""
    text = re.sub(r"^(`{3,}|~{3,})[^\n]*\n.*?^\1[ \t]*$", "", text, flags=re.MULTILINE | re.DOTALL)
    return re.sub(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", "", text)


def targets(text):
    """The inline links and images of a README: whether it is an image, and its target."""
    return [(bool(image), target) for image, target in INLINE.findall(outside_of_code(text))]


def relative(target):
    return not (target.startswith(("#", "/")) or re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", target))


# -- the translation ---------------------------------------------------------------------------------------------------------------------

BASE = "https://github.com/athob/py-example"
RAW = "https://raw.githubusercontent.com/athob/py-example/main"


def raw(ref):
    return f"https://raw.githubusercontent.com/athob/py-example/{ref}"


SUB = {"py-sibling": "https://github.com/athob/py-sibling"}


def test_an_image_goes_to_the_raw_address_of_the_file_on_the_default_branch_or_the_ref_that_is_given():
    assert links.translate_links("![Figure](docs/source/_static/figure.svg)", BASE) == f"![Figure]({RAW}/docs/source/_static/figure.svg)"
    assert links.translate_links("![](./figure.svg?raw=true)", BASE) == f"![]({RAW}/figure.svg?raw=true)"
    assert links.translate_links("![Figure](figure.svg)", BASE, ref="develop") == "![Figure](https://raw.githubusercontent.com/athob/py-example/develop/figure.svg)"


def test_a_link_to_a_file_goes_to_its_page_and_a_link_to_a_folder_to_the_listing_of_the_folder_with_its_anchor_kept():
    assert links.translate_links("[license](LICENSE)", BASE) == f"[license]({BASE}/blob/main/LICENSE)"
    assert links.translate_links("[guide](docs/guide.md#install)", BASE) == f"[guide]({BASE}/blob/main/docs/guide.md#install)"
    assert links.translate_links("[examples](jupyter/)", BASE) == f"[examples]({BASE}/tree/main/jupyter)"
    assert links.translate_links("[license](LICENSE)", BASE + "/", ref="stable") == f"[license]({BASE}/blob/stable/LICENSE)"


def test_a_link_to_a_submodule_goes_to_the_page_of_the_submodule_with_its_anchor_and_not_to_a_page_of_this_repository():
    assert links.translate_links("[sibling](py-sibling#what-is-it)", BASE, SUB) == "[sibling](https://github.com/athob/py-sibling#what-is-it)"
    assert links.translate_links("[sibling](py-sibling/)", BASE, SUB) == "[sibling](https://github.com/athob/py-sibling)"
    assert links.translate_links("[sibling](py-sibling)", BASE) == f"[sibling]({BASE}/blob/main/py-sibling)"      # (not one if it is not listed)
    assert links.translate_links("![in it](py-sibling/figure.svg)", BASE, SUB) == f"![in it]({RAW}/py-sibling/figure.svg)"


@pytest.mark.parametrize("text", ["[here](#section)", "[site](https://example.org/a/b?c=d#e)", "[mail](mailto:someone@example.org)",
                                  "[root](/athob/py-example)", "![badge](https://img.shields.io/badge/a-b-blue.svg)", "[none]()", "no link"])
def test_what_is_not_a_relative_path_is_left_as_it_is(text):
    assert links.translate_links(text, BASE, SUB) == text


def test_the_image_inside_of_a_link_and_the_link_around_it_are_each_translated_as_what_they_are():
    badge = "[![License](https://img.shields.io/badge/license-blue.svg)](LICENSE)"
    assert links.translate_links(badge, BASE) == f"[![License](https://img.shields.io/badge/license-blue.svg)]({BASE}/blob/main/LICENSE)"
    assert links.translate_links("[![Figure](figure.svg)](docs/page.md)", BASE) == f"[![Figure]({RAW}/figure.svg)]({BASE}/blob/main/docs/page.md)"


def test_a_title_a_parenthesis_and_angle_brackets_of_the_target_are_kept():
    assert links.translate_links('[a](LICENSE "the license")', BASE) == f'[a]({BASE}/blob/main/LICENSE "the license")'
    assert links.translate_links("[a](<my file.md> 'x')", BASE) == f"[a](<{BASE}/blob/main/my file.md> 'x')"
    assert links.translate_links("[a](docs/A_(b).md) [c](LICENSE)", BASE) == f"[a]({BASE}/blob/main/docs/A_(b).md) [c]({BASE}/blob/main/LICENSE)"
    assert links.translate_links("[a](https://en.wikipedia.org/wiki/A_(b)) [c](LICENSE)", BASE) == f"[a](https://en.wikipedia.org/wiki/A_(b)) [c]({BASE}/blob/main/LICENSE)"


def test_the_code_of_the_readme_is_not_translated_the_fenced_blocks_nor_the_spans_and_the_text_around_them_is():
    text = "Use `![a](x.svg)` as in:\n\n```markdown\n![a](x.svg)\n[b](LICENSE)\n```\n\n~~~\n[c](LICENSE)\n~~~\n\nthen [d](LICENSE) and `[e](LICENSE)` and [f](CONTRIBUTING.md).\n"
    wanted = ("Use `![a](x.svg)` as in:\n\n```markdown\n![a](x.svg)\n[b](LICENSE)\n```\n\n~~~\n[c](LICENSE)\n~~~\n\n"
              f"then [d]({BASE}/blob/main/LICENSE) and `[e](LICENSE)` and [f]({BASE}/blob/main/CONTRIBUTING.md).\n")
    assert links.translate_links(text, BASE) == wanted
    assert links.translate_links("```\n[a](LICENSE)\n````\n[b](LICENSE)\n", BASE) == f"```\n[a](LICENSE)\n````\n[b]({BASE}/blob/main/LICENSE)\n"      # (a longer fence closes it)
    assert links.translate_links("```\n[a](LICENSE)\n``\n[b](LICENSE)\n", BASE) == "```\n[a](LICENSE)\n``\n[b](LICENSE)\n"        # (a shorter one does not, nor does the end of the text)
    assert links.translate_links("````\n```\n[a](LICENSE)\n````\n[b](LICENSE)\n", BASE) == f"````\n```\n[a](LICENSE)\n````\n[b]({BASE}/blob/main/LICENSE)\n"


def test_translating_what_is_translated_changes_nothing_and_the_lines_and_the_text_between_the_links_are_kept():
    text = "# Title\r\n\r\n![a](x.svg) text, [b](LICENSE) and [c](https://example.org).  \r\n    indented [d](py-sibling#s)\r\n"
    once = links.translate_links(text, BASE, SUB)
    assert links.translate_links(once, BASE, SUB) == once
    assert once.count("\r\n") == 4 and once.startswith("# Title\r\n\r\n") and once.endswith("[d](https://github.com/athob/py-sibling#s)\r\n")
    assert text.replace("(x.svg)", f"({RAW}/x.svg)").replace("(LICENSE)", f"({BASE}/blob/main/LICENSE)").replace("(py-sibling#s)", "(https://github.com/athob/py-sibling#s)") == once


@pytest.mark.parametrize("target", ["../LICENSE", "docs/../../x.svg", "?a=b"])
def test_a_relative_link_that_goes_up_or_has_no_path_is_refused_and_not_left_untranslated(target):
    with pytest.raises(ValueError, match="cannot be translated"):
        links.translate_links(f"[a]({target})", BASE)
    with pytest.raises(ValueError, match="cannot be translated"):
        links.translate_links(f"![a]({target})", BASE)


def test_the_addresses_of_the_submodules_are_those_of_gitmodules_resolved_against_the_repository_without_the_git_that_ends_them(tmp_path):
    assert links.submodule_addresses(tmp_path, BASE) == {}                                                    # (no .gitmodules: none)
    (tmp_path / ".gitmodules").write_text('[submodule "py-sibling"]\n\tpath = py-sibling\n\turl = ../../athob/py-sibling.git\n'
                                          '[submodule "other"]\n\tpath = vendor/other/\n\turl = https://example.org/team/other.git\n'
                                          '[submodule "third"]\n\tpath = third\n\turl = ../third\n', encoding="utf-8")
    assert links.submodule_addresses(tmp_path, BASE) == {"py-sibling": "https://github.com/athob/py-sibling", "vendor/other": "https://example.org/team/other",
                                                         "third": "https://github.com/athob/third"}


def test_the_readme_of_a_folder_is_translated_with_its_gitmodules(tmp_path):
    (tmp_path / "README.md").write_text("![a](a.svg) [s](py-sibling#x) é ⊙\n", encoding="utf-8")
    (tmp_path / ".gitmodules").write_text('[submodule "py-sibling"]\n\tpath = py-sibling\n\turl = ../../athob/py-sibling.git\n', encoding="utf-8")
    assert links.translated_readme(tmp_path, BASE, ref="main") == f"![a]({RAW}/a.svg) [s](https://github.com/athob/py-sibling#x) é ⊙\n"
    assert links.translated_readme(tmp_path, BASE, ref="v2") == f"![a]({raw('v2')}/a.svg) [s](https://github.com/athob/py-sibling#x) é ⊙\n"


COMMIT = "0123456789abcdef0123456789abcdef01234567"


@pytest.mark.parametrize("versions, expected", [
    ({"full-revisionid": COMMIT, "dirty": False, "error": None}, COMMIT),
    ({"full-revisionid": COMMIT, "dirty": False, "error": "no suitable tags"}, COMMIT),            # (an archive of a commit that no tag names)
    ({"full-revisionid": COMMIT[:20] * 3 + COMMIT[:4], "dirty": False}, COMMIT[:20] * 3 + COMMIT[:4]),   # (a repository with the hash of 64 characters)
    ({"full-revisionid": COMMIT, "dirty": True, "error": None}, "main"),                              # (changes that are not committed)
    ({"full-revisionid": None, "dirty": False, "error": "unable to compute version"}, "main"),        # (sources without the history of git)
    ({"full-revisionid": "$Format:%H$", "dirty": False}, "main"),                                     # (an archive that git did not fill)
    ({"full-revisionid": COMMIT[:12], "dirty": False}, "main"),                                       # (not a full hash)
    ({"full-revisionid": COMMIT.upper(), "dirty": False}, "main"),
    ({"full-revisionid": COMMIT + "0", "dirty": False}, "main"),                                      # (neither 40 nor 64 characters)
    ({"full-revisionid": "v1.0.1", "dirty": False}, "main"),
    ({}, "main"),
])
def test_the_links_are_on_the_commit_of_the_sources_and_on_the_default_branch_where_that_commit_would_not_lead_to_what_the_readme_shows(versions, expected):
    assert links.current_ref(versions) == expected


def test_the_commit_of_the_sources_is_what_versioneer_gives_for_them():
    versions = links._version.get_versions()
    assert links.current_ref() == links.current_ref(versions) and links.current_ref() in (links.BRANCH, versions["full-revisionid"])


def test_the_readme_of_a_folder_is_translated_on_the_commit_of_the_sources_unless_a_ref_is_given(tmp_path, monkeypatch):
    (tmp_path / "README.md").write_text("![a](a.svg) [b](LICENSE) [c](jupyter/) [d](https://example.org/x.svg)\n", encoding="utf-8")
    monkeypatch.setattr(links._version, "get_versions", lambda: {"full-revisionid": COMMIT, "dirty": False, "error": None})
    assert links.translated_readme(tmp_path, BASE) == (f"![a]({raw(COMMIT)}/a.svg) [b]({BASE}/blob/{COMMIT}/LICENSE) "
                                                       f"[c]({BASE}/tree/{COMMIT}/jupyter) [d](https://example.org/x.svg)\n")
    assert links.translated_readme(tmp_path, BASE, ref="develop").count(COMMIT) == 0
    monkeypatch.setattr(links._version, "get_versions", lambda: {"full-revisionid": COMMIT, "dirty": True, "error": None})
    assert links.translated_readme(tmp_path, BASE) == f"![a]({RAW}/a.svg) [b]({BASE}/blob/main/LICENSE) [c]({BASE}/tree/main/jupyter) [d](https://example.org/x.svg)\n"


# -- the class of the images ---------------------------------------------------------------------------------------------------------------

def test_an_image_gets_the_class_that_is_asked_for_in_a_block_of_attributes_after_it_and_a_link_does_not():
    assert links.translate_links("![Figure](figure.svg)", BASE, image_class="dark-light") == f"![Figure]({RAW}/figure.svg){{.dark-light}}"
    assert links.translate_links("[license](LICENSE) ![a](x.svg) text", BASE, image_class="wide") == f"[license]({BASE}/blob/main/LICENSE) ![a]({RAW}/x.svg){{.wide}} text"
    assert links.translate_links('![a](x.svg "the title")', BASE, image_class="dark-light") == f'![a]({RAW}/x.svg "the title"){{.dark-light}}'
    assert links.translate_links("![a](https://example.org/x.svg)", BASE, image_class="dark-light") == "![a](https://example.org/x.svg){.dark-light}"   # (an image that is absolute already)
    assert links.translate_links("![Figure](figure.svg)", BASE) == f"![Figure]({RAW}/figure.svg)"                                                    # (no class asked: none)
    assert links.translate_links("![Figure](figure.svg)", BASE, image_class=None) == f"![Figure]({RAW}/figure.svg)"


def test_the_image_in_a_link_gets_the_class_inside_of_the_link_and_each_image_of_a_line_gets_it():
    assert links.translate_links("[![a](x.svg)](LICENSE)", BASE, image_class="dark-light") == f"[![a]({RAW}/x.svg){{.dark-light}}]({BASE}/blob/main/LICENSE)"
    assert links.translate_links("![a](x.svg) and ![b](y.svg){.big}", BASE, image_class="dark-light") == f"![a]({RAW}/x.svg){{.dark-light}} and ![b]({RAW}/y.svg){{.big .dark-light}}"
    assert links.translate_links("[![a](x.svg)](https://e.org/a) [![b](y.svg)](https://e.org/b)\n", BASE, image_class="c") == \
        f"[![a]({RAW}/x.svg){{.c}}](https://e.org/a) [![b]({RAW}/y.svg){{.c}}](https://e.org/b)\n"


@pytest.mark.parametrize("attributes, expected", [
    ("{.dark-light}", "{.dark-light}"),                                   # (the class is there: left as it is)
    ("{.wide .dark-light #figure}", "{.wide .dark-light #figure}"),
    ("{class=dark-light}", "{class=dark-light}"),
    ('{class="wide dark-light"}', '{class="wide dark-light"}'),
    ("{.wide}", "{.wide .dark-light}"),                                   # (not there: added to the block)
    ("{#figure width=50%}", "{#figure width=50% .dark-light}"),
    ("{ .wide }", "{ .wide .dark-light}"),
    ("{}", "{.dark-light}"),
    ("{ }", "{.dark-light}"),
    ("{class=dark-lighter}", "{class=dark-lighter .dark-light}"),
    ('{class="wide dark-lighter"}', '{class="wide dark-lighter" .dark-light}'),
    ("{.dark-lighter}", "{.dark-lighter .dark-light}"),                   # (another class that starts with the name)
    ("{.not-dark-light}", "{.not-dark-light .dark-light}"),
    ("{#dark-light}", "{#dark-light .dark-light}"),                       # (an identifier is not a class)
    ('{alt="dark-light"}', '{alt="dark-light" .dark-light}'),
    ('{title="a } b"}', '{title="a } b" .dark-light}'),                   # (a } in quotes does not end the block)
])
def test_the_block_of_attributes_after_an_image_is_kept_and_gets_the_class_only_if_it_does_not_have_it(attributes, expected):
    assert links.translate_links(f"![a](x.svg){attributes} then", BASE, image_class="dark-light") == f"![a]({RAW}/x.svg){expected} then"


def test_a_block_that_is_not_right_after_the_image_is_not_the_block_of_the_image():
    assert links.translate_links("![a](x.svg) {.wide}", BASE, image_class="dark-light") == f"![a]({RAW}/x.svg){{.dark-light}} {{.wide}}"
    assert links.translate_links("![a](x.svg){.wide", BASE, image_class="dark-light") == f"![a]({RAW}/x.svg){{.dark-light}}{{.wide"          # (a block that is not closed is not one)


def test_translating_the_text_that_has_the_class_changes_nothing_and_the_code_is_not_given_one():
    once = links.translate_links("![a](x.svg) [![b](y.svg)](LICENSE) ![c](z.svg){.wide}\n", BASE, image_class="dark-light")
    assert links.translate_links(once, BASE, image_class="dark-light") == once
    code = "`![a](x.svg)` and\n```\n![b](y.svg)\n```\n"
    assert links.translate_links(code, BASE, image_class="dark-light") == code


@pytest.mark.parametrize("name", ["", "a b", "{.a}", ".a", "a}", "1a", "a\"b"])
def test_a_class_that_is_not_the_name_of_a_class_is_refused(name):
    with pytest.raises(ValueError, match="not the name of a class"):
        links.translate_links("![a](x.svg)", BASE, image_class=name)


def test_the_readme_of_a_folder_is_translated_with_the_class_if_it_is_asked_for(tmp_path):
    (tmp_path / "README.md").write_text("![a](a.svg) [s](LICENSE)\n", encoding="utf-8")
    assert links.translated_readme(tmp_path, BASE, ref="main", image_class="dark-light") == f"![a]({RAW}/a.svg){{.dark-light}} [s]({BASE}/blob/main/LICENSE)\n"
    assert links.translated_readme(tmp_path, BASE, ref="main") == f"![a]({RAW}/a.svg) [s]({BASE}/blob/main/LICENSE)\n"


# -- the links to the pages of the submodules ---------------------------------------------------------------------------------------------

SIBLING = "https://github.com/athob/py-sibling"
COMMITS = {"py-sibling": COMMIT}


def make_submodule(root, path, package, versions):
    """A folder of a submodule with the _version.py that versioneer writes in its package, which gives the versions."""
    folder = root / path / "src" / package
    folder.mkdir(parents=True)
    (folder / "_version.py").write_text(f"def get_versions():\n    return {versions!r}\n", encoding="utf-8")


@pytest.mark.parametrize("source, expected", [
    (f"[a]({SIBLING})", f"[a]({SIBLING}/tree/{COMMIT})"),
    (f"[a]({SIBLING}#install)", f"[a]({SIBLING}/tree/{COMMIT}#install)"),
    (f"[a]({SIBLING}/#install)", f"[a]({SIBLING}/tree/{COMMIT}#install)"),                          # (a slash before the anchor)
    (f'[a]({SIBLING}#install "the title")', f'[a]({SIBLING}/tree/{COMMIT}#install "the title")'),
    (f"[a](<{SIBLING}#install>)", f"[a](<{SIBLING}/tree/{COMMIT}#install>)"),
    (f"[![b](x.svg)]({SIBLING})", f"[![b]({RAW}/x.svg)]({SIBLING}/tree/{COMMIT})"),               # (around an image)
    ("[a](py-sibling#install)", f"[a]({SIBLING}/tree/{COMMIT}#install)"),                          # (a relative link to the folder of the submodule)
    ("[a](py-sibling/)", f"[a]({SIBLING}/tree/{COMMIT})"),
])
def test_a_link_to_the_page_of_a_submodule_goes_to_the_commit_that_the_submodule_is_at_with_its_anchor(source, expected):
    assert links.translate_links(source, BASE, SUB, submodule_commits=COMMITS) == expected


@pytest.mark.parametrize("source", [
    f"[a]({SIBLING}-two)",                                  # (another repository, whose name starts with this one)
    f"[a]({SIBLING}/issues)",                               # (not the page of the submodule: a page of its repository)
    f"[a]({SIBLING}/blob/main/README.md#install)",
    f"[a]({SIBLING}/tree/develop)",
    f"[a]({SIBLING}?tab=readme-ov-file)",
    "[a](http://github.com/athob/py-sibling)",              # (not the address that .gitmodules gives)
    "[a](https://github.com/someone/py-sibling)",
    f"![a]({SIBLING})",                                     # (an image)
    f"`[a]({SIBLING})`",                                    # (code)
    f"[a]({SIBLING}/tree/{COMMIT}#install)",                # (on a commit already)
    "[a](https://example.org/py-sibling)",
])
def test_a_link_that_is_not_to_the_page_of_a_submodule_is_left_as_it_is(source):
    assert links.translate_links(source, BASE, SUB, submodule_commits=COMMITS) == source


def test_the_links_to_the_submodules_are_left_as_they_are_where_there_is_no_commit_for_them_and_in_the_code():
    source = f"[a]({SIBLING}#install) [b](py-sibling#install)"
    assert links.translate_links(source, BASE, SUB) == f"[a]({SIBLING}#install) [b]({SIBLING}#install)"                 # (none given: as before)
    assert links.translate_links(source, BASE, SUB, submodule_commits={}) == f"[a]({SIBLING}#install) [b]({SIBLING}#install)"
    assert links.translate_links(f"[a]({SIBLING})", BASE, SUB, submodule_commits={"another": COMMIT}) == f"[a]({SIBLING})"      # (a commit for another path)
    assert links.translate_links(f"[a]({SIBLING})", BASE, None, submodule_commits=COMMITS) == f"[a]({SIBLING})"              # (no submodule is known)
    fenced = f"```\n[a]({SIBLING})\n```\n[b]({SIBLING})\n"
    assert links.translate_links(fenced, BASE, SUB, submodule_commits=COMMITS) == f"```\n[a]({SIBLING})\n```\n[b]({SIBLING}/tree/{COMMIT})\n"


def test_translating_the_text_that_has_its_links_to_the_submodules_on_their_commit_changes_nothing():
    once = links.translate_links(f"[a]({SIBLING}#install) [b](py-sibling) [c](LICENSE)", BASE, SUB, submodule_commits=COMMITS)
    assert links.translate_links(once, BASE, SUB, submodule_commits=COMMITS) == once


def test_the_commit_of_a_submodule_is_what_its_own_versioneer_gives_when_that_is_a_commit_of_a_tree_without_changes(tmp_path):
    make_submodule(tmp_path, "clean", "package_a", {"full-revisionid": COMMIT, "dirty": False, "error": None})
    make_submodule(tmp_path, "also/clean", "package_b", {"full-revisionid": COMMIT.replace("0", "f"), "dirty": False, "error": None})
    make_submodule(tmp_path, "dirty", "package_c", {"full-revisionid": COMMIT, "dirty": True, "error": None})
    make_submodule(tmp_path, "unknown", "package_d", {"full-revisionid": None, "dirty": False, "error": "unable to compute version"})
    make_submodule(tmp_path, "two", "package_e", {"full-revisionid": COMMIT, "dirty": False})
    make_submodule(tmp_path, "two", "package_f", {"full-revisionid": COMMIT, "dirty": False})
    (tmp_path / "backend" / "src").mkdir(parents=True)                                              # (a program in C++: no versioneer)
    (tmp_path / "wrapper" / "src").mkdir(parents=True)
    (tmp_path / "wrapper" / "src" / "_version.py").write_text("def get_versions():\n    return {'full-revisionid': '%s'}\n" % COMMIT, encoding="utf-8")
    (tmp_path / "empty").mkdir()                                                                    # (a folder of a submodule that is not there)
    submodules = {path: f"https://github.com/athob/{path.replace('/', '-')}" for path in
                  ["clean", "also/clean", "dirty", "unknown", "two", "backend", "wrapper", "empty", "missing"]}
    assert links.submodule_commits(tmp_path, submodules) == {"clean": COMMIT, "also/clean": COMMIT.replace("0", "f")}
    assert links.submodule_commits(tmp_path, {}) == {}


def test_the_readme_of_a_folder_has_its_links_to_the_submodules_on_their_commit_whatever_the_ref_of_the_links_to_its_own_files(tmp_path):
    (tmp_path / "README.md").write_text(f"![a](a.svg) [s]({SIBLING}#install) [l](LICENSE)\n", encoding="utf-8")
    (tmp_path / ".gitmodules").write_text('[submodule "py-sibling"]\n\tpath = py-sibling\n\turl = ../../athob/py-sibling.git\n', encoding="utf-8")
    assert links.translated_readme(tmp_path, BASE, ref="v2") == f"![a]({raw('v2')}/a.svg) [s]({SIBLING}#install) [l]({BASE}/blob/v2/LICENSE)\n"      # (no commit: as before)
    make_submodule(tmp_path, "py-sibling", "package", {"full-revisionid": COMMIT, "dirty": False, "error": None})
    for ref in ("v2", "main", None):
        translated = links.translated_readme(tmp_path, BASE, ref=ref)
        assert f"[s]({SIBLING}/tree/{COMMIT}#install)" in translated and translated.count(COMMIT) == 1


# -- the README of this repository -------------------------------------------------------------------------------------------------------

def test_the_readme_has_only_the_links_that_the_translator_reads_and_none_to_its_own_default_branch_by_an_absolute_address():
    text = outside_of_code(README)
    assert not re.search(r"^ {0,3}\[[^\]]+\]:", text, flags=re.MULTILINE), "a reference definition: the translator reads inline links only"
    assert not re.search(r"<(img|picture|source|a)\b", text), "an HTML tag: the translator reads Markdown links only"
    assert not re.search(r"raw\.githubusercontent\.com", README), "an image of the README is a relative path: the translator makes the address"
    assert not re.search(re.escape(URL) + r"/(blob|tree)/main/", README), "a file of the README is a relative path: the translator makes the address"


def test_the_links_of_the_readme_to_the_pages_of_the_submodules_are_on_the_commit_of_each_where_it_has_one():
    commits = links.submodule_commits(ROOT, SUBMODULES)
    original, translated = targets(README), targets(links.translated_readme(ROOT, URL))
    assert len(original) == len(translated)
    addresses = {address: path for path, address in SUBMODULES.items()}
    for (image, source), (_, result) in zip(original, translated):
        address, hash_sign, fragment = source.partition("#")
        if not image and address.rstrip("/") in addresses and addresses[address.rstrip("/")] in commits:
            assert result == f"{address.rstrip('/')}/tree/{commits[addresses[address.rstrip('/')]]}" + (f"#{fragment}" if hash_sign else ""), source
        elif relative(source):
            assert not relative(result)
        else:
            assert result == source, source


def test_each_relative_link_and_image_of_the_readme_is_a_file_or_folder_of_the_repository_or_a_submodule_and_each_image_is_a_file():
    found = [(image, target) for image, target in targets(README) if relative(target)]
    for image, target in found:
        path = re.split(r"[?#]", target)[0]
        assert path.rstrip("/") in SUBMODULES or (ROOT / path).exists(), f"{target} is not in the repository"
        assert not image or (ROOT / path).is_file(), f"{target} is an image and not a file"
        assert not path.endswith("/") or (ROOT / path).is_dir() or path.rstrip("/") in SUBMODULES, f"{target} ends with a slash and is not a folder"
    assert len([target for image, target in found if image]) == len(re.findall(r"!\[[^\]]*\]\((?!https?:)", outside_of_code(README)))


def test_the_translated_readme_has_no_relative_link_left_and_each_image_is_on_the_raw_address_of_its_file_on_the_commit_of_the_sources():
    translated = links.translated_readme(ROOT, URL)
    assert not [target for _, target in targets(translated) if relative(target)]
    images = [target for image, target in targets(README) if image and relative(target)]
    assert [target for image, target in targets(translated) if image and target.startswith(links.RAW_HOST)] == \
           [f"{links.RAW_HOST}/{REPOSITORY}/{links.current_ref()}/{target}" for target in images]
    assert translated.count("\n") == README.count("\n") and len(translated) >= len(README)


def test_each_image_of_the_translated_readme_has_the_class_and_the_readme_does_not_have_it():
    images = len(re.findall(r"!\[", outside_of_code(README)))
    translated = links.translated_readme(ROOT, URL, image_class="dark-light")
    assert images >= 2 and translated.count("{.dark-light}") == images and "{.dark-light}" not in README
    assert translated.replace("{.dark-light}", "") == links.translated_readme(ROOT, URL)                   # (the class is all that it adds)


# -- where the README is shown without the repository ------------------------------------------------------------------------------------

def long_description_of_setup():
    """
    What setup.py gives as the long description of the package, without running setup.py: the statement that makes it is run alone.
    (setup.py is not run because that of py-ananke checks the submodules, with `git submodule update --init --recursive`, which changes the
    state of the repository that the tests are run in.)
    """
    tree = ast.parse((ROOT / "setup.py").read_text(encoding="utf-8"))
    statements = [node for node in tree.body if isinstance(node, ast.Assign) and [target.id for target in node.targets if isinstance(target, ast.Name)] == ["long_description"]]
    assert len(statements) == 1, "setup.py makes long_description in one statement"
    namespace = {"pathlib": pathlib, "__file__": str(ROOT / "setup.py"), "__url__": URL, "translated_readme": links.translated_readme}
    exec(compile(ast.Module([statements[0]], []), "setup.py", "exec"), namespace)
    return namespace["long_description"]


def test_setup_gives_the_long_description_to_setuptools_as_markdown():
    calls = [node for node in ast.walk(ast.parse((ROOT / "setup.py").read_text(encoding="utf-8")))
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "setup"]
    assert len(calls) == 1
    keywords = {keyword.arg: keyword.value for keyword in calls[0].keywords}
    assert isinstance(keywords["long_description"], ast.Name) and keywords["long_description"].id == "long_description"
    assert ast.literal_eval(keywords["long_description_content_type"]) == "text/markdown"


def test_the_long_description_of_the_package_is_the_translated_readme():
    description = long_description_of_setup()
    assert description == links.translated_readme(ROOT, URL)
    assert f"{links.RAW_HOST}/{REPOSITORY}/{links.current_ref()}/" in description
    assert "dark-light" not in description                                                                 # (PyPI would show the block as text)


def test_the_long_description_of_the_package_has_the_links_on_the_commit_that_versioneer_gives_and_on_main_if_the_tree_is_dirty(monkeypatch):
    for dirty, expected in [(False, COMMIT), (True, "main")]:
        monkeypatch.setattr(links._version, "get_versions", lambda dirty=dirty: {"full-revisionid": COMMIT, "dirty": dirty, "error": None})
        description = long_description_of_setup()
        assert description == links.translate_links(README, URL, SUBMODULES, expected, None, links.submodule_commits(ROOT, SUBMODULES))
        assert (COMMIT in description) == (not dirty) and f"{links.RAW_HOST}/{REPOSITORY}/{expected}/" in description


def load_conf():
    spec = importlib.util.spec_from_file_location("conf_of_the_documentation_for_the_tests", ROOT / "docs" / "source" / "conf.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeApp:
    def __init__(self):
        self.connected = []

    def connect(self, event, function):
        self.connected.append((event, function.__name__))


def test_the_documentation_replaces_the_include_of_the_readme_in_the_home_page_when_the_page_is_read(monkeypatch):
    monkeypatch.setattr(links._version, "get_versions", lambda: {"full-revisionid": COMMIT, "dirty": False, "error": None})      # (a commit, not the state of the tree)
    conf = load_conf()
    app = FakeApp()
    conf.setup(app)
    assert ("source-read", "put_readme_in_home_page") in app.connected and ("builder-inited", "run_apidoc") in app.connected
    index = (ROOT / "docs" / "source" / "index.md").read_text(encoding="utf-8")
    assert index.count(conf.HOME_PAGE_INCLUDE) == 1
    source = [index]
    conf.put_readme_in_home_page(app, "index", source)
    translated = links.translated_readme(ROOT, URL, image_class="dark-light")
    assert "```{include}" not in source[0] and translated in source[0] and source[0].count(translated) == 1
    assert f"{links.RAW_HOST}/{REPOSITORY}/{COMMIT}/" in source[0] and translated == links.translate_links(README, URL, SUBMODULES, COMMIT, "dark-light", links.submodule_commits(ROOT, SUBMODULES))
    assert source[0].count("{.dark-light}") == len(re.findall(r"!\[", outside_of_code(README))) and conf.IMAGE_CLASS == "dark-light"          # (each image has the class)
    assert source[0].startswith(index.split(conf.HOME_PAGE_INCLUDE)[0]) and source[0].endswith(index.split(conf.HOME_PAGE_INCLUDE)[1])
    other = ["the include ```{include} ../../README.md\n``` of another page"]
    conf.put_readme_in_home_page(app, "reference", other)
    assert other == ["the include ```{include} ../../README.md\n``` of another page"]                          # (only the home page)


def test_the_documentation_does_not_build_a_home_page_that_has_lost_the_include_of_the_readme():
    conf = load_conf()
    with pytest.raises(ValueError, match="has to hold the include of the README"):
        conf.put_readme_in_home_page(FakeApp(), "index", ["# a home page without the README\n"])
