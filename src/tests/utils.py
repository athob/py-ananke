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
import os
import sys
import io
import tempfile
import random
import string
import pathlib
import re
import types
import itertools
import contextlib
import functools
import stat

import numpy as np


FOURTHIRDPI = 4*np.pi/3

def make_random_string(length=10):
    return "".join([
        random.choice(string.ascii_letters+string.digits)
        for i in range(length)
        ])

@contextlib.contextmanager
def tmp_wd():
    """
    Changes working directory to a temporary one
    and returns to previous on exit.
    Credit to https://stackoverflow.com/a/42441759
    """
    prev_cwd = pathlib.Path.cwd()
    with tempfile.TemporaryDirectory() as tmpdir:
        os.chdir(tmpdir)
        try:
            yield
        finally:
            os.chdir(prev_cwd)

def in_tmp_wd(func):
    @functools.wraps(func)
    def wrapped_func(*args, **kwargs):
        with tmp_wd():
            func(*args, **kwargs)
    return wrapped_func

@contextlib.contextmanager
def fake_commands(commands):
    """
    Makes the commands of the dictionary, and only them, available on the PATH until the end of the block:
    each one prints its text (and exits with its status, if the value is a tuple of the text and the status),
    whatever it is given. Needs a Unix system, like the package.
    """
    with tempfile.TemporaryDirectory() as directory:
        for name, output in commands.items():
            text, status = output if isinstance(output, tuple) else (output, 0)
            quoted = text.replace("'", "'\\''")                          # printf is a builtin: no PATH needed
            script = pathlib.Path(directory, name)
            script.write_text(f"#!/bin/sh\nprintf '%s\\n' '{quoted}'\nexit {status}\n")
            script.chmod(script.stat().st_mode | stat.S_IEXEC)
        previous = os.environ['PATH']
        os.environ['PATH'] = directory
        try:
            yield
        finally:
            os.environ['PATH'] = previous

class list_stdout(list):
    """
    Credit to https://stackoverflow.com/a/16571630
    """
    def __enter__(self):
        self._stdout = sys.stdout
        sys.stdout = self._stringio = io.StringIO()
        return self
    def __exit__(self, *args):
        self.extend(self._stringio.getvalue().splitlines())
        del self._stringio    # free up some memory
        sys.stdout = self._stdout


PACKAGE_DIR = pathlib.Path(__file__).resolve().parents[1] / "ananke"
_fresh_counter = itertools.count()

@contextlib.contextmanager
def fresh_package():
    """
    A copy of the package under a name of its own until the end of the block, made of its files and without running
    its __init__ (which imports everything): the block imports the modules that it needs from it,
    `importlib.import_module(f"{package}._constants")` for one, and gets them as they are when they are first
    imported, which is when what they read (the environment, the version) is what the test set up.
    """
    name = f"ananke_under_test_{next(_fresh_counter)}"
    package = types.ModuleType(name)
    package.__path__ = [str(PACKAGE_DIR)]
    sys.modules[name] = package
    try:
        yield name
    finally:
        for key in [key for key in sys.modules if key == name or key.startswith(name + ".")]:
            del sys.modules[key]


if __name__ == '__main__':
    pass


# -- the Pythons of the package: allowed, experimental and supported ------------------------

def _read_text(path):
    return (pathlib.Path(__file__).resolve().parents[2] / path).read_text(encoding="utf-8")


def allowed_pythons():
    """The first and the last minor version of Python 3 that python_requires in setup.py allows."""
    bounds = re.search(r"python_requires\s*=\s*['\"]>=3\.(\d+),\s*<3\.(\d+)", _read_text("setup.py"))
    return int(bounds.group(1)), int(bounds.group(2)) - 1


def experimental_pythons():
    """The minor versions of Python 3 that the matrix of the install job of ci.yml marks as experimental: allowed, not supported yet."""
    return sorted(int(minor) for minor in re.findall(r'-\s*python-version:\s*"3\.(\d+)"\s*\n\s*experimental:\s*true\b',
                                                   _read_text(".github/workflows/ci.yml")))


def supported_pythons():
    """The first and the last minor version of Python 3 that are supported: the ones that python_requires allows, but the experimental ones."""
    first, last = allowed_pythons()
    return first, last - len(experimental_pythons())
