#!/usr/bin/env python
#
# Author: Adrien CR Thob
# Copyright (C) 2022  Adrien CR Thob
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
Contains the ananke module building utility tools. Credit to
https://github.com/GalacticDynamics-Oxford/Agama/blob/master/setup.py.
"""
import platform
import os
import importlib.util
import sys
import pathlib
import subprocess
import socket
import ssl
import http.client
import urllib.error
import urllib.request
import urllib.parse
import json
import configparser
from types import ModuleType
from typing import Dict, IO, List, Tuple, Union, cast
from distutils.errors import CompileError
from packaging import version
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from ._builtin_utils import import_source_file
from ._constants import *
from .__metadata__ import *
from . import _version, versioneer

__all__ = ['read_requirements', 'make_package_data', 'check_submodules', 'append_install_requires_with_submodules', 'make_cmdclass']

if platform.system() == "Windows":
    raise OSError(f"Windows compatibility is not currently supported by {NAME}. We apologize for the inconvenience.")

ROOT_DIR = pathlib.Path(__file__).parent.parent

# Check if we're in a build workflow
IS_BUILD = any(
    cmd in sys.argv 
    for cmd in ('sdist', 'bdist_wheel', 'bdist_egg')
)
# what a request to GitHub raises when GitHub cannot be reached (an HTTPError, which is a URLError too, is GitHub that
# answers: it comes first). socket.timeout is not the TimeoutError of Python 3.9, and is the same one from Python 3.10
GITHUB_UNREACHABLE = (urllib.error.URLError, ConnectionError, TimeoutError, socket.timeout, ssl.SSLError,
                      http.client.HTTPException)


# force printing to the terminal even if stdout was redirected
def say(text: str) -> None:
    """
    Write a text, followed by a space, to the standard output and, if that is redirected, to the terminal too.

    The terminal is the one of ``/dev/tty``, if there is one that can be written to: nothing is said if there is none.

    Parameters
    ----------
    text : str
        The text.
    """
    text += ' '
    sys.stdout.write(text)
    sys.stdout.flush()
    if not sys.stdout.isatty():
        # output was redirected, but we still try to send the message to the terminal
        try:
            if pathlib.Path('/dev/tty').exists():
                with open('/dev/tty', 'w') as out:
                    out.write(text)
                    out.flush()
        except (OSError, PermissionError):
            # /dev/tty may not exist or may not be writable!
            pass


# get the list of all files in the given directories (including those in nested directories)
def all_files(*paths: str, basedir: Union[str, pathlib.Path] = '.') -> List[str]:
    """
    List the files of directories, those in nested directories included.

    Parameters
    ----------
    *paths : str
        The directories, relative to ``basedir``.
    basedir : str or path, optional
        Where the paths are relative to. Default to the working directory.

    Returns
    -------
    files : list of str
        The files, as paths relative to ``basedir``. A directory that does not exist has none.
    """
    basedir = pathlib.Path(basedir)
    return [str(pathlib.Path(dirpath, f).relative_to(basedir))
            for path in paths
            for dirpath, dirnames, files in os.walk(basedir / path)
            for f in files]


def read_requirements(path: Union[str, pathlib.Path]) -> List[str]:
    """
    Read the requirements of the package from a file that has one on each line.

    A line is the name of a package with its bounds (``numpy>=1.22,<3``); what follows a ``#`` is a comment, and a blank line is nothing. It
    is not the whole of what pip reads in a requirements file: an option (``-r``, ``-e``), a URL, an extra or a marker is refused, as is a
    package that is there twice and a file without any requirement, so that a line that this function would not keep as it is does not go
    unnoticed.

    Parameters
    ----------
    path : str or path
        The file.

    Returns
    -------
    list of str
        The requirements, as they are written, in the order of the file.

    Raises
    ------
    ValueError
        If a line is not a requirement of the kind that is described above, if a package is there twice or if there is no requirement.
    """
    requirements: List[str] = []
    names = set()
    for number, line in enumerate(pathlib.Path(path).read_text(encoding='utf-8').splitlines(), start=1):
        text = line.split('#', 1)[0].strip()
        if not text:
            continue
        try:
            requirement = Requirement(text)
        except InvalidRequirement as error:
            raise ValueError(f"{path}, line {number}: {text!r} is not the name of a package with its bounds ({error})") from error
        if requirement.url or requirement.marker or requirement.extras:
            raise ValueError(f"{path}, line {number}: {text!r} has a URL, an extra or a marker, which this file does not take")
        name = canonicalize_name(requirement.name)
        if name in names:
            raise ValueError(f"{path}, line {number}: {requirement.name} is there twice")
        names.add(name)
        requirements.append(text)
    if not requirements:
        raise ValueError(f"{path} has no requirement")
    return requirements


def make_package_data() -> Dict[str, List[str]]:
    """
    Give what the package ships besides its modules: the marker of its type hints and the files of its license.

    Reading this builds nothing.

    Returns
    -------
    package_data : dict
        The files to ship, relative to the package, by the name of the package.
    """
    for_all_files = ('__license__', )
    return {NAME: ['py.typed'] + all_files(*for_all_files,
                                           basedir=pathlib.Path(SRC_DIR, NAME))}


def get_submodule_commit(repo_owner: str, repo_name: str, commit_sha: str, submodule_path: str) -> str:
    """
    Give the commit of a submodule that a commit of a GitHub repository pins.

    The repository tree of that commit is asked of the GitHub API.

    Parameters
    ----------
    repo_owner : str
        The owner of the repository.
    repo_name : str
        The name of the repository.
    commit_sha : str
        The commit of the repository.
    submodule_path : str
        The path of the submodule in the repository.

    Returns
    -------
    commit : str
        The SHA of the commit of the submodule.

    Raises
    ------
    RuntimeError
        If the rate limit of the GitHub API is exceeded.
    urllib.error.HTTPError
        If GitHub refuses the request for another reason.
    urllib.error.URLError
        If GitHub cannot be reached.
    ValueError
        If the path is in the repository, but is not a submodule.
    FileNotFoundError
        If there is nothing at the path of the submodule.
    """
    # Create SSL context
    ctx = ssl.create_default_context()
    # Step 1: Get repository tree recursively for the specific commit
    tree_url = f"https://api.github.com/repos/{repo_owner}/{repo_name}/git/trees/{commit_sha}?recursive=1"
    try:
        # Make HTTP request
        req = urllib.request.Request(tree_url)
        with urllib.request.urlopen(req, context=ctx) as response:
            # Check rate limit headers
            remaining = response.headers.get('X-RateLimit-Remaining')
            if remaining == '0':
                reset_time = response.headers.get('X-RateLimit-Reset')
                raise RuntimeError(f"GitHub API rate limit exceeded. Reset at {reset_time}")
            # Parse JSON response
            data = response.read()
            encoding = response.info().get_content_charset('utf-8')
            tree_data = json.loads(data.decode(encoding))
    except urllib.error.HTTPError as e:
        if e.code == 403 and 'rate limit' in e.reason.lower():
            raise RuntimeError("GitHub API rate limit exceeded. Try again later.")
        raise  # Re-raise other HTTP errors
    # Step 2: Find the submodule entry in the tree
    for item in tree_data.get('tree', []):
        if item['path'] == submodule_path:
            if item['type'] == 'commit':
                return item['sha']
            raise ValueError(f"Path '{submodule_path}' is not a submodule (type: {item['type']})")
    raise FileNotFoundError(f"Submodule path '{submodule_path}' not found in repository")


def commit_lookup_error(reason: str, submodule_name: str) -> CompileError:
    """
    Make the error of the build for when the commit of a submodule to clone cannot be found, whatever the reason.

    Parameters
    ----------
    reason : str
        What went wrong, which starts the message.
    submodule_name : str
        The name of the submodule.

    Returns
    -------
    error : distutils.errors.CompileError
        The error, which is not raised.
    """
    return CompileError(f"{reason}\nError finding the commit of {submodule_name} to clone, aborting...\n")


def clone_and_checkout_submodules(root_dir: pathlib.Path, submodule_names: List[str]) -> None:
    """
    Clone submodules from GitHub, and check out the commit that this version of the package pins.

    This is for sources that are not a git repository, as an unpacked sdist is. The address of each submodule is read in
    ``.gitmodules``, and its commit is the one that the revision of this package pins, which is asked of GitHub. What git
    prints is said as it comes. A submodule that an earlier run cloned in these sources is not cloned again, since building
    runs ``setup.py`` more than once in the sources that an sdist unpacks into: it is only checked out at the pinned commit.

    Parameters
    ----------
    root_dir : pathlib.Path
        The root of the sources, where ``.gitmodules`` is and where the submodules are cloned.
    submodule_names : list of str
        The names of the submodules.

    Raises
    ------
    distutils.errors.CompileError
        If the commit of a submodule cannot be found (the message says why, as GitHub answered or could not be reached), or
        if the clone or the check out fail (the message gives what git said).
    """
    parsed_url = urllib.parse.urlparse(__url__)
    url_path = pathlib.Path(parsed_url.path)
    gitmodules = configparser.ConfigParser()
    gitmodules.read(root_dir / '.gitmodules')
    for submodule_name in submodule_names:
        galaxia_url = parsed_url._replace(path=str((url_path / gitmodules[f'submodule "{submodule_name}"']['url']).resolve())).geturl()
        revision = _version.get_versions()['full-revisionid']
        try:
            galaxia_commit = get_submodule_commit(*(url_path.parts[-2:] + (revision, submodule_name)))
        except RuntimeError as e:  # the rate limit of GitHub
            raise commit_lookup_error(str(e), submodule_name)
        except urllib.error.HTTPError as e:  # GitHub answers, and refuses
            raise commit_lookup_error(f"GitHub answered {e.code} ({e.reason}) when asked for the commit of {submodule_name} "
                                      f"that the revision {revision} of this package pins", submodule_name)
        except GITHUB_UNREACHABLE as e:
            raise commit_lookup_error(f"GitHub could not be reached ({type(e).__name__}: {e}): the installation needs "
                                      "api.github.com and github.com, check the network, the proxy variables (https_proxy) "
                                      "and, for a certificate error, SSL_CERT_FILE or SSL_CERT_DIR", submodule_name)
        except json.JSONDecodeError as e:  # something that is not GitHub answers
            raise commit_lookup_error(f"The answer to the request for the commit of {submodule_name} is not what GitHub sends "
                                      f"({e}): a proxy or a portal may have answered in its place", submodule_name)
        if (root_dir / submodule_name / '.git').exists():
            say(f"\n\t{submodule_name} is already cloned, by an earlier run in these sources: only its commit is checked out\n")
        else:
            output = []
            process = subprocess.Popen(['git', 'clone', galaxia_url], cwd=root_dir,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
            stdout = cast(IO[str], process.stdout)  # (the pipe that was asked for just above)
            for line in iter(stdout.readline, ""):
                say(line)
                output.append(line.rstrip('\n'))
            stdout.close()
            status = process.wait()
            if status:
                raise CompileError('\n'.join([f"Error cloning {submodule_name} from {galaxia_url} (git exit status {status})"]
                                             + output[-20:] + ["aborting...\n"]))
        status = subprocess.call(['git', 'checkout', galaxia_commit], cwd=root_dir / submodule_name)
        if status:
            raise CompileError(f"Error checking out the commit {galaxia_commit} of {submodule_name} "
                               f"(git exit status {status}), see what git says above\naborting...\n")


def check_submodules(root_dir: Union[str, pathlib.Path]) -> Tuple[ModuleType, ModuleType]:
    """
    Make sure that the sources of the submodules, py-EnBiD-ananke and py-Galaxia-ananke, are there, and read their metadata.

    The submodules are initialized and updated with git. Where the sources are not a git repository, which git says with
    the status 128 (as in an unpacked sdist), they are cloned instead, at the commits that this version of the package
    pins (see ``clone_and_checkout_submodules``). The source of each one is then imported from its file, as the modules
    ``EnBiD_src`` and ``Galaxia_src``, and so is its metadata.

    When ``setup.py`` is run with ``egg_info`` and a last argument that names pip, as pip does, the wheels that pip has
    cached for the submodules (``*_ananke``) are removed once the submodules are read, so that pip builds them again.

    Parameters
    ----------
    root_dir : str or path
        The root of the sources, where the submodules are or are cloned.

    Returns
    -------
    EnBiD_meta, Galaxia_meta : types.ModuleType
        The metadata modules of py-EnBiD-ananke and of py-Galaxia-ananke, in this order.

    Raises
    ------
    OSError
        If git is not installed, or fails in another way.
    """
    root_dir = pathlib.Path(root_dir)
    say("\nChecking submodules, running git...")
    try:
        _temp = subprocess.call(['git', 'submodule', 'update', '--init', '--recursive'], cwd=root_dir)
    except FileNotFoundError:
        raise OSError("Your system does not have git installed. Please install git before proceeding")
    # 128 is what git says of sources that are not a git repository, as when an sdist is unpacked, but also of other fatal
    # errors: only the first are cloned
    if _temp == 128 and not (root_dir / '.git').exists():
        say("\n\tFailed to git submodule init submodules, attempting to clone...")
        clone_and_checkout_submodules(root_dir, [PYENBID, PYGALAXIA])
        say("\n\tClone was successful")
    elif _temp:
        raise OSError(f"git submodule update --init --recursive failed in {root_dir} (exit status {_temp}), "
                      "see what git says above")
    #
    EnBiD_src_root = root_dir / PYENBID / SRC_DIR
    EnBiD_src = import_source_file("EnBiD_src", EnBiD_src_root / '__init__.py')
    EnBiD_meta = import_source_file("EnBiD_src.__metadata__", EnBiD_src_root / '__metadata__.py')
    #
    Galaxia_src_root = root_dir / PYGALAXIA / SRC_DIR
    Galaxia_src = import_source_file("Galaxia_src", Galaxia_src_root / '__init__.py')
    Galaxia_meta = import_source_file("Galaxia_src.__metadata__", Galaxia_src_root / '__metadata__.py')
    #### TODO: below's fix is ugly, there must be something better to do!
    if pathlib.Path(sys.argv[0]).name == 'setup.py' and (sys.argv[1] == 'egg_info' if len(sys.argv)>1 else False) and 'pip' in sys.argv[-1]:
        subprocess.call(['pip', 'cache', 'remove', '*_ananke'])
    ####
    return EnBiD_meta, Galaxia_meta


def append_install_requires_with_submodules(install_requires: List[str]) -> List[str]:
    """
    Add the two submodules, py-EnBiD-ananke and py-Galaxia-ananke, to the requirements of the package.

    The submodules are checked first (see ``check_submodules``). To build the package (``sdist``, ``bdist_wheel`` or
    ``bdist_egg`` is asked), each one is required at the version that its sources have, as ``enbid_ananke==X`` and
    ``galaxia_ananke==X``. Otherwise, to install from the sources, each one is required from its directory, as
    ``enbid_ananke @ file://<directory>``.

    Parameters
    ----------
    install_requires : list of str
        The requirements of the package.

    Returns
    -------
    install_requires : list of str
        The same requirements, then those of the two submodules. The list that was given is not changed.
    """
    EnBiD_meta, Galaxia_meta = check_submodules(ROOT_DIR)
    if IS_BUILD:
        submodule_dependencies = [
            f"enbid_ananke=={version.Version(EnBiD_meta.__version__).public}",
            f"galaxia_ananke=={version.Version(Galaxia_meta.__version__).public}"
            ]
    else:
        # (a module that was imported from a file has the path of it)
        submodule_dependencies = [
            f"enbid_ananke @ file://{pathlib.Path(cast(str, EnBiD_meta.__file__)).parent.parent}",
            f"galaxia_ananke @ file://{pathlib.Path(cast(str, Galaxia_meta.__file__)).parent.parent}"
            ]
    return install_requires + submodule_dependencies


make_cmdclass = versioneer.get_cmdclass
