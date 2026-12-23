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
Translates the relative links of the README into absolute ones, for the two places that show it without the repository around it:
the long description of the page of PyPI (``setup.py``) and the home page of the documentation (``docs/source/conf.py``).

On GitHub the README is read inside of its repository, so that a relative link (``docs/source/_static/figure.svg``, ``LICENSE``)
leads to the file of the branch, the tag or the pull request that is shown. PyPI and Read the Docs do not have the repository: there the
links have to be absolute, and they are those of the commit that the page is built from (the default branch where the build does not know
its commit: a tree with changes that are not committed, a copy of the files without the history of git), so that the page of a release
keeps the figures and the files that the release has, whatever is done to the default branch later. This module is the same in the three repositories of the suite
(py-ananke, py-EnBiD-ananke and py-Galaxia-ananke), and it is made for the links that the README has: inline links and images of
Markdown, not the reference definitions or the HTML tags (a test of each repository says if its README comes to have them). A link of the README
to the page of a submodule (the address that ``.gitmodules`` gives) is put on the commit that the submodule is at, as the links to the files of
the repository are put on its own commit.
"""
import configparser
import pathlib
import re
import urllib.parse
from typing import Any, Dict, Optional

from . import _version
from ._name import NAME
from ._builtin_utils import import_source_file

__all__ = ['RAW_HOST', 'BRANCH', 'submodule_addresses', 'submodule_commits', 'current_ref', 'translate_links', 'translated_readme']

# The commit that the sources are at and the raw address of a file are those of the package (its _builtin_utils.py, which has no relative import):
# the file is loaded by its path, as _version.py does for the version, because the package needs its dependencies, which are not there when
# setup.py runs; what the file imports itself has to be there.
_package_utils = import_source_file("_builtin_utils_of_the_package", pathlib.Path(__file__).parent / NAME / '_builtin_utils.py')
RAW_HOST = _package_utils.RAW_HOST
BRANCH = _package_utils.BRANCH

_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_ATTRIBUTES = re.compile(r"""\{(?:[^{}"'\n]|"[^"\n]*"|'[^'\n]*')*\}""")
_CLASS = re.compile(r"[A-Za-z_][\w-]*")
_CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")


def submodule_addresses(root: pathlib.Path, url: str) -> Dict[str, str]:
    """
    The address of each submodule of a repository, by the path of its folder, as ``.gitmodules`` has them.

    An address that is relative (``../../athob/py-EnBiD-ananke.git``, as git allows) is resolved against the address of the
    repository, ``url``, and a ``.git`` that ends it is dropped, so that it is the address of the page of the submodule.

    Parameters
    ----------
    root : pathlib.Path
        The root of the sources, where ``.gitmodules`` is (a repository without submodules has none).
    url : str
        The address of the repository on GitHub.

    Returns
    -------
    dict of str to str
        The address of the page of each submodule, by the path of the submodule: empty if there is no ``.gitmodules``.
    """
    gitmodules = configparser.ConfigParser()
    gitmodules.read(pathlib.Path(root) / '.gitmodules')
    addresses = {}
    for section in gitmodules.sections():
        address = urllib.parse.urljoin(url.rstrip('/') + '/', gitmodules[section]['url'])
        addresses[gitmodules[section]['path'].rstrip('/')] = address[:-len('.git')] if address.endswith('.git') else address
    return addresses


def submodule_commits(root: pathlib.Path, submodules: Dict[str, str]) -> Dict[str, str]:
    """
    The commit that each submodule of a repository is at, by the path of its folder, for the submodules that have a versioneer of their own.

    The ``_version.py`` that versioneer writes in the package of a submodule (``<path>/src/<package>/_version.py``) is loaded by its path and
    gives the versions of the submodule, of which the rule of the commit is applied (``ref_of_versions`` in the ``_builtin_utils.py`` of the
    package): a submodule that is not at a commit that its history shows (a tree with changes that are not committed, no history of git), that has
    no such file (a program in C++) or has more than one, or whose folder is empty (the submodules are not there in an sdist), is not in the result.

    Parameters
    ----------
    root : pathlib.Path
        The root of the sources.
    submodules : dict of str to str
        The address of each submodule by its path (:func:`submodule_addresses`).

    Returns
    -------
    dict of str to str
        The full hash of the commit of each submodule that has one, by the path of the submodule.
    """
    commits = {}
    for index, path in enumerate(sorted(submodules)):
        files = sorted((pathlib.Path(root) / path / 'src').glob('*/_version.py'))
        if len(files) != 1:
            continue
        ref = _package_utils.ref_of_versions(import_source_file(f"_version_of_the_submodule_{index}", files[0]).get_versions())
        if ref != BRANCH:
            commits[path] = ref
    return commits


def current_ref(versions: Optional[Dict[str, Any]] = None) -> str:
    """
    Where the absolute links of the README are: the commit that the sources are at, or the default branch if it is not known.

    This is the rule of ``ref_of_versions`` in ``_builtin_utils.py`` of the package, which the docstrings of the package follow too, applied to the
    versions of the sources (``src/_version.py``) unless some are given.

    Parameters
    ----------
    versions : dict, optional
        The versions that versioneer gives, those of the sources by default.

    Returns
    -------
    str
        The full hash of the commit, or ``main``.
    """
    return _package_utils.ref_of_versions(_version.get_versions() if versions is None else versions)


def _pinned(address: str, fragment: Optional[str], pins: Dict[str, str]) -> str:
    """The address of a submodule on its commit, with the anchor that the link has, or the address itself if the submodule has no commit."""
    tail = "" if fragment is None else f"#{fragment}"
    return f"{address}/tree/{pins[address]}{tail}" if address in pins else f"{address}{tail}"


def _translate_target(target: str, image: bool, url: str, submodules: Dict[str, str], ref: str, pins: Dict[str, str]) -> str:
    """
    The absolute form of the target of a link or an image of the README, or the target itself if it is not a relative path.

    A link that is absolute already is not changed, but for a link to the page of a submodule that has a commit (``pins``, by address), which
    goes to that commit; so does a relative link to the folder of such a submodule.
    """
    if not target or target.startswith(('#', '/')):
        return target
    if _SCHEME.match(target):
        address, hash_sign, fragment = target.partition('#')
        return target if image or address.rstrip('/') not in pins else _pinned(address.rstrip('/'), fragment if hash_sign else None, pins)
    parts = urllib.parse.urlsplit(target)
    path = parts.path[2:] if parts.path.startswith('./') else parts.path
    if not path or '..' in path.split('/'):
        raise ValueError(f"The relative link {target!r} of the README cannot be translated: it has to be a path under the root of the repository")
    owner_and_name = urllib.parse.urlsplit(url).path.strip('/')
    tail = (f"?{parts.query}" if parts.query else "") + (f"#{parts.fragment}" if parts.fragment else "")
    if image:
        return f"{RAW_HOST}/{owner_and_name}/{ref}/{path}{tail}"
    if path.rstrip('/') in submodules:
        return _pinned(submodules[path.rstrip('/')], parts.fragment or None, pins)
    return f"{url.rstrip('/')}/{'tree' if path.endswith('/') else 'blob'}/{ref}/{path.rstrip('/')}{tail}"


def _with_class(attributes: str, image_class: str) -> str:
    """The block of attributes (``{.wide #figure}``, or nothing) of an image, with the class in it: the block that has it is left as it is."""
    body = attributes[1:-1]
    for token in re.findall(r"""(?:[^\s"']|"[^"]*"|'[^']*')+""", body):
        if token == f".{image_class}" or (token.startswith("class=") and image_class in token[len("class="):].strip("\"'").split()):
            return attributes
    return "{" + (body.rstrip() + " " if body.strip() else "") + f".{image_class}" + "}"


def _translate_line(line: str, url: str, submodules: Dict[str, str], ref: str, image_class: Optional[str], pins: Dict[str, str]) -> str:
    masked = _CODE_SPAN.sub(lambda m: 'x' * len(m.group(0)), line)             # (the code spans are not read, and keep their length)
    pieces, last, start = [], 0, 0
    while True:
        close = masked.find('](', start)
        if close < 0:
            break
        end, depth = close + 2, 1
        while end < len(masked) and depth:
            depth += (masked[end] == '(') - (masked[end] == ')')
            end += 1
        if depth:                                                                # (a parenthesis that is not closed: not a link)
            start = close + 2
            continue
        depth, opening = 0, -1
        for position in range(close, -1, -1):                                    # (the bracket that opens the text of the link)
            depth += (masked[position] == ']') - (masked[position] == '[')
            if depth == 0:
                opening = position
                break
        inner = line[close + 2:end - 1].strip()
        angled = inner.startswith('<') and '>' in inner                           # (a target in angle brackets may have spaces)
        if angled:
            bare, rest = inner[1:inner.index('>')], inner[inner.index('>') + 1:]
        else:
            bare, space, title = inner.partition(' ')
            rest = space + title
        image = opening > 0 and masked[opening - 1] == '!'
        translated = _translate_target(bare, image, url, submodules, ref, pins)
        pieces.append(line[last:close + 2] + (f"<{translated}>" if angled else translated) + rest)
        last, start = end - 1, end - 1
        if image and image_class:                                                # (the block of attributes that may follow the image)
            attributes = _ATTRIBUTES.match(line, end)
            pieces.append(')' + _with_class(attributes.group(0) if attributes else '', image_class))
            last = start = attributes.end() if attributes else end
    return ''.join(pieces) + line[last:]


def translate_links(text: str, url: str, submodules: Optional[Dict[str, str]] = None, ref: str = BRANCH, image_class: Optional[str] = None,
                    submodule_commits: Optional[Dict[str, str]] = None) -> str:
    """
    Make absolute the relative links of a README.

    An image goes to ``raw.githubusercontent.com`` and a link to a file to its page on GitHub (``blob``, or ``tree`` if the path ends with a
    slash, which the address does not keep), both on ``ref``, a branch, a tag or a commit. A relative link to a submodule goes to the page of the
    submodule, with the anchor that it has, and not on ``ref``, which is the one of this repository. A link that is absolute already to the page
    of a submodule (exactly its address, with or without an anchor, and not a link to a file of it, to its issues and the like) goes to
    the commit that the submodule is at, ``<address>/tree/<commit>#<anchor>``, if ``submodule_commits`` has one for it (and the same for a
    relative link to the submodule). Anything else is left as it is: an absolute link, a link to an anchor of the same page, the code (fenced
    blocks and spans). The text that is translated once is not changed by a second translation.

    The page of the documentation can ask for a class on each image (``image_class``): the Markdown of MyST has it as a block of attributes
    after the image, ``![figure](figure.svg){.dark-light}``, which is added to the image that has no such block, and in the block that has
    one without the class. It is not for PyPI, which would show the block as text. The class is for the theme of the documentation, which in its dark mode
    gives a white background to an image without ``dark-light``, and that shows around the rounded corners of the figures.

    Parameters
    ----------
    text : str
        The Markdown of the README.
    url : str
        The address of the repository on GitHub.
    submodules : dict of str to str, optional
        The address of each submodule by its path (:func:`submodule_addresses`), none by default.
    ref : str, optional
        The branch, the tag or the commit that the absolute links are on, ``main`` by default (:func:`current_ref` gives the commit that the sources
        are at).
    image_class : str, optional
        The class that each image of the text has to have, none by default (the text keeps the images as they are).
    submodule_commits : dict of str to str, optional
        The commit that each submodule is at, by its path (:func:`submodule_commits`), none by default (the links to the submodules are left as
        they are).

    Returns
    -------
    str
        The text with its relative links made absolute.

    Raises
    ------
    ValueError
        If a relative link goes up (``..``) or has no path, which the README of a repository does not do, or if ``image_class`` is not a name of class.
    """
    if image_class is not None and not _CLASS.fullmatch(image_class):
        raise ValueError(f"The class {image_class!r} of the images is not the name of a class")
    submodules = {} if submodules is None else submodules
    pins = {submodules[path]: commit for path, commit in (submodule_commits or {}).items() if path in submodules}
    lines, fence = [], None
    for line in text.splitlines(keepends=True):
        opening = _FENCE.match(line)
        if fence is not None:
            lines.append(line)
            if opening and opening.group(1)[0] == fence[0] and len(opening.group(1)) >= len(fence) and not line.strip(opening.group(1)[0] + ' \n'):
                fence = None
        elif opening:
            fence = opening.group(1)
            lines.append(line)
        else:
            lines.append(_translate_line(line, url, submodules, ref, image_class, pins))
    return ''.join(lines)


def translated_readme(root: pathlib.Path, url: str, ref: Optional[str] = None, image_class: Optional[str] = None) -> str:
    """
    The README of the sources at ``root`` with its relative links made absolute, as PyPI and the documentation show it.

    ``ref`` is where the absolute links are, the commit that the sources are at by default (:func:`current_ref`), and ``image_class``
    the class that each image has to have, none by default (:func:`translate_links`): the documentation asks for it and PyPI does not. The
    links to the submodules are on the commit that each is at (:func:`submodule_commits`), whatever ``ref`` is.
    """
    root = pathlib.Path(root)
    submodules = submodule_addresses(root, url)
    return translate_links((root / 'README.md').read_text(encoding='utf-8'), url, submodules, current_ref() if ref is None else ref, image_class,
                           submodule_commits(root, submodules))
