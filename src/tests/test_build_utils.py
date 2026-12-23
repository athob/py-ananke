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
Tests of the tools that build the package (src/_build_utils.py) that are not about fetching the submodules (see
test_check_submodules.py): what is said to the user, the files that the package ships, and the lookup of the commit of a
submodule that GitHub is asked for. The package data and what setuptools ships of it are in test_repository.py.
"""
import contextlib
import io
import json
import pathlib
import urllib.error
import urllib.request
from unittest import mock

import pytest

pytest.importorskip('setuptools')
pytest.importorskip('distutils.errors')

from .. import _build_utils as build
from .utils import in_tmp_wd


# -- the helpers --------------------------------------------------------------------

def test_say_writes_the_text_and_a_space(capsys):
    # no terminal here: with one, say would also write to it, in the middle of the output of the tests
    with mock.patch.object(pathlib.Path, 'exists', return_value=False):
        build.say('Building')
    assert capsys.readouterr().out == 'Building '


def test_say_also_writes_to_the_terminal_when_the_output_is_redirected():
    with mock.patch.object(pathlib.Path, 'exists', return_value=True), mock.patch('builtins.open', mock.mock_open()) as opened:
        build.say('Building')
    opened.assert_called_once_with('/dev/tty', 'w')
    opened().write.assert_called_once_with('Building ')


def test_say_does_without_a_terminal():
    with mock.patch.object(pathlib.Path, 'exists', return_value=False), mock.patch('builtins.open', mock.mock_open()) as opened:
        build.say('Building')
    opened.assert_not_called()


@pytest.mark.parametrize('error', [OSError('no tty'), PermissionError('not allowed')])
def test_say_does_without_a_terminal_that_cannot_be_written_to(error):
    with mock.patch.object(pathlib.Path, 'exists', return_value=True), mock.patch('builtins.open', side_effect=error):
        build.say('Building')


def test_say_does_not_write_to_the_terminal_when_the_output_is_one():
    class Terminal(io.StringIO):
        def isatty(self):
            return True
    with mock.patch('sys.stdout', Terminal()), mock.patch('builtins.open', mock.mock_open()) as opened:
        build.say('Building')
    opened.assert_not_called()


def test_all_files_lists_the_files_of_the_directories_and_their_subdirectories_from_the_base(tmp_path):
    for name in ('a/x.txt', 'a/b/y.txt', 'c/z.txt', 'd/ignored.txt'):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text('')
    assert sorted(build.all_files('a', 'c', basedir=tmp_path)) == ['a/b/y.txt', 'a/x.txt', 'c/z.txt']


def test_all_files_of_a_directory_that_does_not_exist_is_nothing(tmp_path):
    assert build.all_files('nowhere', basedir=tmp_path) == []


@in_tmp_wd
def test_all_files_takes_the_base_to_be_the_working_directory():
    pathlib.Path('a').mkdir()
    pathlib.Path('a/x.txt').write_text('')
    assert build.all_files('a') == ['a/x.txt']


# -- the commit of a submodule that GitHub knows -------------------------------------

class Response:
    """What urlopen gives: a context manager that reads the body and has headers."""
    def __init__(self, body, headers=None):
        self.body, self.headers = json.dumps(body).encode('utf-8'), headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.body

    def info(self):
        return mock.Mock(get_content_charset=lambda default: default)


def lookup(tree, headers=None, **call):
    """get_submodule_commit with GitHub answering with this tree: (what it returns, the url it asked)."""
    asked = []

    def urlopen(request, context=None):
        asked.append(request.full_url)
        return Response({'tree': tree}, headers)
    arguments = dict(repo_owner='athob', repo_name='py-ananke', commit_sha='abc123', submodule_path='py-Galaxia-ananke')
    arguments.update(call)
    with mock.patch.object(urllib.request, 'urlopen', urlopen):
        return build.get_submodule_commit(**arguments), asked[0]


TREE = [{'path': 'README.md', 'type': 'blob', 'sha': '1' * 40},
        {'path': 'py-Galaxia-ananke-notes.md', 'type': 'blob', 'sha': '3' * 40},    # the name of the submodule is the start of its name
        {'path': 'py-EnBiD-ananke', 'type': 'commit', 'sha': 'e' * 40},
        {'path': 'py-Galaxia-ananke', 'type': 'commit', 'sha': 'c' * 40},
        {'path': 'src', 'type': 'tree', 'sha': '2' * 40}]


def test_the_commit_of_the_submodule_is_the_one_that_github_gives_for_that_commit_of_the_repository():
    sha, url = lookup(TREE)
    assert sha == 'c' * 40
    assert url == 'https://api.github.com/repos/athob/py-ananke/git/trees/abc123?recursive=1'
    assert lookup(TREE, submodule_path='py-EnBiD-ananke')[0] == 'e' * 40


def test_a_path_that_is_not_a_submodule_is_a_value_error():
    with pytest.raises(ValueError, match="'src' is not a submodule \\(type: tree\\)"):
        lookup(TREE, submodule_path='src')


@pytest.mark.parametrize('tree', [TREE, []])
def test_a_path_that_is_not_in_the_tree_is_a_file_not_found_error(tree):
    with pytest.raises(FileNotFoundError, match="Submodule path 'nowhere' not found"):
        lookup(tree, submodule_path='nowhere')


def test_a_response_that_says_that_the_limit_is_reached_is_an_error_that_says_when_it_resets():
    # even though this response itself is good: the one after it would not be
    with pytest.raises(RuntimeError, match='rate limit exceeded. Reset at 1700000000'):
        lookup(TREE, headers={'X-RateLimit-Remaining': '0', 'X-RateLimit-Reset': '1700000000'})


def test_a_response_with_requests_left_is_used():
    assert lookup(TREE, headers={'X-RateLimit-Remaining': '59'})[0] == 'c' * 40


@contextlib.contextmanager
def http_error(code, reason):
    """The error that GitHub answers, closed when the test is over: a response that nobody closes is a ResourceWarning that
    Python 3.14 gives when the garbage collector finds it, in whatever test happens to be running then. It has an empty body
    of its own, as Python 3.11 and up give one to an error without: Python 3.9 cannot close an error that has none."""
    with contextlib.closing(urllib.error.HTTPError('https://api.github.com', code, reason, {}, io.BytesIO())) as error:
        yield error


def test_a_refusal_for_the_rate_limit_is_an_error_that_says_to_try_later():
    with http_error(403, 'API Rate Limit exceeded') as refusal, mock.patch.object(urllib.request, 'urlopen', side_effect=refusal):
        with pytest.raises(RuntimeError, match='Try again later'):
            build.get_submodule_commit('athob', 'py-ananke', 'abc123', 'py-Galaxia-ananke')


@pytest.mark.parametrize('code, reason', [(403, 'Forbidden'), (404, 'Not Found'), (500, 'Server Error')])
def test_any_other_http_error_is_raised_as_it_is(code, reason):
    with http_error(code, reason) as refusal, mock.patch.object(urllib.request, 'urlopen', side_effect=refusal):
        with pytest.raises(urllib.error.HTTPError) as error:
            build.get_submodule_commit('athob', 'py-ananke', 'abc123', 'py-Galaxia-ananke')
    assert error.value.code == code


if __name__ == '__main__':
    pass


# -- the requirements of the package, read from a file ----------------------------------------------------------------------------------------

def test_the_requirements_are_the_lines_of_the_file_without_the_comments_and_the_blank_lines(tmp_path):
    path = tmp_path / "requirements.txt"
    path.write_text("# a comment\n\nnumpy>=1.22,<3\n  pandas >= 2 , < 4   # why\n\n\tscikit-learn>=1.1,<2\n", encoding="utf-8")
    assert build.read_requirements(path) == ["numpy>=1.22,<3", "pandas >= 2 , < 4", "scikit-learn>=1.1,<2"]
    assert build.read_requirements(str(path)) == build.read_requirements(path)
    path.write_text("numpy", encoding="utf-8")                                      # (a name without bounds is a requirement)
    assert build.read_requirements(path) == ["numpy"]


@pytest.mark.parametrize("text, message", [
    ("-r other.txt\n", "line 1"),
    ("numpy>=1\n-e .\n", "line 2"),
    ("numpy>=1;python_version<'3.10'\n", "marker"),
    ("numpy[extra]>=1\n", "extra"),
    ("numpy @ https://example.org/numpy.whl\n", "URL"),
    ("numpy>=1\nNumPy<3\n", "twice"),
    ("numpy>=1\nnot a requirement at all\n", "line 2"),
    ("numpy>=1,<\n", "line 1"),
    ("# nothing but a comment\n\n", "no requirement"),
    ("", "no requirement"),
])
def test_a_line_that_is_not_the_name_of_a_package_with_its_bounds_a_package_twice_and_an_empty_file_are_refused(tmp_path, text, message):
    path = tmp_path / "requirements.txt"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        build.read_requirements(path)


def test_a_missing_requirements_file_is_a_file_not_found_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        build.read_requirements(tmp_path / "requirements.txt")
