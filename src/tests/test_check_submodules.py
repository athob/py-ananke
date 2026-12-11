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
Tests of how the submodules are fetched (check_submodules and clone_and_checkout_submodules), with the real git, on local
repositories laid out as they are on GitHub: <owner>/py-ananke, whose .gitmodules gives the submodules by relative urls,
next to <owner>/py-EnBiD-ananke.git and <owner>/py-Galaxia-ananke.git. The .gitmodules is the one of this repository. What
GitHub says about the commits that a version pins is replaced, since nothing here may use the network.
"""
import configparser
import contextlib
import gc
import http.client
import io
import json
import os
import pathlib
import shutil
import socket
import ssl
import subprocess
import sys
import urllib.error
import warnings
from unittest import mock

import pytest

pytest.importorskip('setuptools')
pytest.importorskip('distutils.errors')

from distutils.errors import CompileError

from .. import _build_utils as build
from .utils import fake_commands

pytestmark = pytest.mark.skipif(shutil.which('git') is None, reason='needs git')

REVISION = 'f' * 40         # the revision of this repository that the version being installed was made from
NAMES = [build.PYENBID, build.PYGALAXIA]
VERSIONS = {build.PYENBID: '1.2.3', build.PYGALAXIA: '4.5.6'}
IMPORTED = ['EnBiD_src', 'EnBiD_src.__metadata__', 'Galaxia_src', 'Galaxia_src.__metadata__']


def git(*arguments, cwd):
    return subprocess.run(['git', '-c', 'user.email=test@example.org', '-c', 'user.name=Test', '-c', 'commit.gpgsign=false',
                           '-c', 'init.defaultBranch=main', *arguments],
                          cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture(autouse=True)
def clean_git(tmp_path, monkeypatch):
    """Git as it is for the tests, whoever runs them: no configuration of the user, nothing above the temporary directory."""
    (tmp_path / 'home').mkdir()
    for name, value in {'HOME': tmp_path / 'home', 'XDG_CONFIG_HOME': tmp_path / 'home', 'GIT_CONFIG_NOSYSTEM': '1',
                        'GIT_CONFIG_GLOBAL': tmp_path / 'home' / 'gitconfig', 'GIT_CEILING_DIRECTORIES': tmp_path,
                        'GIT_TERMINAL_PROMPT': '0'}.items():
        monkeypatch.setenv(name, str(value))
    for name in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE'):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def allow_local_repositories(monkeypatch):
    """Git does not take a submodule from a repository on the same machine unless told to."""
    monkeypatch.setenv('GIT_CONFIG_COUNT', '1')
    monkeypatch.setenv('GIT_CONFIG_KEY_0', 'protocol.file.allow')
    monkeypatch.setenv('GIT_CONFIG_VALUE_0', 'always')


@pytest.fixture(autouse=True)
def quiet():
    with mock.patch.object(build, 'say', lambda text: None):
        yield


@pytest.fixture(autouse=True)
def the_modules_of_the_submodules_are_not_kept():
    """Reading the submodules imports their sources under names of their own, which are not left to the other tests."""
    before = {name: sys.modules.get(name) for name in IMPORTED}
    yield
    for name, module in before.items():
        if module is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module


def declared_urls():
    """The relative urls of the submodules that .gitmodules gives, and who owns them."""
    modules = configparser.ConfigParser()
    modules.read(build.ROOT_DIR / '.gitmodules')
    urls = {name: modules[f'submodule "{name}"']['url'] for name in NAMES}
    owners = {url.split('/')[-2] for url in urls.values()}
    assert len(owners) == 1
    return urls, owners.pop()


def write_source_files(directory, name):
    """What of a submodule is read by the installation: the module that is imported, and its metadata."""
    source = directory / build.SRC_DIR
    source.mkdir(parents=True, exist_ok=True)
    (source / '__init__.py').write_text('')
    (source / '__metadata__.py').write_text(f"__version__ = '{VERSIONS[name]}'\n")


class World:
    """The submodules with two commits each, a repository that pins the first of each, and the layout of GitHub around them."""
    def __init__(self, base):
        urls, self.owner = declared_urls()
        self.base = base
        self.backends = {name: base / self.owner / url.split('/')[-1] for name, url in urls.items()}     # bare repositories
        self.package_url = base / self.owner / 'py-ananke'                      # where the repository would be on GitHub
        self.first, self.second = {}, {}
        for name, backend in self.backends.items():
            work = base / f'{name}-work'
            work.mkdir(parents=True)
            git('init', cwd=work)
            write_source_files(work, name)
            (work / 'README').write_text('first')
            git('add', '-A', cwd=work)
            git('commit', '-m', 'first', cwd=work)
            self.first[name] = git('rev-parse', 'HEAD', cwd=work)
            (work / 'README').write_text('second')
            git('commit', '-am', 'second', cwd=work)
            self.second[name] = git('rev-parse', 'HEAD', cwd=work)
            backend.parent.mkdir(parents=True, exist_ok=True)
            git('init', '--bare', str(backend), cwd=base)
            git('push', str(backend), 'HEAD:refs/heads/main', cwd=work)

    def sources(self, name='repository', git_repository=True):
        """A copy of the repository that pins the first commits: a clone, or just files (as an sdist unpacks)."""
        root = self.base / name
        root.mkdir()
        shutil.copy(build.ROOT_DIR / '.gitmodules', root / '.gitmodules')
        if git_repository:
            git('init', cwd=root)
            git('remote', 'add', 'origin', str(self.package_url), cwd=root)
            git('add', '.gitmodules', cwd=root)
            for submodule in NAMES:
                git('update-index', '--add', '--cacheinfo', f'160000,{self.first[submodule]},{submodule}', cwd=root)
            git('commit', '-m', 'the repository', cwd=root)
        return root

    def github_says(self, monkeypatch, commit=None):
        """The repository is where GitHub is, and GitHub says that the revision pins `commit` (the first ones by default)."""
        asked = []
        monkeypatch.setattr(build, '__url__', 'file://' + str(self.package_url))
        monkeypatch.setattr(build._version, 'get_versions', lambda: {'full-revisionid': REVISION})
        monkeypatch.setattr(build, 'get_submodule_commit',
                            lambda *arguments: asked.append(arguments) or (commit or self.first[arguments[-1]]))
        return asked


@pytest.fixture
def world(tmp_path):
    return World(tmp_path / 'world')


def cloned_by(directory, names):
    """What the clone of the submodules leaves in the directory, without the network."""
    for name in names:
        write_source_files(directory / name, name)


# -- the repository is a git repository ---------------------------------------------

def test_the_urls_of_gitmodules_lead_to_the_submodules_next_to_the_repository(world, allow_local_repositories):
    root = world.sources()
    build.check_submodules(root)
    for name in NAMES:
        submodule = root / name
        assert (submodule / '.git').exists()
        assert git('rev-parse', 'HEAD', cwd=submodule) == world.first[name]            # the one that the repository pins, not the latest
        assert world.first[name] != world.second[name]


def test_the_root_of_the_sources_can_be_given_as_a_string(world, allow_local_repositories):
    root = world.sources()
    build.check_submodules(str(root))
    assert all((root / name / build.SRC_DIR / '__metadata__.py').exists() for name in NAMES)


def test_the_metadata_of_the_submodules_are_those_of_their_sources_the_one_of_enbid_first(world, allow_local_repositories):
    enbid, galaxia = build.check_submodules(world.sources())
    assert (enbid.__version__, galaxia.__version__) == (VERSIONS[build.PYENBID], VERSIONS[build.PYGALAXIA])


def test_submodules_that_are_already_there_are_left_as_they_are(world, allow_local_repositories):
    root = world.sources()
    build.check_submodules(root)
    build.check_submodules(root)
    for name in NAMES:
        assert git('rev-parse', 'HEAD', cwd=root / name) == world.first[name]


def test_a_submodule_that_git_cannot_initialise_is_an_error_about_git(world):
    # here git refuses the repository on the same machine, as it would one that cannot be reached
    root = world.sources()
    with pytest.raises(OSError, match=r'git submodule update --init --recursive failed in .* \(exit status [1-9]'):
        build.check_submodules(root)


def test_a_git_repository_that_git_cannot_read_is_an_error_about_git_and_is_not_cloned_over(world):
    root = world.sources('broken', git_repository=False)
    (root / '.git').mkdir()                                  # it is there, and git does not take it for a repository
    with mock.patch.object(build, 'clone_and_checkout_submodules') as clone:
        with pytest.raises(OSError, match='git submodule update --init --recursive failed.*exit status 128'):
            build.check_submodules(root)
    clone.assert_not_called()


def test_only_the_status_128_of_git_leads_to_a_clone_of_sources_that_are_not_a_git_repository(world):
    root = world.sources('sdist', git_repository=False)
    with fake_commands({'git': ('fatal: something else', 1)}), mock.patch.object(build, 'clone_and_checkout_submodules') as clone:
        with pytest.raises(OSError, match=r'git submodule update --init --recursive failed in .* \(exit status 1\)'):
            build.check_submodules(root)
    clone.assert_not_called()


def test_git_that_is_not_installed_is_an_error_that_says_so(world):
    root = world.sources()
    with fake_commands({}):
        with pytest.raises(OSError, match='does not have git installed'):
            build.check_submodules(root)


# -- the sources are not a git repository, as when an sdist is unpacked --------------

def test_sources_that_are_not_a_git_repository_get_the_submodules_by_cloning_them(world):
    root = world.sources('sdist', git_repository=False)
    cloned = []

    def clone(directory, names):
        cloned.append((directory, names))
        cloned_by(directory, names)
    with mock.patch.object(build, 'clone_and_checkout_submodules', clone):
        build.check_submodules(root)
    assert cloned == [(root, NAMES)]


def test_the_progress_of_the_fetch_is_told_to_the_user(world):
    said = []
    root = world.sources('sdist', git_repository=False)
    with mock.patch.object(build, 'say', said.append), \
            mock.patch.object(build, 'clone_and_checkout_submodules', cloned_by):
        build.check_submodules(root)
    assert said == ['\nChecking submodules, running git...',
                    '\n\tFailed to git submodule init submodules, attempting to clone...', '\n\tClone was successful']


def test_the_submodules_are_cloned_at_the_commits_that_the_revision_pins(world, monkeypatch):
    asked = world.github_says(monkeypatch)
    root = world.sources('sdist', git_repository=False)
    build.clone_and_checkout_submodules(root, NAMES)
    for name in NAMES:
        assert git('rev-parse', 'HEAD', cwd=root / name) == world.first[name] != world.second[name]    # not the latest commit
    assert asked == [(world.owner, 'py-ananke', REVISION, name) for name in NAMES]


def test_what_git_says_while_it_clones_is_told_to_the_user(world, monkeypatch):
    world.github_says(monkeypatch)
    root = world.sources('sdist', git_repository=False)
    said = []
    with mock.patch.object(build, 'say', said.append):
        build.clone_and_checkout_submodules(root, NAMES)
    assert all(any(f"Cloning into '{name}'" in line for line in said) for name in NAMES)


def test_the_urls_that_are_cloned_are_those_of_the_submodules_next_to_the_repository_on_github(world, monkeypatch):
    # git is not run here: the commands it would be given are what is looked at, with the real address of the package
    clone = []
    monkeypatch.setattr(build._version, 'get_versions', lambda: {'full-revisionid': REVISION})
    monkeypatch.setattr(build, 'get_submodule_commit', lambda *arguments: world.first[arguments[-1]])
    monkeypatch.setattr(subprocess, 'Popen', lambda command, **kwargs: clone.append((command, kwargs['cwd'])) or mock.Mock(
        stdout=mock.Mock(readline=lambda: ''), wait=lambda: 0))
    monkeypatch.setattr(subprocess, 'call', lambda command, **kwargs: 0)
    root = world.sources('sdist', git_repository=False)
    build.clone_and_checkout_submodules(root, NAMES)
    assert clone == [(['git', 'clone', f'https://github.com/athob/{name}.git'], root) for name in NAMES]


def test_sources_that_are_not_a_git_repository_end_up_with_the_submodules_at_the_pinned_commits(world, monkeypatch):
    world.github_says(monkeypatch)
    root = world.sources('sdist', git_repository=False)
    enbid, galaxia = build.check_submodules(root)                                      # the whole path of an installation from an sdist
    for name in NAMES:
        assert git('rev-parse', 'HEAD', cwd=root / name) == world.first[name]
    assert (enbid.__version__, galaxia.__version__) == (VERSIONS[build.PYENBID], VERSIONS[build.PYGALAXIA])


def test_the_second_run_of_the_installation_in_the_same_unpacked_sources_finds_the_submodules_that_the_first_cloned(world, monkeypatch):
    # python -m build, and pip, run setup.py more than once in the sources that an sdist unpacks into: once to ask for the
    # requirements of the build and again to build, and the second run finds the clones of the first
    world.github_says(monkeypatch)
    root = world.sources('sdist', git_repository=False)
    build.check_submodules(root)
    enbid, galaxia = build.check_submodules(root)
    for name in NAMES:
        assert git('rev-parse', 'HEAD', cwd=root / name) == world.first[name]
    assert (enbid.__version__, galaxia.__version__) == (VERSIONS[build.PYENBID], VERSIONS[build.PYGALAXIA])


def test_a_submodule_cloned_by_an_earlier_run_is_not_cloned_again_and_is_put_at_the_pinned_commit(world, monkeypatch):
    world.github_says(monkeypatch)
    root = world.sources('sdist', git_repository=False)
    build.clone_and_checkout_submodules(root, NAMES)
    git('checkout', world.second[NAMES[0]], cwd=root / NAMES[0])                      # left at another commit
    said = []
    with mock.patch.object(build, 'say', said.append):
        build.clone_and_checkout_submodules(root, NAMES)
    assert not any('Cloning into' in line for line in said)
    for name in NAMES:
        assert git('rev-parse', 'HEAD', cwd=root / name) == world.first[name]


def test_a_folder_that_is_not_a_clone_is_still_an_error_when_it_is_in_the_way_of_the_clone(world, monkeypatch):
    world.github_says(monkeypatch)
    root = world.sources('sdist', git_repository=False)
    (root / NAMES[0]).mkdir()
    (root / NAMES[0] / 'something').write_text('that git did not put there')
    with pytest.raises(CompileError, match=f"Error cloning {NAMES[0]} .*\\n.*already exists and is not an empty directory"):
        build.clone_and_checkout_submodules(root, NAMES)


def test_a_commit_that_cannot_be_checked_out_is_an_error(world, monkeypatch):
    world.github_says(monkeypatch, commit='0' * 40)
    root = world.sources('sdist', git_repository=False)
    with pytest.raises(CompileError, match=f"Error checking out the commit {'0' * 40} of {build.PYENBID} "
                                           r"\(git exit status [1-9]"):
        build.clone_and_checkout_submodules(root, NAMES)


def test_a_clone_that_fails_is_a_compile_error_that_gives_what_git_said(world, monkeypatch, tmp_path):
    world.github_says(monkeypatch)
    monkeypatch.setattr(build, '__url__', 'file://' + str(tmp_path / 'nowhere' / 'py-ananke'))
    root = world.sources('sdist', git_repository=False)
    pattern = rf"Error cloning {build.PYENBID} from file://.*\(git exit status 128\)"
    with pytest.raises(CompileError, match=pattern) as error:
        build.clone_and_checkout_submodules(root, NAMES)
    assert 'fatal' in str(error.value) and str(error.value).endswith('aborting...\n')


def test_the_error_of_a_clone_gives_the_last_lines_of_what_git_said_and_no_more(world, monkeypatch):
    world.github_says(monkeypatch)
    root = world.sources('sdist', git_repository=False)
    said = [f'line {i}\n' for i in range(1, 51)]
    process = mock.Mock(stdout=mock.Mock(readline=mock.Mock(side_effect=said + [''])), wait=lambda: 128)
    monkeypatch.setattr(subprocess, 'Popen', lambda command, **kwargs: process)
    with pytest.raises(CompileError) as error:
        build.clone_and_checkout_submodules(root, NAMES)
    lines = str(error.value).split('\n')
    assert lines[1:-2] == [f'line {i}' for i in range(31, 51)] and lines[-2:] == ['aborting...', '']


def test_the_pipe_of_the_clone_is_closed_when_it_is_over(world, monkeypatch):
    world.github_says(monkeypatch)
    root = world.sources('sdist', git_repository=False)
    gc.collect()      # (what an earlier test left to be collected is not what this one is about)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        build.clone_and_checkout_submodules(root, NAMES)
        gc.collect()
    assert [str(w.message) for w in caught if issubclass(w.category, ResourceWarning)] == []


def test_the_rate_limit_of_github_is_a_compile_error_that_says_what_was_being_cloned(world, monkeypatch):
    world.github_says(monkeypatch)

    def rate_limit(*arguments):
        raise RuntimeError("GitHub API rate limit exceeded. Try again later.")
    monkeypatch.setattr(build, 'get_submodule_commit', rate_limit)
    root = world.sources('sdist', git_repository=False)
    pattern = rf"rate limit exceeded.*\nError finding the commit of {build.PYENBID} to clone"
    with pytest.raises(CompileError, match=pattern):
        build.clone_and_checkout_submodules(root, NAMES)


# -- GitHub cannot be asked for the commit to clone -----------------------------------

def lookup_that_raises(world, monkeypatch, error):
    """Sources that are not a git repository, to which GitHub answers with `error` when asked for the commit to clone."""
    world.github_says(monkeypatch)

    def raises(*arguments):
        raise error
    monkeypatch.setattr(build, 'get_submodule_commit', raises)
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: pytest.fail("a submodule must not be cloned without its commit"))
    return world.sources('sdist', git_repository=False)


NAME = build.PYENBID


@pytest.mark.parametrize('error', [
    urllib.error.URLError(socket.gaierror(-2, 'Name or service not known')),
    urllib.error.URLError(ssl.SSLCertVerificationError('CERTIFICATE_VERIFY_FAILED')),
    ConnectionResetError('Connection reset by peer'),
    ConnectionRefusedError('Connection refused'),
    TimeoutError('timed out'),
    socket.timeout('timed out'),
    ssl.SSLError('handshake failure'),
    http.client.IncompleteRead(b'abc', 10),
    http.client.RemoteDisconnected('Remote end closed connection without response'),
], ids=['URLError-gaierror', 'URLError-certificate', 'ConnectionResetError', 'ConnectionRefusedError', 'TimeoutError',
        'socket.timeout', 'SSLError', 'IncompleteRead', 'RemoteDisconnected'])
def test_a_github_that_cannot_be_reached_is_a_compile_error_that_says_what_to_check(world, monkeypatch, error):
    root = lookup_that_raises(world, monkeypatch, error)
    with pytest.raises(CompileError) as raised:
        build.clone_and_checkout_submodules(root, NAMES)
    lines = str(raised.value).split('\n')
    assert lines[0].startswith(f"GitHub could not be reached ({type(error).__name__}: ")
    assert "api.github.com and github.com" in lines[0]
    assert "https_proxy" in lines[0] and "SSL_CERT_FILE or SSL_CERT_DIR" in lines[0]
    assert lines[1:] == [f"Error finding the commit of {NAME} to clone, aborting...", ""]


@pytest.mark.parametrize('code, reason', [(403, 'Forbidden'), (404, 'Not Found'), (500, 'Internal Server Error')])
def test_a_refusal_of_github_is_a_compile_error_that_says_what_it_answered_and_for_what(world, monkeypatch, code, reason):
    # (the error is closed when the test is over: a response that nobody closes is a ResourceWarning that Python 3.14 gives when the
    # garbage collector finds it, in whatever test happens to be running then; it has a body of its own, which Python 3.9 needs
    # to close it, and which Python 3.11 and up give to an error that has none)
    with contextlib.closing(urllib.error.HTTPError('https://api.github.com', code, reason, {}, io.BytesIO())) as refusal:
        root = lookup_that_raises(world, monkeypatch, refusal)
        with pytest.raises(CompileError) as raised:
            build.clone_and_checkout_submodules(root, NAMES)
    assert str(raised.value) == (f"GitHub answered {code} ({reason}) when asked for the commit of {NAME} that the revision "
                                 f"{REVISION} of this package pins\n"
                                 f"Error finding the commit of {NAME} to clone, aborting...\n")


def test_an_answer_that_is_not_json_is_a_compile_error_that_says_that_something_else_may_have_answered(world, monkeypatch):
    with pytest.raises(json.JSONDecodeError) as bad:
        json.loads('<html>Sign in to the network</html>')
    root = lookup_that_raises(world, monkeypatch, bad.value)
    with pytest.raises(CompileError) as raised:
        build.clone_and_checkout_submodules(root, NAMES)
    lines = str(raised.value).split('\n')
    assert lines[0].startswith(f"The answer to the request for the commit of {NAME} is not what GitHub sends (Expecting value")
    assert lines[0].endswith("a proxy or a portal may have answered in its place")
    assert lines[1:] == [f"Error finding the commit of {NAME} to clone, aborting...", ""]


@pytest.mark.parametrize('error', [FileNotFoundError(f"Submodule path '{NAME}' not found in repository"),
                                   ValueError(f"Path '{NAME}' is not a submodule (type: tree)")],
                         ids=['FileNotFoundError', 'ValueError'])
def test_what_is_not_about_reaching_github_is_raised_as_it_is(world, monkeypatch, error):
    root = lookup_that_raises(world, monkeypatch, error)
    with pytest.raises(type(error)) as raised:
        build.clone_and_checkout_submodules(root, NAMES)
    assert raised.value is error


if __name__ == '__main__':
    pass
