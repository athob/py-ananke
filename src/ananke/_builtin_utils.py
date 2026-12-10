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
Module utilities using built-in implementation
"""
import sys
from types import ModuleType
from typing import Union, cast
import importlib.util
from importlib.abc import Loader
from importlib.machinery import ModuleSpec
import pathlib

__all__ = ['import_source_file']


def import_source_file(module_name: str, file_path: Union[str, pathlib.Path]) -> ModuleType:
    # based on https://docs.python.org/3/library/importlib.html#importing-a-source-file-directly
    """
    Import a Python source file as a module of the given name.

    The module is registered in ``sys.modules``, and the file is read on every call, whatever was imported under that name
    before. Based on https://docs.python.org/3/library/importlib.html#importing-a-source-file-directly

    Parameters
    ----------
    module_name : str
        The name that the module is given.
    file_path : str or path
        The source file.

    Returns
    -------
    module : types.ModuleType
        The module.

    Raises
    ------
    AttributeError
        If the file is not one that Python imports (its suffix is not known), which leaves nothing to load it with.
    FileNotFoundError
        If the file does not exist.
    """
    # The casts keep what the code did: a file that Python does not import (no known suffix) has no spec, and what is
    # done to the missing spec is an AttributeError.
    spec = cast(ModuleSpec, importlib.util.spec_from_file_location(module_name, file_path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    cast(Loader, spec.loader).exec_module(module)
    return module


if __name__ == '__main__':
    raise NotImplementedError()
