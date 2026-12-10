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
import ssl
import urllib.request
import urllib.parse
import json
import configparser
from types import ModuleType
from typing import Dict, IO, List, Tuple, Union, cast
from distutils.errors import CompileError
from packaging import version

from ._builtin_utils import import_source_file
from ._constants import *
from .__metadata__ import *
from . import _version, versioneer

__all__ = ['make_package_data', 'check_submodules', 'append_install_requires_with_submodules', 'make_cmdclass']

if platform.system() == "Windows":
    raise OSError(f"Windows compatibility is not currently supported by {NAME}. We apologize for the inconvenience.")

ROOT_DIR = pathlib.Path(__file__).parent.parent

# Check if we're in a build workflow
IS_BUILD = any(
    cmd in sys.argv 
    for cmd in ('sdist', 'bdist_wheel', 'bdist_egg')
)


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
    # Create SSL context (bypass verification if needed)
    ctx = ssl.create_default_context()
    # Uncomment below line if you encounter certificate errors
    # ctx.check_hostname = False
    # ctx.verify_mode = ssl.CERT_NONE
    # Step 1: Get repository tree recursively for the specific commit
    tree_url = f"https://api.github.com/repos/{repo_owner}/{repo_name}/git/trees/{commit_sha}?recursive=1"
    ################################################################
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
    ################################################################
    # response = requests.get(tree_url)
    # if response.status_code == 403 and 'rate limit' in response.text.lower():
    #     raise RuntimeError("GitHub API rate limit exceeded. Try again later.")
    # response.raise_for_status()
    # tree_data = response.json()
    ################################################################
    # Step 2: Find the submodule entry in the tree
    for item in tree_data.get('tree', []):
        if item['path'] == submodule_path:
            if item['type'] == 'commit':
                return item['sha']
            raise ValueError(f"Path '{submodule_path}' is not a submodule (type: {item['type']})")
    raise FileNotFoundError(f"Submodule path '{submodule_path}' not found in repository")


def clone_and_checkout_submodules(root_dir: pathlib.Path, submodule_names: List[str]) -> None:
    """
    Clone submodules from GitHub, and check out the commit that this version of the package pins.

    This is for sources that are not a git repository, as an unpacked sdist is. The address of each submodule is read in
    ``.gitmodules``, and its commit is the one that the revision of this package pins, which is asked of GitHub. What git
    prints is said as it comes.

    Parameters
    ----------
    root_dir : pathlib.Path
        The root of the sources, where ``.gitmodules`` is and where the submodules are cloned.
    submodule_names : list of str
        The names of the submodules.

    Raises
    ------
    distutils.errors.CompileError
        If the rate limit of the GitHub API is exceeded when the commit of a submodule is asked (the other errors of
        ``get_submodule_commit`` are not caught), if the clone fails (the message gives the last lines of what git said), or
        if the commit cannot be checked out (the message names it).
    """
    parsed_url = urllib.parse.urlparse(__url__)
    url_path = pathlib.Path(parsed_url.path)
    gitmodules = configparser.ConfigParser()
    gitmodules.read(root_dir / '.gitmodules')
    for submodule_name in submodule_names:
        galaxia_url = parsed_url._replace(path=str((url_path / gitmodules[f'submodule "{submodule_name}"']['url']).resolve())).geturl()
        try:
            galaxia_commit = get_submodule_commit(
                *(url_path.parts[-2:] + (_version.get_versions()['full-revisionid'], submodule_name))
                )
        except RuntimeError as e:  # the rate limit of GitHub
            raise CompileError(str(e) + f"\nError finding the commit of {submodule_name} to clone, aborting...\n")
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
        # git archive -vvv --remote=<REPO_URL> <REF> | tar -xvf -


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
    # if not pathlib.os.listdir(PYENBID) or not pathlib.os.listdir(PYGALAXIA):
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
        # raise OSError(f"The repository from which you are attempting to install this package is not a git repository.\nPlease follow the online instructions for proper installation ({__url__}/#installation).")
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
